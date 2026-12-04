"""Orquestrador unificado (WhatsApp + Facebook + Parser/Quarentena + Banco/HTML/Discord)."""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import sw_db
import sw_discord

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dados"
DEFAULT_DB = DATA_DIR / "sw_mercado.db"
DEFAULT_XLSX = BASE_DIR / "sw_contas_fb.xlsx"
DEFAULT_ENV = BASE_DIR / ".env"
LOCK_PATH = DATA_DIR / "radar.lock"

WPP_GROUPS = [
    "SÓ VENDAS 1! MERCADO SWBR",
    "SW - (Trocas e Vendas) 1",
    "Trocas/Vendas SW SHOP - 2",
    "MERCADO SWBR",
]


def _pid_alive(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        res = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
            timeout=6,
        )
        return str(pid) in (res.stdout or "")
    except Exception:
        return False


def acquire_lock() -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if LOCK_PATH.exists():
        try:
            info = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
            old_pid = int(info.get("pid") or 0)
            if _pid_alive(old_pid):
                print(f"RADAR_ALREADY_RUNNING pid={old_pid}")
                return False
        except Exception:
            pass
    LOCK_PATH.write_text(
        json.dumps({"pid": os.getpid(), "started_at": datetime.now().isoformat(timespec="seconds")}),
        encoding="utf-8",
    )
    return True


def release_lock() -> None:
    try:
        LOCK_PATH.unlink(missing_ok=True)
    except OSError:
        pass


def _run_cmd(cmd: list[str]) -> tuple[int, str]:
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = ((res.stdout or "") + ("\n" + res.stderr if res.stderr else "")).strip()
    if out:
        print(out, flush=True)
    return res.returncode, out


def _notify_session_issue(service: str, detail: str, no_auth_discord: bool) -> None:
    if no_auth_discord or not DEFAULT_DB.exists():
        return
    webhook_url = sw_discord.load_webhook_url(DEFAULT_ENV)
    if not webhook_url:
        return
    conn = sw_db.get_connection(DEFAULT_DB)
    try:
        sent = sw_discord.send_session_alert(conn, webhook_url, service, detail=detail, cooldown_hours=12)
        if sent:
            print(f"SESSION_ALERT_DISCORD_SENT service={service}", flush=True)
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa varredura turbo do Radar SW.")
    parser.add_argument("--mode", choices=["all", "wpp", "fb"], default="all", help="Alvo da varredura.")
    parser.add_argument("--incremental", action="store_true", help="Ativa modo incremental (padrão).")
    parser.add_argument("--full", action="store_true", help="Desativa modo incremental nesta execução.")
    parser.add_argument("--wpp-hours", type=int, default=18, help="Janela em horas para o WhatsApp.")
    parser.add_argument("--fb-hours", type=int, default=12, help="Janela em horas para o Facebook.")
    parser.add_argument("--no-notify", action="store_true", help="Não enviar alertas nem Discord.")
    parser.add_argument("--no-auth-discord", action="store_true", help="Não enviar aviso de sessão expirada ao Discord.")
    args = parser.parse_args()

    if not acquire_lock():
        sys.exit(0)

    incremental = not args.full
    t0 = time.perf_counter()
    t_wpp = 0.0
    t_fb = 0.0
    wpp_status = "skipped"
    fb_status = "skipped"

    try:
        if args.mode in ("all", "wpp"):
            tw0 = time.perf_counter()
            wpp_raw = DATA_DIR / "sw_wpp_raw.json"
            wpp_norm = DATA_DIR / "sw_wpp_norm.json"
            wpp_quar = DATA_DIR / "sw_wpp_quarantine.json"
            cmd_wpp = [
                sys.executable,
                str(BASE_DIR / "sw_whatsapp.py"),
                "--groups",
                *WPP_GROUPS,
                "--hours",
                str(args.wpp_hours),
                "--scrolls",
                "45",
                "--db",
                str(DEFAULT_DB),
                "--output",
                str(wpp_raw),
            ]
            if incremental:
                cmd_wpp.append("--incremental")
            rc, out = _run_cmd(cmd_wpp)
            if rc == 2:
                wpp_status = "auth_required"
                _notify_session_issue("wpp", "WHATSAPP_AUTH_REQUIRED", args.no_auth_discord or args.no_notify)
            elif rc != 0:
                wpp_status = f"error_{rc}"
            else:
                _run_cmd([
                    sys.executable,
                    str(BASE_DIR / "sw_parser.py"),
                    "--input",
                    str(wpp_raw),
                    "--source",
                    "whatsapp",
                    "--output",
                    str(wpp_norm),
                    "--quarantine-output",
                    str(wpp_quar),
                ])
                cmd_imp = [
                    sys.executable,
                    str(BASE_DIR / "sw_fb_excel.py"),
                    "--input",
                    str(wpp_norm),
                    "--output",
                    str(DEFAULT_XLSX),
                    "--origem",
                    "WhatsApp",
                    "--quarantine",
                    str(wpp_quar),
                ]
                if args.no_notify:
                    cmd_imp.append("--no-notify")
                _run_cmd(cmd_imp)
                wpp_status = "ok"
            t_wpp = round(time.perf_counter() - tw0, 2)

        if args.mode in ("all", "fb"):
            tf0 = time.perf_counter()
            fb_raw = DATA_DIR / "sw_fb_raw.json"
            fb_norm = DATA_DIR / "sw_fb_norm.json"
            fb_quar = DATA_DIR / "sw_fb_quarantine.json"
            cmd_fb = [
                sys.executable,
                str(BASE_DIR / "sw_facebook.py"),
                "--hours",
                str(args.fb_hours),
                "--db",
                str(DEFAULT_DB),
                "--output",
                str(fb_raw),
            ]
            if incremental:
                cmd_fb.append("--incremental")
            rc, out = _run_cmd(cmd_fb)
            if rc == 2:
                fb_status = "auth_required"
                print("FALLBACK_FB_BROWSER_NEEDED", flush=True)
                _notify_session_issue("fb", out.splitlines()[-1] if out else "FACEBOOK_AUTH_REQUIRED", args.no_auth_discord or args.no_notify)
            elif rc != 0:
                fb_status = f"error_{rc}"
                print("FALLBACK_FB_BROWSER_NEEDED", flush=True)
            else:
                _run_cmd([
                    sys.executable,
                    str(BASE_DIR / "sw_parser.py"),
                    "--input",
                    str(fb_raw),
                    "--source",
                    "facebook",
                    "--output",
                    str(fb_norm),
                    "--quarantine-output",
                    str(fb_quar),
                ])
                cmd_imp = [
                    sys.executable,
                    str(BASE_DIR / "sw_fb_excel.py"),
                    "--input",
                    str(fb_norm),
                    "--output",
                    str(DEFAULT_XLSX),
                    "--origem",
                    "Facebook",
                    "--quarantine",
                    str(fb_quar),
                ]
                if args.no_notify:
                    cmd_imp.append("--no-notify")
                _run_cmd(cmd_imp)
                fb_status = "ok"
            t_fb = round(time.perf_counter() - tf0, 2)

        total_s = round(time.perf_counter() - t0, 2)
        if DEFAULT_DB.exists():
            conn = sw_db.get_connection(DEFAULT_DB)
            wpp_m_raw = sw_db.get_meta(conn, "wpp_last_timings") if args.mode in ("all", "wpp") else ""
            fb_m_raw = sw_db.get_meta(conn, "fb_last_timings") if args.mode in ("all", "fb") else ""
            conn.close()
            print("=== RESUMO DE CRONOMETRAGEM ===", flush=True)
            if wpp_m_raw:
                try:
                    wm = json.loads(wpp_m_raw)
                    print(f"WPP boot+login={wm.get('t_boot')}s | coleta_wpp={wm.get('t_total')}s (cutoff={wm.get('cutoff')})", flush=True)
                    for g in wm.get("groups", []):
                        print(f"  - {g['name']}: {g['t_total']}s (abrir={g['t_open']}s, ler={g['t_extract']}s, blocos={g['blocks']}, scrolls={g['scrolls_used']})", flush=True)
                except Exception:
                    pass
            if fb_m_raw:
                try:
                    fm = json.loads(fb_m_raw)
                    print(f"FB status={fm.get('status')} | boot={fm.get('t_boot')}s | feed={fm.get('t_feed')}s | coleta_fb={fm.get('t_total')}s | scrolls={fm.get('scrolls_used')}", flush=True)
                    for g in fm.get("groups", []):
                        print(f"  - {g.get('name')}: {g.get('t_total')}s (status={g.get('status')}, sort={g.get('sort','-')}, posts={g.get('posts')}, scrolls={g.get('scrolls')})", flush=True)
                except Exception:
                    pass
        print(
            f"RADAR_RUN_DONE mode={args.mode} incremental={incremental} "
            f"total_s={total_s} wpp_s={t_wpp} ({wpp_status}) fb_s={t_fb} ({fb_status})",
            flush=True,
        )
    finally:
        release_lock()


if __name__ == "__main__":
    main()
