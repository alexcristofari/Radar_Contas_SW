"""Watchdog autônomo 24/7: câmbio diário, backup SQLite, limpeza de zumbis e auto-cura WPP/FB/Web."""

import argparse
import json
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import sw_db
import sw_discord

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dados"
DEFAULT_DB = DATA_DIR / "sw_mercado.db"
DEFAULT_ENV = BASE_DIR / ".env"
LOCK_PATH = DATA_DIR / "radar.lock"
WPP_LIVE_LOCK = DATA_DIR / "wpp_live.lock"
BACKUP_DIR = DATA_DIR / "backups"
WEB_STATUS_URL = "http://127.0.0.1:8080/status"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        res = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=6)
        return str(pid) in (res.stdout or "")
    except Exception:
        return False


def _wpp_live_pid() -> int:
    if not WPP_LIVE_LOCK.exists():
        return 0
    try:
        info = json.loads(WPP_LIVE_LOCK.read_text(encoding="utf-8"))
        pid = int(info.get("pid") or 0)
        return pid if _pid_alive(pid) else 0
    except Exception:
        return 0


def _kill_stale_profile_chromes(min_age_minutes: int = 15, include_wpp: bool = False) -> int:
    """Encerra chrome.exe órfãos dos perfis do Radar (respeitando wpp_profile quando o modo ao vivo está ativo)."""
    cond = (
        "($_.CommandLine -like '*fb_profile*' -or $_.CommandLine -like '*wpp_profile*')"
        if include_wpp
        else "$_.CommandLine -like '*fb_profile*'"
    )
    ps = (
        f"$cut = (Get-Date).AddMinutes(-{int(min_age_minutes)}); "
        "$procs = Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { "
        f"{cond} -and $_.CommandLine -notlike '*--type=*' -and $_.CreationDate -lt $cut }}; "
        "$n = 0; foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; "
        "Write-Output $n"
    )
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=12)
        for ln in reversed((res.stdout or "").splitlines()):
            if ln.strip().isdigit():
                return int(ln.strip())
    except Exception:
        pass
    return 0


def check_and_heal_wpp_live(conn) -> tuple[bool, str]:
    """Garante que o daemon WhatsApp Ao Vivo (RadarSW_WhatsApp) esteja ativo e com heartbeat recente."""
    pid = _wpp_live_pid()
    hb = _parse_ts(sw_db.get_meta(conn, "wpp_live_heartbeat"))
    hb_ok = bool(hb and (datetime.now() - hb).total_seconds() < 600)
    if pid and hb_ok:
        return True, f"live_ok (pid={pid})"
    # Daemon caiu ou travou >10 min sem heartbeat: limpa e reinicia tarefa
    if pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=8)
    _kill_stale_profile_chromes(min_age_minutes=0, include_wpp=True)
    try:
        WPP_LIVE_LOCK.unlink(missing_ok=True)
    except OSError:
        pass
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName 'RadarSW_WhatsApp'"],
            capture_output=True,
            timeout=10,
        )
        time.sleep(6)
    except Exception:
        pass
    new_pid = _wpp_live_pid()
    if new_pid:
        return True, f"restarted_ok (pid={new_pid})"
    return False, "wpp_live_down"


def heal_stale_lock_and_zombies() -> list[str]:
    actions: list[str] = []
    if LOCK_PATH.exists():
        stale = False
        old_pid = 0
        try:
            info = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
            old_pid = int(info.get("pid") or 0)
            started = datetime.fromisoformat(str(info.get("started_at") or ""))
            age_min = (datetime.now() - started).total_seconds() / 60.0
            if not _pid_alive(old_pid):
                stale = True
                actions.append(f"Lock órfão removido (PID morto {old_pid})")
            elif age_min > 15:
                stale = True
                subprocess.run(["taskkill", "/PID", str(old_pid), "/T", "/F"], capture_output=True, timeout=8)
                actions.append(f"Processo travado há {age_min:.0f} min encerrado (PID {old_pid})")
        except Exception:
            stale = True
            actions.append("Lock corrompido removido")
        if stale:
            try:
                LOCK_PATH.unlink(missing_ok=True)
            except OSError:
                pass
    killed = _kill_stale_profile_chromes(min_age_minutes=15, include_wpp=not bool(_wpp_live_pid()))
    if killed:
        actions.append(f"Encerrado(s) {killed} Chrome zumbi do Radar (>15 min)")
    return actions


def backup_sqlite_daily(db_path: Path, keep_days: int = 7) -> str:
    if not db_path.exists():
        return "no_db"
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    today_file = BACKUP_DIR / f"sw_mercado_{datetime.now().strftime('%Y-%m-%d')}.db"
    if today_file.exists() and today_file.stat().st_size > 0:
        status = f"exists ({today_file.name})"
    else:
        tmp_file = today_file.with_suffix(".db.tmp")
        src = sqlite3.connect(str(db_path), timeout=15)
        dst = sqlite3.connect(str(tmp_file))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        tmp_file.replace(today_file)
        status = f"created ({today_file.name}, {today_file.stat().st_size // 1024} KB)"

    # Rotação: mantém apenas os últimos N backups diários
    all_baks = sorted(BACKUP_DIR.glob("sw_mercado_*.db"), reverse=True)
    for old in all_baks[keep_days:]:
        try:
            old.unlink(missing_ok=True)
        except OSError:
            pass
    return status


def _probe_web() -> bool:
    try:
        with urllib.request.urlopen(WEB_STATUS_URL, timeout=4) as resp:
            return resp.status == 200
    except Exception:
        return False


def check_and_heal_web() -> tuple[bool, str]:
    if _probe_web():
        return True, "ok"
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName 'RadarSW_Web'"],
            capture_output=True,
            timeout=10,
        )
        time.sleep(3)
    except Exception:
        pass
    if _probe_web():
        return True, "restarted_ok"
    return False, "down_after_restart"


def _parse_ts(ts_s: str) -> datetime | None:
    if not ts_s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(ts_s.strip(), fmt)
        except ValueError:
            continue
    return None


def _send_health_alert(conn, webhook_url: str, key: str, title: str, detail: str, cooldown_hours: int = 6) -> bool:
    if not webhook_url:
        return False
    meta_key = f"watchdog_alert_{key}"
    last_dt = _parse_ts(sw_db.get_meta(conn, meta_key))
    now_dt = datetime.now()
    if last_dt and (now_dt - last_dt) < timedelta(hours=cooldown_hours):
        return False
    payload = {
        "content": "",
        "allowed_mentions": {"parse": []},
        "embeds": [{
            "title": f"🩺 Watchdog 24/7 — {title}",
            "description": detail,
            "color": 0xE67E22,
            "footer": {"text": f"Cooldown {cooldown_hours}h • {now_dt.strftime('%d/%m %H:%M')}"},
        }],
    }
    status = sw_discord.post_webhook(webhook_url, payload)
    if status in (200, 204):
        sw_db.set_meta(conn, meta_key, now_dt.strftime("%Y-%m-%d %H:%M:%S"))
        return True
    return False


def _trigger_recovery_scan(mode: str) -> int:
    if LOCK_PATH.exists():
        return -1
    cmd = [sys.executable, str(BASE_DIR / "sw_run.py"), "--mode", mode, "--incremental"]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return res.returncode


def main() -> None:
    parser = argparse.ArgumentParser(description="Watchdog autônomo do Radar de Contas SW.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--env", default=str(DEFAULT_ENV))
    parser.add_argument("--force-fx", action="store_true", help="Força atualização imediata do câmbio.")
    parser.add_argument("--no-recovery", action="store_true", help="Apenas diagnostica sem disparar varredura de recuperação.")
    args = parser.parse_args()

    db_path = Path(args.db)
    actions = heal_stale_lock_and_zombies()
    bak_status = backup_sqlite_daily(db_path, keep_days=7)
    web_ok, web_status = check_and_heal_web()

    issues: list[tuple[str, str, str]] = []
    if not web_ok:
        issues.append(("web_down", "Painel Web fora do ar", "O servidor `sw_web.py` (porta 8080) não respondeu mesmo após reinício automático de `RadarSW_Web`."))

    fx_usd = sw_db.USD_TO_BRL
    if db_path.exists():
        conn = sw_db.get_connection(db_path)
        try:
            fx = sw_db.refresh_fx_rates(conn, force=args.force_fx)
            fx_usd = float(fx.get("USD", sw_db.USD_TO_BRL))
            now_dt = datetime.now()

            # Verifica e auto-cura daemon WhatsApp Ao Vivo
            wpp_live_ok, wpp_live_st = check_and_heal_wpp_live(conn)
            if wpp_live_st.startswith("restarted"):
                actions.append(f"Daemon WhatsApp Ao Vivo reiniciado ({wpp_live_st})")
            elif not wpp_live_ok:
                issues.append(("wpp_live_down", "Daemon WhatsApp Ao Vivo fora do ar", "O processo `sw_wpp_live.py` não subiu após reinício automático de `RadarSW_WhatsApp`."))

            # Verifica atraso nas coletas (stale > 2.5h)
            for mode, meta_k, label in (("fb", "fb_last_scan_ts", "Facebook"),):
                last_dt = _parse_ts(sw_db.get_meta(conn, meta_k))
                if last_dt is None:
                    continue
                age_h = (now_dt - last_dt).total_seconds() / 3600.0
                if age_h > 2.5:
                    if not args.no_recovery:
                        rc = _trigger_recovery_scan(mode)
                        actions.append(f"Recuperação automática {label} (atraso {age_h:.1f}h) -> rc={rc}")
                        new_dt = _parse_ts(sw_db.get_meta(conn, meta_k))
                        if new_dt and (datetime.now() - new_dt).total_seconds() < 600:
                            continue
                    issues.append((
                        f"stale_{mode}",
                        f"Coleta {label} atrasada ({age_h:.1f}h)",
                        f"Última coleta bem-sucedida de **{label}** foi em `{last_dt.strftime('%d/%m %H:%M')}` (há {age_h:.1f}h). Verifique `dados/logs/radar_{mode}.log`.",
                    ))

            # Verifica anomalia silenciosa no Facebook (ex: 0 ou 1 post por 3 ciclos seguidos)
            fb_raw = sw_db.get_meta(conn, "fb_last_timings")
            if fb_raw:
                try:
                    fm = json.loads(fb_raw)
                    fb_posts = int(fm.get("posts") or 0)
                    fb_status = str(fm.get("status") or "")
                    fb_ts = str(fm.get("ts") or "")
                    last_checked = sw_db.get_meta(conn, "watchdog_last_fb_ts")
                    if fb_ts and fb_ts != last_checked:
                        streak = int(sw_db.get_meta(conn, "watchdog_fb_low_streak") or "0")
                        if fb_status == "ok" and fb_posts <= 1:
                            streak += 1
                        else:
                            streak = 0
                        sw_db.set_meta(conn, "watchdog_fb_low_streak", str(streak))
                        sw_db.set_meta(conn, "watchdog_last_fb_ts", fb_ts)
                        if streak >= 3:
                            issues.append((
                                "fb_anomaly",
                                "Possível queda de captura no Facebook",
                                f"O coletor do Facebook retornou `{fb_posts}` post(s) por **{streak} ciclos seguidos**. Pode ser mudança de layout ou feed bloqueado.",
                            ))
                except Exception:
                    pass

            webhook_url = sw_discord.load_webhook_url(Path(args.env))
            for key, title, detail in issues:
                sent = _send_health_alert(conn, webhook_url, key, title, detail)
                if sent:
                    actions.append(f"Alerta Discord enviado ({key})")

            # Expira anúncios sem reaparecer há >7 dias (sem contaminar vendidas)
            exp_n = sw_db.expire_stale_accounts(conn, stale_hours=168)
            if exp_n > 0:
                import sw_html
                sw_html.export_html(conn, BASE_DIR / "radar_sw.html")
                actions.append(f"Expiradas >7d: {exp_n}")

            # Verificação diária de anúncios apagados no Facebook (marca como vendido)
            today_s = datetime.now().strftime("%Y-%m-%d")
            if (
                not args.no_recovery
                and not LOCK_PATH.exists()
                and sw_db.get_meta(conn, "fb_sold_check_date") != today_s
                and sw_db.get_meta(conn, "fb_last_scan_ts")
            ):
                try:
                    sc_res = subprocess.run(
                        [sys.executable, str(BASE_DIR / "sw_facebook.py"), "--check-sold", "--max-checks", "25", "--db", str(db_path)],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=300,
                    )
                    if sc_res.returncode == 0:
                        sw_db.set_meta(conn, "fb_sold_check_date", today_s)
                        last_ln = (sc_res.stdout or "").strip().splitlines()[-1:] or ["ok"]
                        actions.append(f"Checagem FB vendidas: {last_ln[0]}")
                except Exception:
                    pass

            sw_db.set_meta(conn, "watchdog_last_run", json.dumps({
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "web": web_status,
                "backup": bak_status,
                "fx_usd": round(fx_usd, 4),
                "actions": actions,
                "issues": [k for k, _, _ in issues],
            }, ensure_ascii=False))
        finally:
            conn.close()

    print(
        f"WATCHDOG_OK web={web_status} backup={bak_status} fx_usd={fx_usd:.2f} "
        f"actions={len(actions)} issues={len(issues)}",
        flush=True,
    )
    for act in actions:
        print(f"  + {act}", flush=True)
    for k, title, _ in issues:
        print(f"  ! ISSUE[{k}]: {title}", flush=True)


if __name__ == "__main__":
    main()
