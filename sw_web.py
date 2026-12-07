"""Mini servidor HTTP local (somente leitura) para acessar radar_sw.html e Excel na rede Wi-Fi."""

import argparse
import json
import sqlite3
import subprocess
import sys
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import sw_db
import sw_html

BASE_DIR = Path(__file__).resolve().parent
HTML_PATH = BASE_DIR / "radar_sw.html"
XLSX_PATH = BASE_DIR / "sw_contas_fb.xlsx"
DB_PATH = BASE_DIR / "dados" / "sw_mercado.db"


def _read_status() -> dict:
    info: dict = {
        "ok": True,
        "now": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "html_exists": HTML_PATH.exists(),
        "html_updated_at": (
            datetime.fromtimestamp(HTML_PATH.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            if HTML_PATH.exists()
            else None
        ),
        "xlsx_exists": XLSX_PATH.exists(),
        "total_contas": None,
        "total_vendidas": None,
        "wpp_last_scan": None,
        "fb_last_scan": None,
        "autodeploy_last_run": None,
    }
    if DB_PATH.exists():
        try:
            conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=3)
            cur = conn.cursor()
            tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            for cand in ("anuncios", "accounts", "contas"):
                if cand in tables:
                    q = f"SELECT COUNT(*) FROM {cand} WHERE status='ativo'" if cand == "anuncios" else f"SELECT COUNT(*) FROM {cand}"
                    info["total_contas"] = cur.execute(q).fetchone()[0]
                    if cand == "anuncios":
                        info["total_vendidas"] = cur.execute("SELECT COUNT(*) FROM anuncios WHERE status='vendido'").fetchone()[0]
                    break
            if "radar_meta" in tables:
                cols = [r[1] for r in cur.execute("PRAGMA table_info(radar_meta)").fetchall()]
                if len(cols) >= 2:
                    rows = dict(cur.execute(f"SELECT {cols[0]}, {cols[1]} FROM radar_meta").fetchall())
                    info["wpp_last_scan"] = rows.get("wpp_last_scan_ts")
                    info["wpp_live_heartbeat"] = rows.get("wpp_live_heartbeat")
                    info["fb_last_scan"] = rows.get("fb_last_scan_ts")
                    raw_deploy = rows.get("autodeploy_last_run")
                    if raw_deploy:
                        try:
                            info["autodeploy_last_run"] = json.loads(raw_deploy)
                        except Exception:
                            info["autodeploy_last_run"] = raw_deploy
            conn.close()
        except Exception as exc:
            info["db_note"] = str(exc)
    return info


def _spawn_autodeploy(force_export: bool = False) -> bool:
    script = BASE_DIR / "sw_autodeploy.py"
    if not script.exists():
        return False
    cmd = [sys.executable, str(script), "--trigger", "web"]
    if force_export:
        cmd.append("--force-export")
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        subprocess.Popen(
            cmd,
            cwd=str(BASE_DIR),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
        )
        return True
    except Exception:
        return False


class RadarWebHandler(BaseHTTPRequestHandler):
    server_version = "RadarSWWeb/1.0"

    def log_message(self, format: str, *args) -> None:
        return  # silencioso para rodar 24/7 sem poluir disco

    def _send_bytes(self, data: bytes, content_type: str, filename: str | None = None) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: HTTPStatus, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        if path not in ("/api/mark-sold", "/api/reopen", "/api/deploy"):
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        try:
            length = min(int(self.headers.get("Content-Length") or "0"), 65536)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            body = json.loads(raw.decode("utf-8", errors="replace")) if raw.strip() else {}
            if not isinstance(body, dict):
                raise ValueError("not a dict")
        except Exception:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_payload"})
            return

        if path == "/api/deploy":
            started = _spawn_autodeploy(force_export=bool(body.get("force_export")))
            if not started:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "deploy_spawn_failed"})
                return
            self._send_json(HTTPStatus.ACCEPTED, {"ok": True, "started": True, "trigger": "web"})
            return

        try:
            aid = int(body.get("id") or 0)
        except Exception:
            aid = 0
        if aid <= 0 or not DB_PATH.exists():
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_id_or_db"})
            return

        conn = sw_db.get_connection(DB_PATH)
        try:
            if path == "/api/mark-sold":
                motivo = str(body.get("motivo") or "manual")[:40]
                row = sw_db.mark_account_sold(conn, aid, motivo=motivo)
                if not row:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                    return
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(HTTPStatus.OK, {"ok": True, "id": aid, "status": "vendido"})
            else:
                ok = sw_db.reopen_account(conn, aid)
                if not ok:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found_or_active"})
                    return
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(HTTPStatus.OK, {"ok": True, "id": aid, "status": "ativo"})
        finally:
            conn.close()

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path in ("/", "/radar_sw.html"):
            if not HTML_PATH.exists():
                msg = "<h1>radar_sw.html ainda não foi gerado. Aguarde a próxima varredura.</h1>".encode("utf-8")
                self._send_bytes(msg, "text/html; charset=utf-8")
                return
            self._send_bytes(HTML_PATH.read_bytes(), "text/html; charset=utf-8")
            return

        if path in ("/sw_contas_fb.xlsx", "/excel"):
            if not XLSX_PATH.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "Planilha ainda nao gerada.")
                return
            self._send_bytes(
                XLSX_PATH.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename="sw_contas_fb.xlsx",
            )
            return

        if path == "/status":
            payload = json.dumps(_read_status(), ensure_ascii=False, indent=2).encode("utf-8")
            self._send_bytes(payload, "application/json; charset=utf-8")
            return

        # Qualquer outro arquivo (.env, dados/, .py) fica bloqueado
        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor HTTP local somente leitura do Radar SW.")
    parser.add_argument("--host", default="0.0.0.0", help="Endereço de bind (padrão: 0.0.0.0).")
    parser.add_argument("--port", type=int, default=8080, help="Porta HTTP (padrão: 8080).")
    args = parser.parse_args()

    httpd = ThreadingHTTPServer((args.host, args.port), RadarWebHandler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
