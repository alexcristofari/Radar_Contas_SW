"""GitOps Auto-Deploy seguro para o notebook 24/7: git pull --ff-only, py_compile c/ rollback e reload seletivo."""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import sw_db
import sw_discord

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dados"
DEFAULT_DB = DATA_DIR / "sw_mercado.db"
DEFAULT_ENV = BASE_DIR / ".env"
DEFAULT_XLSX = BASE_DIR / "sw_contas_fb.xlsx"
RADAR_LOCK = DATA_DIR / "radar.lock"
WPP_LIVE_LOCK = DATA_DIR / "wpp_live.lock"
DEPLOY_LOCK = DATA_DIR / "autodeploy.lock"

EXPORT_TRIGGERS = {
    "sw_html.py", "sw_db.py", "sw_fb_excel.py", "sw_parser.py", "sw_ai_parser.py",
    "sw_market_floor.py", "sw_ld_meta.py", "sw_inventory_pricer.py", "tiers_ld.json",
}
WPP_TRIGGERS = {
    "sw_wpp_live.py",
    "sw_whatsapp.py",
    "sw_parser.py",
    "sw_ai_parser.py",
    "sw_db.py",
    "sw_discord.py",
    "sw_html.py",
    "sw_fb_excel.py",
    "tiers_ld.json",
}
WEB_TRIGGERS = {"sw_web.py", "sw_db.py", "sw_html.py", "sw_market_floor.py", "sw_ld_meta.py", "sw_inventory_pricer.py"}


def compute_actions(changed_files: list[str]) -> dict[str, bool]:
    """Determina quais ações pós-pull devem rodar com base nos arquivos alterados."""
    norm = {str(p).replace("\\", "/").strip() for p in changed_files if str(p).strip()}
    return {
        "pip_install": "requirements.txt" in norm,
        "export": bool(norm & EXPORT_TRIGGERS),
        "restart_wpp": bool(norm & WPP_TRIGGERS),
        "restart_web": bool(norm & WEB_TRIGGERS),
    }


def _pid_alive(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        res = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=6)
        return str(pid) in (res.stdout or "")
    except Exception:
        return False


def _acquire_deploy_lock() -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if DEPLOY_LOCK.exists():
        try:
            info = json.loads(DEPLOY_LOCK.read_text(encoding="utf-8"))
            old_pid = int(info.get("pid") or 0)
            if _pid_alive(old_pid):
                return False
        except Exception:
            pass
    DEPLOY_LOCK.write_text(
        json.dumps({"pid": os.getpid(), "started_at": datetime.now().isoformat(timespec="seconds")}),
        encoding="utf-8",
    )
    return True


def _release_deploy_lock() -> None:
    try:
        DEPLOY_LOCK.unlink(missing_ok=True)
    except OSError:
        pass


def _radar_lock_busy() -> bool:
    if not RADAR_LOCK.exists():
        return False
    try:
        info = json.loads(RADAR_LOCK.read_text(encoding="utf-8"))
        pid = int(info.get("pid") or 0)
        return _pid_alive(pid)
    except Exception:
        return False


def _wait_radar_lock(timeout_s: int = 60) -> bool:
    deadline = time.time() + max(0, timeout_s)
    while time.time() <= deadline:
        if not _radar_lock_busy():
            return True
        time.sleep(2.0)
    return not _radar_lock_busy()


def _run_git(repo_dir: Path, args: list[str], timeout_s: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )


def compile_check(repo_dir: Path) -> tuple[bool, str]:
    """Compila todos os módulos sw_*.py antes de reiniciar qualquer serviço."""
    py_files = sorted(repo_dir.glob("sw_*.py"))
    if not py_files:
        return True, ""
    res = subprocess.run(
        [sys.executable, "-m", "py_compile", *[str(p) for p in py_files]],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if res.returncode == 0:
        return True, ""
    err = (res.stderr or res.stdout or "py_compile failed").strip()
    return False, err[:800]


def sync_repo(repo_dir: Path, branch: str = "main") -> dict:
    """Verifica working tree, busca origin/<branch>, aplica ff-only e faz rollback se py_compile falhar."""
    st = _run_git(repo_dir, ["status", "--porcelain", "--untracked-files=no"], timeout_s=15)
    if st.returncode != 0:
        return {"status": "pull_failed", "detail": (st.stderr or st.stdout or "git status error").strip()}
    if st.stdout.strip():
        return {"status": "dirty", "detail": st.stdout.strip()[:600]}

    fetch = _run_git(repo_dir, ["fetch", "origin", branch], timeout_s=30)
    if fetch.returncode != 0:
        return {"status": "pull_failed", "detail": (fetch.stderr or fetch.stdout or "git fetch error").strip()[:600]}

    head_res = _run_git(repo_dir, ["rev-parse", "HEAD"], timeout_s=10)
    rem_res = _run_git(repo_dir, ["rev-parse", f"origin/{branch}"], timeout_s=10)
    if head_res.returncode != 0 or rem_res.returncode != 0:
        return {
            "status": "pull_failed",
            "detail": (head_res.stderr or rem_res.stderr or "rev-parse error").strip()[:600],
        }
    old_sha = head_res.stdout.strip()
    remote_sha = rem_res.stdout.strip()

    if old_sha == remote_sha:
        return {"status": "up_to_date", "old_sha": old_sha, "new_sha": old_sha, "changed_files": []}

    pull = _run_git(repo_dir, ["pull", "--ff-only", "origin", branch], timeout_s=45)
    if pull.returncode != 0:
        return {
            "status": "pull_failed",
            "old_sha": old_sha,
            "detail": (pull.stderr or pull.stdout or "git pull --ff-only error").strip()[:600],
        }

    new_sha = _run_git(repo_dir, ["rev-parse", "HEAD"], timeout_s=10).stdout.strip()
    commit_msg = _run_git(repo_dir, ["log", "-1", "--pretty=%s"], timeout_s=10).stdout.strip()
    diff_out = _run_git(repo_dir, ["diff", "--name-only", f"{old_sha}..{new_sha}"], timeout_s=15).stdout
    changed_files = [ln.strip() for ln in diff_out.splitlines() if ln.strip()]

    ok, err = compile_check(repo_dir)
    if not ok:
        _run_git(repo_dir, ["reset", "--hard", old_sha], timeout_s=20)
        return {
            "status": "rollback",
            "old_sha": old_sha,
            "failed_sha": new_sha,
            "commit_msg": commit_msg,
            "changed_files": changed_files,
            "error": err,
        }

    return {
        "status": "updated",
        "old_sha": old_sha,
        "new_sha": new_sha,
        "commit_msg": commit_msg,
        "changed_files": changed_files,
    }


def _run_one_shot_cleanup(repo_dir: Path) -> dict:
    db_path = repo_dir / "dados" / "sw_mercado.db"
    if not db_path.exists():
        return {"skipped": True, "total_changed": 0}
    code = (
        "from pathlib import Path; import json, sys, sw_db; "
        "c = sw_db.get_connection(Path(sys.argv[1])); "
        "r = sw_db.cleanup_legacy_bad_rows(c); "
        "c.close(); "
        "print(json.dumps(r))"
    )
    res = subprocess.run(
        [sys.executable, "-c", code, str(db_path)],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if res.returncode != 0:
        return {"error": (res.stderr or res.stdout).strip()[:400], "total_changed": 0}
    for ln in reversed(res.stdout.splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except Exception:
                break
    return {"total_changed": 0}


def _kill_wpp_profile_chromes() -> None:
    ps = (
        "$procs = Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { "
        "$_.CommandLine -like '*wpp_profile*' -and $_.CommandLine -notlike '*--type=*' }; "
        "foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=12)
    except Exception:
        pass


def _restart_wpp_task() -> bool:
    if WPP_LIVE_LOCK.exists():
        try:
            info = json.loads(WPP_LIVE_LOCK.read_text(encoding="utf-8"))
            pid = int(info.get("pid") or 0)
            if _pid_alive(pid):
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=8)
        except Exception:
            pass
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Stop-ScheduledTask -TaskName 'RadarSW_WhatsApp' -ErrorAction SilentlyContinue"],
            capture_output=True,
            timeout=10,
        )
    except Exception:
        pass
    _kill_wpp_profile_chromes()
    try:
        WPP_LIVE_LOCK.unlink(missing_ok=True)
    except OSError:
        pass
    time.sleep(1.5)
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName 'RadarSW_WhatsApp'"],
            capture_output=True,
            text=True,
            timeout=12,
        )
        return res.returncode == 0
    except Exception:
        return False


def _probe_web(timeout_s: float = 5.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/status", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def _restart_web_task(delay_before_s: float = 0.0) -> bool:
    if delay_before_s > 0:
        time.sleep(delay_before_s)
    my_pid = os.getpid()
    ps_stop = (
        "Stop-ScheduledTask -TaskName 'RadarSW_Web' -ErrorAction SilentlyContinue; "
        f"$me = {my_pid}; "
        "$procs = Get-CimInstance Win32_Process | Where-Object { "
        "$_.Name -match '^python' -and $_.CommandLine -like '*sw_web.py*' -and $_.ProcessId -ne $me }; "
        "foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_stop], capture_output=True, timeout=12)
    except Exception:
        pass
    time.sleep(1.0)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Start-ScheduledTask -TaskName 'RadarSW_Web'"],
            capture_output=True,
            timeout=12,
        )
    except Exception:
        return False
    return _probe_web(timeout_s=5.0)


def _save_deploy_meta(db_path: Path, summary: dict) -> None:
    if not db_path.exists():
        return
    conn = sw_db.get_connection(db_path)
    try:
        sw_db.set_meta(conn, "autodeploy_last_run", json.dumps(summary, ensure_ascii=False))
    finally:
        conn.close()


def _notify_discord(summary: dict, env_path: Path) -> None:
    status = summary.get("status")
    if status not in ("updated", "rollback", "dirty", "pull_failed"):
        return
    webhook_url = sw_discord.load_webhook_url(env_path)
    if not webhook_url:
        return

    now_s = datetime.now().strftime("%d/%m %H:%M")
    if status == "updated":
        old_short = (summary.get("old_sha") or "")[:7]
        new_short = (summary.get("new_sha") or "")[:7]
        files = summary.get("changed_files") or []
        files_txt = ", ".join(f"`{f}`" for f in files[:10]) + (f" (+{len(files) - 10})" if len(files) > 10 else "")
        restarted = summary.get("restarted") or []
        cleanup = summary.get("cleanup") or {}
        cleanup_txt = (
            f"\n• Limpeza legada: `{cleanup.get('total_changed', 0)}` linha(s)"
            if cleanup.get("total_changed", 0) > 0
            else ""
        )
        desc = (
            f"**Commit:** `{old_short} → {new_short}` — {summary.get('commit_msg') or '(sem mensagem)'}\n"
            f"**Arquivos:** {files_txt or '—'}\n"
            f"**Ações:** {', '.join(restarted) if restarted else 'apenas código atualizado'}"
            f"{cleanup_txt}"
        )
        title = "🚀 Auto-Deploy concluído no notebook"
        color = 0x2ECC71
    elif status == "rollback":
        desc = (
            f"O commit `{(summary.get('failed_sha') or '')[:7]}` falhou no `py_compile` e foi **revertido** para "
            f"`{(summary.get('old_sha') or '')[:7]}`.\n"
            f"```text\n{(summary.get('error') or '')[:700]}\n```"
        )
        title = "🛡️ Auto-Deploy — Rollback automático"
        color = 0xE74C3C
    else:
        desc = f"Motivo: `{status}`\n```text\n{(summary.get('detail') or '')[:600]}\n```"
        title = "⚠️ Auto-Deploy pausado"
        color = 0xE67E22

    payload = {
        "content": "",
        "allowed_mentions": {"parse": []},
        "embeds": [
            {
                "title": title,
                "description": desc,
                "color": color,
                "footer": {"text": f"Gatilho: {summary.get('trigger', 'manual')} • {now_s}"},
            }
        ],
    }
    try:
        sw_discord.post_webhook(webhook_url, payload)
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="GitOps Auto-Deploy seguro do Radar Contas SW.")
    parser.add_argument("--branch", default="main", help="Branch para sincronizar (padrão: main).")
    parser.add_argument("--trigger", default="manual", choices=["scheduled", "web", "manual", "setup"])
    parser.add_argument("--force-export", action="store_true", help="Força re-exportação de HTML e Excel.")
    parser.add_argument("--restart-all", action="store_true", help="Reinicia RadarSW_WhatsApp e RadarSW_Web.")
    parser.add_argument("--no-restart", action="store_true", help="Não reinicia tarefas agendadas.")
    parser.add_argument("--no-discord", action="store_true", help="Não envia notificação ao Discord.")
    args = parser.parse_args()

    if not _acquire_deploy_lock():
        print("AUTODEPLOY_LOCK_BUSY", flush=True)
        return 0

    try:
        if args.trigger in ("scheduled", "web") and not _wait_radar_lock(timeout_s=60):
            print("RADAR_LOCK_BUSY_SKIP", flush=True)
            return 0

        sync_res = sync_repo(BASE_DIR, branch=args.branch)
        status = sync_res["status"]
        changed = sync_res.get("changed_files") or []
        actions = compute_actions(changed)

        cleanup_res = {"skipped": True, "total_changed": 0}
        restarted: list[str] = []

        if status in ("updated", "up_to_date"):
            if actions["pip_install"]:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-r", str(BASE_DIR / "requirements.txt")],
                    cwd=str(BASE_DIR),
                    timeout=180,
                )
                restarted.append("pip install")

            if status == "updated" or args.force_export or args.trigger == "setup":
                cleanup_res = _run_one_shot_cleanup(BASE_DIR)
                if cleanup_res.get("total_changed", 0) > 0:
                    actions["export"] = True

            if actions["export"] or args.force_export:
                exp = subprocess.run(
                    [sys.executable, str(BASE_DIR / "sw_fb_excel.py"), "--output", str(DEFAULT_XLSX), "--export-only"],
                    cwd=str(BASE_DIR),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                )
                if exp.returncode == 0:
                    restarted.append("HTML+Excel")
                else:
                    restarted.append("HTML+Excel(erro)")

            if not args.no_restart:
                if actions["restart_wpp"] or args.restart_all:
                    ok_wpp = _restart_wpp_task()
                    restarted.append("RadarSW_WhatsApp" if ok_wpp else "RadarSW_WhatsApp(erro)")
                if actions["restart_web"] or args.restart_all:
                    delay_s = 1.5 if args.trigger == "web" else 0.0
                    ok_web = _restart_web_task(delay_before_s=delay_s)
                    restarted.append("RadarSW_Web" if ok_web else "RadarSW_Web(erro)")

        summary = {
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "trigger": args.trigger,
            "status": status,
            "old_sha": sync_res.get("old_sha"),
            "new_sha": sync_res.get("new_sha"),
            "failed_sha": sync_res.get("failed_sha"),
            "commit_msg": sync_res.get("commit_msg"),
            "changed_files": changed,
            "actions": actions,
            "restarted": restarted,
            "cleanup": cleanup_res,
            "error": sync_res.get("error") or sync_res.get("detail"),
        }

        if status != "up_to_date" or args.force_export or args.restart_all or cleanup_res.get("total_changed", 0) > 0:
            _save_deploy_meta(DEFAULT_DB, summary)

        if not args.no_discord:
            _notify_discord(summary, DEFAULT_ENV)

        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 1 if status in ("rollback", "pull_failed") else 0
    finally:
        _release_deploy_lock()


if __name__ == "__main__":
    raise SystemExit(main())
