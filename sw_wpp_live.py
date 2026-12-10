"""Daemon WhatsApp Ao Vivo (24/7): mantém 1 aba do WhatsApp Web aberta e dispara alertas em ~35s."""

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import TimeoutError as PwTimeoutError
from playwright.sync_api import sync_playwright

import sw_db
import sw_discord
import sw_fb_excel
import sw_html
import sw_parser
import sw_whatsapp

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dados"
LOG_DIR = DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "radar_wpp.log"
DEFAULT_DB = DATA_DIR / "sw_mercado.db"
DEFAULT_XLSX = BASE_DIR / "sw_contas_fb.xlsx"
DEFAULT_HTML = BASE_DIR / "radar_sw.html"
DEFAULT_ENV = BASE_DIR / ".env"
DEFAULT_PROFILE = DATA_DIR / "wpp_profile"
LIVE_LOCK_PATH = DATA_DIR / "wpp_live.lock"
RADAR_LOCK_PATH = DATA_DIR / "radar.lock"

WPP_GROUPS = [
    "SÓ VENDAS 1! MERCADO SWBR",
    "SW - (Trocas e Vendas) 1",
    "Trocas/Vendas SW SHOP - 2",
    "MERCADO SWBR",
]


def _log(msg: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > 1_048_576:
        try:
            LOG_FILE.replace(LOG_FILE.with_suffix(".log.old"))
        except OSError:
            pass
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    try:
        print(line, flush=True)
    except Exception:
        pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        res = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=6)
        return str(pid) in (res.stdout or "")
    except Exception:
        return False


def _acquire_live_lock() -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if LIVE_LOCK_PATH.exists():
        try:
            info = json.loads(LIVE_LOCK_PATH.read_text(encoding="utf-8"))
            old_pid = int(info.get("pid") or 0)
            if _pid_alive(old_pid):
                _log(f"WPP_LIVE_ALREADY_RUNNING pid={old_pid}")
                return False
        except Exception:
            pass
    LIVE_LOCK_PATH.write_text(
        json.dumps({"pid": os.getpid(), "started_at": datetime.now().isoformat(timespec="seconds")}),
        encoding="utf-8",
    )
    return True


def _release_live_lock() -> None:
    try:
        LIVE_LOCK_PATH.unlink(missing_ok=True)
    except OSError:
        pass


def _radar_lock_busy() -> bool:
    if not RADAR_LOCK_PATH.exists():
        return False
    try:
        info = json.loads(RADAR_LOCK_PATH.read_text(encoding="utf-8"))
        pid = int(info.get("pid") or 0)
        return _pid_alive(pid)
    except Exception:
        return False


def _acquire_radar_lock_brief(wait_s: float = 20.0) -> bool:
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if not _radar_lock_busy():
            RADAR_LOCK_PATH.write_text(
                json.dumps({"pid": os.getpid(), "started_at": datetime.now().isoformat(timespec="seconds"), "source": "wpp_live"}),
                encoding="utf-8",
            )
            return True
        time.sleep(1.0)
    return False


def _release_radar_lock_brief() -> None:
    try:
        if RADAR_LOCK_PATH.exists():
            info = json.loads(RADAR_LOCK_PATH.read_text(encoding="utf-8"))
            if int(info.get("pid") or 0) == os.getpid():
                RADAR_LOCK_PATH.unlink(missing_ok=True)
    except Exception:
        pass


def _read_sidebar_state(page, target_groups: list[str]) -> dict[str, dict]:
    """Lê rapidamente a barra lateral (#pane-side) para detectar grupos com novas mensagens."""
    norm_targets = {sw_whatsapp._norm_group(g): g for g in target_groups}
    js = """
    () => {
        const pane = document.querySelector('#pane-side');
        if (!pane) return [];
        const items = [];
        const rows = pane.querySelectorAll('[role="listitem"], [role="row"]');
        for (const row of rows) {
            const titleEl = row.querySelector('span[title]');
            if (!titleEl) continue;
            const title = (titleEl.getAttribute('title') || '').trim();
            if (!title) continue;
            const raw = (row.innerText || '').replace(/\\s+/g, ' ').trim();
            let unread = 0;
            for (const b of row.querySelectorAll('[aria-label*="não lida"], [aria-label*="unread"], span[data-icon="unread-count"]')) {
                const m = ((b.getAttribute('aria-label') || b.innerText || '')).match(/(\\d+)/);
                if (m) unread = Math.max(unread, Number(m[1]));
            }
            items.push({ title, sig: raw.slice(0, 180), unread });
        }
        return items;
    }
    """
    try:
        raw_items = page.evaluate(js)
    except Exception:
        return {}
    out: dict[str, dict] = {}
    for it in raw_items or []:
        ng = sw_whatsapp._norm_group(it.get("title") or "")
        if ng in norm_targets:
            out[norm_targets[ng]] = {"sig": it.get("sig") or "", "unread": int(it.get("unread") or 0)}
    return out


def should_run_24h_sweep(now_dt: datetime, last_24h_date: str, last_24h_ts: str, requested_at: str) -> tuple[bool, str]:
    """Decide se deve rodar auditoria completa de 24h (gatilho manual ou janela diária das 03h30)."""
    req = (requested_at or "").strip()
    l_ts = (last_24h_ts or "").strip()
    if req and (not l_ts or req > l_ts):
        return True, "manual"
    today_str = now_dt.strftime("%Y-%m-%d")
    in_daily_window = (now_dt.hour == 3 and now_dt.minute >= 30) or (now_dt.hour == 4)
    if in_daily_window and (last_24h_date or "").strip() != today_str:
        return True, "daily_0330"
    return False, ""


def _read_sweep_24h_meta() -> tuple[str, str, str]:
    if not DEFAULT_DB.exists():
        return "", "", ""
    try:
        conn = sw_db.get_connection(DEFAULT_DB)
        try:
            d = sw_db.get_meta(conn, "wpp_last_24h_sweep_date", "") or ""
            ts = sw_db.get_meta(conn, "wpp_last_24h_sweep_ts", "") or ""
            req = sw_db.get_meta(conn, "wpp_sweep_24h_requested_at", "") or ""
            return d, ts, req
        finally:
            conn.close()
    except Exception:
        return "", "", ""


def _ingest_wpp_posts(
    all_posts: list[dict],
    group_metrics: list[dict],
    cutoff: datetime,
    t_total: float,
    no_notify: bool = False,
    sweep_24h_reason: str = "",
) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "sw_wpp_raw.json").write_text(json.dumps(all_posts, ensure_ascii=False, indent=2), encoding="utf-8")
    norm, quarantined = sw_parser.normalize_records_with_quarantine(all_posts, source="whatsapp")
    (DATA_DIR / "sw_wpp_norm.json").write_text(json.dumps(norm, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA_DIR / "sw_wpp_quarantine.json").write_text(json.dumps(quarantined, ensure_ascii=False, indent=2), encoding="utf-8")

    if not _acquire_radar_lock_brief(wait_s=30.0):
        _log("AVISO: radar.lock ocupado por muito tempo; ingestao adiada para o proximo ciclo.")
        return

    try:
        conn = sw_db.get_connection(DEFAULT_DB)
        try:
            tiers_json = BASE_DIR / "tiers_ld.json"
            if tiers_json.exists():
                sw_db.sync_tiers_from_json(conn, tiers_json)
            res = sw_db.upsert_posts(conn, norm, default_origem="WhatsApp")
            q_added = sw_db.upsert_quarentena(conn, quarantined) if quarantined else 0

            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            sw_db.set_meta(conn, "wpp_last_scan_ts", now_s)
            sw_db.set_meta(conn, "wpp_live_heartbeat", now_s)
            sw_db.set_meta(conn, "wpp_live_status", "ready")
            if sweep_24h_reason:
                sw_db.set_meta(conn, "wpp_last_24h_sweep_ts", now_s)
                sw_db.set_meta(conn, "wpp_last_24h_sweep_date", datetime.now().strftime("%Y-%m-%d"))
                sw_db.set_meta(conn, "wpp_sweep_24h_requested_at", "")
            sw_db.set_meta(conn, "wpp_last_timings", json.dumps({
                "ts": now_s,
                "mode": f"sweep_24h:{sweep_24h_reason}" if sweep_24h_reason else "live",
                "cutoff": cutoff.strftime("%d/%m %H:%M"),
                "t_boot": 0.0,
                "t_total": t_total,
                "groups": group_metrics,
            }, ensure_ascii=False))

            if res["added"] > 0 or res["price_drops"] > 0 or q_added > 0 or not DEFAULT_HTML.exists():
                sw_fb_excel.export_workbook(conn, DEFAULT_XLSX)
                sw_html.export_html(conn, DEFAULT_HTML)

            d_txt = ""
            if not no_notify:
                if res["new_lucifers"] or res["new_bargains"]:
                    sw_fb_excel.notify_alerts(res["new_lucifers"], res["new_bargains"])
                webhook_url = sw_discord.load_webhook_url(DEFAULT_ENV)
                if webhook_url:
                    dres = sw_discord.dispatch_pending(conn, webhook_url)
                    if dres["sent"] > 0:
                        d_txt = f" | Discord={dres['sent']} (Urg={dres['urgent']}, Sil={dres['silent']})"
            prefix_log = f"WPP_LIVE_SWEEP_24H reason={sweep_24h_reason}" if sweep_24h_reason else "WPP_LIVE_SCAN"
            _log(
                f"{prefix_log} blocos={len(all_posts)} norm={len(norm)} add={res['added']} "
                f"merged={res['merged']} drops={res['price_drops']} quar=+{q_added} "
                f"total={res['total']} t={t_total:.1f}s{d_txt}"
            )
        finally:
            conn.close()
    finally:
        _release_radar_lock_brief()


def _update_heartbeat(status_note: str = "ok") -> None:
    if not DEFAULT_DB.exists():
        return
    try:
        conn = sw_db.get_connection(DEFAULT_DB)
        try:
            sw_db.set_meta(conn, "wpp_live_heartbeat", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            sw_db.set_meta(conn, "wpp_live_status", status_note)
        finally:
            conn.close()
    except Exception:
        pass


def _notify_auth_required(no_notify: bool) -> None:
    if no_notify or not DEFAULT_DB.exists():
        return
    webhook_url = sw_discord.load_webhook_url(DEFAULT_ENV)
    if not webhook_url:
        return
    try:
        conn = sw_db.get_connection(DEFAULT_DB)
        try:
            if sw_discord.send_session_alert(conn, webhook_url, "wpp", detail="WHATSAPP_LIVE_AUTH_REQUIRED", cooldown_hours=12):
                _log("SESSION_ALERT_DISCORD_SENT service=wpp")
        finally:
            conn.close()
    except Exception:
        pass


def _launch_live_context(pw, profile_dir: Path):
    profile_dir.mkdir(parents=True, exist_ok=True)
    sw_whatsapp.cleanup_stale_profile_lock(profile_dir)
    return pw.chromium.launch_persistent_context(
        str(profile_dir),
        channel="chrome",
        headless=False,
        chromium_sandbox=True,
        viewport={"width": 1280, "height": 860},
        args=["--disable-notifications", "--window-position=-2400,-2400"],
    )


def run_daemon(poll_seconds: int = 35, full_sweep_minutes: int = 15, recycle_hours: float = 6.0, once: bool = False, no_notify: bool = False) -> int:
    if not _acquire_live_lock():
        return 0
    _log(f"=== WPP_LIVE_START pid={os.getpid()} poll={poll_seconds}s full_sweep={full_sweep_minutes}m recycle={recycle_hours}h ===")
    try:
        while True:
            session_start = time.time()
            try:
                with sync_playwright() as pw:
                    ctx = _launch_live_context(pw, DEFAULT_PROFILE)
                    page = ctx.pages[0] if ctx.pages else ctx.new_page()
                    page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)
                    try:
                        page.wait_for_selector("#pane-side", timeout=45000)
                    except PwTimeoutError:
                        _log("WHATSAPP_AUTH_REQUIRED no modo ao vivo — aguardando 5 min.")
                        _update_heartbeat("auth_required")
                        _notify_auth_required(no_notify)
                        ctx.close()
                        if once:
                            return 2
                        time.sleep(300)
                        continue

                    time.sleep(2.0)
                    sw_whatsapp._dismiss_blocking_dialogs(page)
                    _update_heartbeat("ready")
                    _log("WPP_LIVE_CONNECTED WhatsApp Web pronto em modo ao vivo.")

                    last_sigs: dict[str, str] = {}
                    last_full_sweep = 0.0
                    last_hb = 0.0

                    while True:
                        # Reinicia Chrome periodicamente para manter RAM baixa (8 GB)
                        if not once and (time.time() - session_start) >= (recycle_hours * 3600):
                            _log("WPP_LIVE_RECYCLE reciclando Chrome para higiene de memoria.")
                            break

                        # Cede prioridade quando Facebook estiver rodando
                        if _radar_lock_busy():
                            time.sleep(5)
                            continue

                        if page.locator("#pane-side").count() == 0:
                            _log("WPP_LIVE_DISCONNECTED #pane-side sumiu; reconectando sessao.")
                            break

                        now_t = time.time()
                        sw_whatsapp._dismiss_blocking_dialogs(page)
                        sidebar = _read_sidebar_state(page, WPP_GROUPS)

                        last_24d, last_24ts, req_24 = _read_sweep_24h_meta()
                        do_24h, reason_24h = should_run_24h_sweep(datetime.now(), last_24d, last_24ts, req_24)
                        do_full = do_24h or (last_full_sweep == 0.0) or ((now_t - last_full_sweep) >= (full_sweep_minutes * 60))
                        dirty_groups: list[str] = []
                        if do_full:
                            dirty_groups = list(WPP_GROUPS)
                        else:
                            for g in WPP_GROUPS:
                                info = sidebar.get(g)
                                if not info:
                                    continue
                                sig = info["sig"]
                                if info["unread"] > 0 or (g in last_sigs and sig != last_sigs[g]) or (g not in last_sigs):
                                    dirty_groups.append(g)

                        if dirty_groups:
                            t0 = time.perf_counter()
                            now_dt = datetime.now()
                            if do_24h:
                                cutoff = now_dt - timedelta(hours=24)
                                max_scrolls = 55
                                _update_heartbeat(f"sweep_24h:{reason_24h}")
                            # Na 1ª varredura do boot usa janela elástica do DB; nos ticks ao vivo usa 50 min
                            elif last_full_sweep == 0.0 and DEFAULT_DB.exists():
                                conn = sw_db.get_connection(DEFAULT_DB)
                                last_ts_s = sw_db.get_meta(conn, "wpp_last_scan_ts")
                                conn.close()
                                cutoff = now_dt - timedelta(hours=3)
                                max_scrolls = 28
                                if last_ts_s:
                                    try:
                                        ldt = datetime.strptime(last_ts_s, "%Y-%m-%d %H:%M:%S")
                                        cutoff = max(ldt - timedelta(minutes=45), now_dt - timedelta(hours=24))
                                    except ValueError:
                                        pass
                            else:
                                cutoff = now_dt - timedelta(minutes=50)
                                max_scrolls = 14 if do_full else 10

                            all_posts: list[dict] = []
                            metrics: list[dict] = []
                            for gname in dirty_groups:
                                tg0 = time.perf_counter()
                                if not sw_whatsapp._open_group(page, gname):
                                    t_open = round(time.perf_counter() - tg0, 2)
                                    metrics.append({"name": gname, "status": "not_found", "blocks": 0, "t_open": t_open, "t_extract": 0.0, "t_total": t_open, "scrolls_used": 0})
                                    continue
                                t_open = round(time.perf_counter() - tg0, 2)
                                te0 = time.perf_counter()
                                msgs, scrolls_used = sw_whatsapp._extract_group_messages(page, gname, cutoff, max_scrolls=max_scrolls)
                                t_ext = round(time.perf_counter() - te0, 2)
                                metrics.append({
                                    "name": gname,
                                    "status": "ok",
                                    "blocks": len(msgs),
                                    "t_open": t_open,
                                    "t_extract": t_ext,
                                    "t_total": round(time.perf_counter() - tg0, 2),
                                    "scrolls_used": scrolls_used,
                                })
                                all_posts.extend(msgs)

                            # Atualiza assinaturas após leitura (marca mensagens como lidas no estado local)
                            post_sidebar = _read_sidebar_state(page, WPP_GROUPS)
                            for g, info in post_sidebar.items():
                                last_sigs[g] = info["sig"]

                            t_total = round(time.perf_counter() - t0, 2)
                            _ingest_wpp_posts(
                                all_posts,
                                metrics,
                                cutoff,
                                t_total,
                                no_notify=no_notify,
                                sweep_24h_reason=reason_24h if do_24h else "",
                            )
                            if do_full or do_24h:
                                last_full_sweep = time.time()
                            last_hb = time.time()
                        elif (now_t - last_hb) >= 120:
                            _update_heartbeat("watching")
                            last_hb = now_t

                        if once:
                            ctx.close()
                            return 0
                        time.sleep(poll_seconds)

                    ctx.close()
            except KeyboardInterrupt:
                _log("WPP_LIVE_STOPPED_BY_USER")
                return 0
            except Exception as exc:
                _log(f"WPP_LIVE_ERROR: {exc}\n{traceback.format_exc()[-500:]}")
                _update_heartbeat(f"error: {str(exc)[:80]}")
                if once:
                    return 1
                time.sleep(20)
    finally:
        _release_live_lock()


def main() -> None:
    parser = argparse.ArgumentParser(description="Daemon WhatsApp Ao Vivo do Radar SW.")
    parser.add_argument("--poll-seconds", type=int, default=35, help="Intervalo de checagem da barra lateral (segundos).")
    parser.add_argument("--full-sweep-minutes", type=int, default=15, help="Intervalo de varredura completa de segurança (minutos).")
    parser.add_argument("--recycle-hours", type=float, default=6.0, help="Recicla o Chrome a cada N horas para poupar RAM.")
    parser.add_argument("--once", action="store_true", help="Executa apenas 1 ciclo e sai (útil para teste).")
    parser.add_argument("--no-notify", action="store_true", help="Não envia Discord/toasts.")
    args = parser.parse_args()
    sys.exit(
        run_daemon(
            poll_seconds=args.poll_seconds,
            full_sweep_minutes=args.full_sweep_minutes,
            recycle_hours=args.recycle_hours,
            once=args.once,
            no_notify=args.no_notify,
        )
    )


if __name__ == "__main__":
    main()
