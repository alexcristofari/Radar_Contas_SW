"""Mini servidor HTTP local (somente leitura) para acessar radar_sw.html e Excel na rede Wi-Fi."""

import argparse
import ctypes
import gzip
import ipaddress
import json
import re
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import sw_ai_parser
import sw_db
import sw_discord
import sw_html

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
HTML_PATH = BASE_DIR / "radar_sw.html"
XLSX_PATH = BASE_DIR / "sw_contas_fb.xlsx"
DB_PATH = BASE_DIR / "dados" / "sw_mercado.db"

_WEB_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _serve_web_file(rel_path: str) -> tuple[bytes, str] | None:
    clean = (rel_path or "").lstrip("/").replace("\\", "/")
    if not clean or ".." in clean.split("/"):
        return None
    try:
        web_root = WEB_DIR.resolve()
        target = (web_root / clean).resolve()
        if not target.is_relative_to(web_root):
            return None
        mime = _WEB_MIME.get(target.suffix.lower())
        if not mime or not target.is_file():
            return None
        return target.read_bytes(), mime
    except Exception:
        return None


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
        "total_expiradas": None,
        "wpp_last_scan": None,
        "fb_last_scan": None,
        "fb_last_timings": None,
        "autodeploy_last_run": None,
        "market_floors_last_run": None,
        "market_floors_last_error": None,
        "pa_floors_last_run": None,
        "ld_meta_last_run": None,
        "gemini_configured": False,
        "gemini_model": sw_ai_parser.DEFAULT_MODEL,
        "ai_parser_stats": None,
        "discord_configured": False,
        "discord_sniper_only": True,
        "discord_last_sent_ts": None,
        "discord_last_error": None,
        "discord_sniper_sent_total": 0,
        "meu_estoque_ativas": 0,
        "meu_estoque_vendidas": 0,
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
                        info["total_expiradas"] = cur.execute("SELECT COUNT(*) FROM anuncios WHERE status='expirado'").fetchone()[0]
                    break
            if "meu_estoque" in tables:
                info["meu_estoque_ativas"] = cur.execute("SELECT COUNT(*) FROM meu_estoque WHERE status='estoque'").fetchone()[0]
                info["meu_estoque_vendidas"] = cur.execute("SELECT COUNT(*) FROM meu_estoque WHERE status='vendida'").fetchone()[0]
            if "radar_meta" in tables:
                cols = [r[1] for r in cur.execute("PRAGMA table_info(radar_meta)").fetchall()]
                if len(cols) >= 2:
                    rows = dict(cur.execute(f"SELECT {cols[0]}, {cols[1]} FROM radar_meta").fetchall())
                    info["wpp_last_scan"] = rows.get("wpp_last_scan_ts")
                    info["wpp_live_heartbeat"] = rows.get("wpp_live_heartbeat")
                    info["wpp_live_status"] = rows.get("wpp_live_status")
                    info["wpp_last_24h_sweep_ts"] = rows.get("wpp_last_24h_sweep_ts")
                    info["wpp_sweep_24h_requested_at"] = rows.get("wpp_sweep_24h_requested_at")
                    info["fb_last_scan"] = rows.get("fb_last_scan_ts")
                    info["market_floors_last_run"] = rows.get("market_floors_last_run")
                    info["market_floors_last_error"] = rows.get("market_floors_last_error")
                    info["pa_floors_last_run"] = rows.get("pa_floors_last_run")
                    info["ld_meta_last_run"] = rows.get("ld_meta_last_run")
                    info["discord_last_sent_ts"] = rows.get("discord_last_sent_ts")
                    info["discord_last_error"] = rows.get("discord_last_error")
                    info["discord_sniper_sent_total"] = sw_db.to_int(rows.get("discord_sniper_sent_total")) or 0
                    raw_fb_t = rows.get("fb_last_timings")
                    if raw_fb_t:
                        try:
                            info["fb_last_timings"] = json.loads(raw_fb_t)
                        except Exception:
                            info["fb_last_timings"] = raw_fb_t
                    raw_ai = rows.get("ai_parser_stats")
                    if raw_ai:
                        try:
                            info["ai_parser_stats"] = json.loads(raw_ai)
                        except Exception:
                            info["ai_parser_stats"] = raw_ai
                    raw_deploy = rows.get("autodeploy_last_run")
                    if raw_deploy:
                        try:
                            info["autodeploy_last_run"] = json.loads(raw_deploy)
                        except Exception:
                            info["autodeploy_last_run"] = raw_deploy
            conn.close()
        except Exception as exc:
            info["db_note"] = str(exc)
    env_p = BASE_DIR / ".env"
    if env_p.exists():
        try:
            for ln in env_p.read_text(encoding="utf-8", errors="replace").splitlines():
                s = ln.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                kn = k.strip()
                val = v.strip().strip('"').strip("'")
                if kn == "GEMINI_API_KEY":
                    info["gemini_configured"] = bool(val)
                elif kn == "GEMINI_MODEL" and val:
                    info["gemini_model"] = val
                elif kn == "DISCORD_WEBHOOK_URL":
                    info["discord_configured"] = bool(val)
        except OSError:
            pass
    return info


def _is_lan_client(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address((ip_str or "").strip())
        return bool(ip.is_private or ip.is_loopback)
    except ValueError:
        return False


def _upsert_env_vars(env_path: Path, updates: dict[str, str]) -> None:
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8", errors="replace").splitlines()
    remaining = {k: str(v) for k, v in updates.items()}
    out_lines: list[str] = []
    for ln in lines:
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in remaining:
                out_lines.append(f"{k}={remaining.pop(k)}")
                continue
        out_lines.append(ln)
    for k, v in remaining.items():
        out_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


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


def _spawn_market_floors(include_meta: bool = True) -> bool:
    script = BASE_DIR / "sw_market_floor.py"
    if not script.exists():
        return False
    cmd = [sys.executable, str(script), "--eldorado"]
    if include_meta:
        cmd.append("--meta")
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


_DASHBOARD_CACHE_LOCK = threading.Lock()
_DASHBOARD_CACHE: dict = {"ts": 0.0, "json_bytes": b"", "gzip_bytes": b""}


def _invalidate_dashboard_cache() -> None:
    with _DASHBOARD_CACHE_LOCK:
        _DASHBOARD_CACHE["ts"] = 0.0
        _DASHBOARD_CACHE["json_bytes"] = b""
        _DASHBOARD_CACHE["gzip_bytes"] = b""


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
        if getattr(self, "command", "") == "POST":
            _invalidate_dashboard_cache()
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        allowed_posts = (
            "/api/mark-sold",
            "/api/reopen",
            "/api/deploy",
            "/api/config/gemini",
            "/api/config/discord",
            "/api/discord/test",
            "/api/wpp-sweep-24h",
            "/api/market-floors/refresh",
            "/api/market-floors/manual",
            "/api/market-floors/pa-sync",
            "/api/ld-meta/apply-tier",
            "/api/inventory/save",
            "/api/inventory/sell",
            "/api/inventory/delete",
            "/api/inventory/price-check",
            "/api/watchlist/toggle",
            "/api/watchlist/save",
            "/api/watchlist/deep-scan",
            "/api/watchlist/delete",
        )
        if path not in allowed_posts:
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        try:
            max_body = 2097152 if path == "/api/market-floors/pa-sync" else 65536
            length = min(int(self.headers.get("Content-Length") or "0"), max_body)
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

        if path == "/api/config/gemini":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            api_key = str(body.get("api_key") or "").strip()
            model = str(body.get("model") or sw_ai_parser.DEFAULT_MODEL).strip()
            if not api_key or len(api_key) > 256 or "\r" in api_key or "\n" in api_key:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_api_key"})
                return
            if not re.fullmatch(r"[A-Za-z0-9._-]{3,64}", model):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_model"})
                return
            _upsert_env_vars(BASE_DIR / ".env", {"GEMINI_API_KEY": api_key, "GEMINI_MODEL": model})
            self._send_json(HTTPStatus.OK, {"ok": True, "gemini_configured": True, "gemini_model": model})
            return

        if path == "/api/config/discord":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            webhook_url = str(body.get("webhook_url") or "").strip()
            valid_prefix = webhook_url.startswith("https://discord.com/api/webhooks/") or webhook_url.startswith("https://discordapp.com/api/webhooks/")
            if not valid_prefix or len(webhook_url) > 300 or "\r" in webhook_url or "\n" in webhook_url:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_webhook_url"})
                return
            _upsert_env_vars(BASE_DIR / ".env", {"DISCORD_WEBHOOK_URL": webhook_url})
            if DB_PATH.exists():
                conn = sw_db.get_connection(DB_PATH)
                try:
                    sw_db.set_meta(conn, "discord_last_error", "")
                finally:
                    conn.close()
            self._send_json(HTTPStatus.OK, {"ok": True, "discord_configured": True})
            return

        if path == "/api/discord/test":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            webhook_url = sw_discord.load_webhook_url(BASE_DIR / ".env")
            if not webhook_url:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "webhook_missing"})
                return
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            try:
                status = sw_discord.post_webhook(webhook_url, {
                    "content": "",
                    "allowed_mentions": {"parse": []},
                    "embeds": [{
                        "title": "Radar SW — Teste do Modo Sniper Puro",
                        "description": (
                            "Conexão ativa entre o notebook e o Discord.\n"
                            "• A partir de agora você só recebe **@everyone em Snipers reais**: Global/EU, até R$ 1.000, post <= 24h e lucro líquido real no Nubank >= R$ 500–600.\n"
                            "• Contas comuns, Ásia e anônimas ficam em silêncio."
                        ),
                        "color": sw_discord.COLOR_BARGAIN,
                        "footer": {"text": f"Teste enviado via painel • {now_s}"},
                    }],
                })
                if DB_PATH.exists():
                    conn = sw_db.get_connection(DB_PATH)
                    try:
                        sw_db.set_meta(conn, "discord_last_sent_ts", now_s)
                        sw_db.set_meta(conn, "discord_last_error", "")
                    finally:
                        conn.close()
                self._send_json(HTTPStatus.OK, {"ok": True, "http_status": status, "sent_at": now_s})
            except Exception as exc:
                err_txt = str(exc)[:180]
                if DB_PATH.exists():
                    conn = sw_db.get_connection(DB_PATH)
                    try:
                        sw_db.set_meta(conn, "discord_last_error", f"{now_s}: {err_txt}")
                    finally:
                        conn.close()
                self._send_json(HTTPStatus.BAD_GATEWAY, {"ok": False, "error": err_txt})
            return

        if path == "/api/wpp-sweep-24h":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            req_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = sw_db.get_connection(DB_PATH)
            try:
                sw_db.set_meta(conn, "wpp_sweep_24h_requested_at", req_ts)
            finally:
                conn.close()
            self._send_json(HTTPStatus.ACCEPTED, {"ok": True, "queued": True, "requested_at": req_ts})
            return

        if path == "/api/market-floors/pa-sync":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            offers = body.get("offers")
            if not isinstance(offers, list) or not offers:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "empty_offers"})
                return
            servers = tuple(str(s) for s in (body.get("servers") or ["Global", "Europa"]) if str(s) in ("Global", "Europa"))
            ld_counts = tuple(int(q) for q in (body.get("ld_counts") or [4, 5, 6, 7, 8]) if str(q).isdigit())
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            import sw_inventory_pricer
            import sw_market_floor
            conn = sw_db.get_connection(DB_PATH)
            try:
                snap = sw_db.record_intl_offers_snapshot(conn, offers, plataforma="PlayerAuctions", now_s=now_s)
                saved = sw_market_floor.aggregate_offers_to_floors(
                    conn,
                    offers,
                    plataforma="PlayerAuctions",
                    fonte="assistido_pa",
                    servers=servers or ("Global", "Europa"),
                    ld_counts=ld_counts or (4, 5, 6, 7, 8),
                )
                sw_db.set_meta(conn, "pa_floors_last_run", now_s)
                sw_inventory_pricer.price_all_active_inventory(conn, fetch_live=False)
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "offers_recorded": snap,
                        "floors_saved": len(saved),
                        "updated_at": now_s,
                    },
                )
            finally:
                conn.close()
            return

        if path == "/api/market-floors/refresh":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            started = _spawn_market_floors(include_meta=True)
            if not started:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "market_floors_spawn_failed"})
                return
            self._send_json(HTTPStatus.ACCEPTED, {"ok": True, "started": True})
            return

        if path == "/api/market-floors/manual":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            plat = str(body.get("plataforma") or "PlayerAuctions").strip()
            srv = str(body.get("servidor") or "Global").strip()
            qtd = sw_db.to_int(body.get("qtd_lds"))
            min_usd = sw_db.to_num(body.get("min_real_usd"))
            p25_usd = sw_db.to_num(body.get("p25_usd"))
            p50_usd = sw_db.to_num(body.get("p50_usd"))
            if plat not in ("PlayerAuctions", "Eldorado") or srv not in ("Global", "Europa") or qtd not in (4, 5, 6, 7, 8, 9):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_floor_target"})
                return
            if min_usd is None or float(min_usd) <= 0:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_price_usd"})
                return
            min_v = round(float(min_usd), 2)
            p25_v = round(float(p25_usd), 2) if (p25_usd and float(p25_usd) > 0) else min_v
            p50_v = round(float(p50_usd), 2) if (p50_usd and float(p50_usd) > 0) else round(max(p25_v, min_v) * 1.20, 2)
            now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = sw_db.get_connection(DB_PATH)
            try:
                saved = sw_db.upsert_market_floor(
                    conn,
                    plataforma=plat,
                    servidor=srv,
                    qtd_lds=int(qtd),
                    amostras=1,
                    min_real_usd=min_v,
                    p10_usd=min_v,
                    p25_usd=p25_v,
                    p50_usd=p50_v,
                    p75_usd=p50_v,
                    top_links=[],
                    fonte="manual",
                    atualizado_em=now_s,
                )
                if plat == "PlayerAuctions":
                    sw_db.set_meta(conn, "pa_floors_last_run", now_s)
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "floor": saved,
                        "market_floors_intl": sw_db.list_market_floors(conn),
                    },
                )
            finally:
                conn.close()
            return

        if path == "/api/ld-meta/apply-tier":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            ld_name = str(body.get("ld_canonico") or "").strip()
            new_tier = str(body.get("new_tier") or "").strip().upper()
            if not ld_name or new_tier not in ("SSS", "SS", "S+", "S", "A", "B", "C"):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_tier_request"})
                return
            conn = sw_db.get_connection(DB_PATH)
            try:
                updated = sw_db.apply_tier_suggestion(conn, ld_name, new_tier, BASE_DIR / "tiers_ld.json")
                if not updated:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "tier_apply_failed"})
                    return
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "updated": updated,
                        "ld_market_value": sw_db.list_ld_market_values(conn),
                    },
                )
            finally:
                conn.close()
            return

        if not DB_PATH.exists():
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
            return

        if path == "/api/inventory/price-check":
            client_ip = (self.client_address[0] if self.client_address else "")
            if not _is_lan_client(client_ip):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "lan_only"})
                return
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            import sw_inventory_pricer

            conn = sw_db.get_connection(DB_PATH)
            try:
                evals = sw_inventory_pricer.price_all_active_inventory(conn, fetch_live=bool(body.get("live", True)))
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(HTTPStatus.OK, {"ok": True, "count": len(evals), "inventory_evals": evals})
            finally:
                conn.close()
            return

        if path.startswith("/api/watchlist/"):
            import sw_watchlist
            conn = sw_db.get_connection(DB_PATH)
            try:
                fx = sw_db.get_fx_rates(conn)
                if path == "/api/watchlist/toggle":
                    aid = sw_db.to_int(body.get("anuncio_id") or body.get("id"))
                    if not aid or aid <= 0:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_anuncio_id"})
                        return
                    res = sw_watchlist.toggle_watchlist_from_anuncio(conn, aid)
                    sw_html.export_html(conn, HTML_PATH)
                    self._send_json(HTTPStatus.OK, {
                        "ok": True,
                        "action": res["action"],
                        "item": res["item"],
                        "items": sw_watchlist.list_watchlist(conn, fx_rates=fx),
                        "watchlist_ids": sw_watchlist.list_watchlist_anuncio_ids(conn),
                        "buyer_profile": sw_watchlist.compute_buyer_profile(conn),
                    })
                    return

                if path == "/api/watchlist/save":
                    item = sw_watchlist.upsert_watchlist_item(conn, body)
                    sw_html.export_html(conn, HTML_PATH)
                    self._send_json(HTTPStatus.OK, {
                        "ok": True,
                        "item": item,
                        "items": sw_watchlist.list_watchlist(conn, fx_rates=fx),
                        "watchlist_ids": sw_watchlist.list_watchlist_anuncio_ids(conn),
                        "buyer_profile": sw_watchlist.compute_buyer_profile(conn),
                    })
                    return

                wid = sw_db.to_int(body.get("id"))
                if not wid or wid <= 0:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_id"})
                    return

                if path == "/api/watchlist/deep-scan":
                    item = sw_watchlist.run_deep_scan_for_watchlist(conn, wid)
                    sw_html.export_html(conn, HTML_PATH)
                    self._send_json(HTTPStatus.OK, {
                        "ok": True,
                        "item": item,
                        "items": sw_watchlist.list_watchlist(conn, fx_rates=fx),
                        "watchlist_ids": sw_watchlist.list_watchlist_anuncio_ids(conn),
                        "buyer_profile": sw_watchlist.compute_buyer_profile(conn),
                    })
                    return

                # /api/watchlist/delete
                if not sw_watchlist.delete_watchlist_item(conn, wid):
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                    return
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(HTTPStatus.OK, {
                    "ok": True,
                    "id": wid,
                    "items": sw_watchlist.list_watchlist(conn, fx_rates=fx),
                    "watchlist_ids": sw_watchlist.list_watchlist_anuncio_ids(conn),
                    "buyer_profile": sw_watchlist.compute_buyer_profile(conn),
                })
                return
            except ValueError as ve:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(ve)})
                return
            finally:
                conn.close()

        if path.startswith("/api/inventory/"):
            conn = sw_db.get_connection(DB_PATH)
            try:
                fx = sw_db.get_fx_rates(conn)
                if path == "/api/inventory/save":
                    item = sw_db.upsert_inventory_item(conn, body, fx_rates=fx)
                    sw_html.export_html(conn, HTML_PATH)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "item": item,
                            "items": sw_db.list_inventory(conn, fx_rates=fx),
                            "summary": sw_db.compute_inventory_summary(conn, fx_rates=fx),
                        },
                    )
                    return

                try:
                    iid = int(body.get("id") or 0)
                except Exception:
                    iid = 0
                if iid <= 0:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_id"})
                    return

                if path == "/api/inventory/sell":
                    p_usd = sw_db.to_num(body.get("preco_venda_usd"))
                    if p_usd is None or float(p_usd) <= 0:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_price_usd"})
                        return
                    plat = str(body.get("plataforma") or body.get("plataforma_venda") or "Eldorado")[:40]
                    taxa = sw_db.to_num(body.get("taxa_pct"))
                    liq = sw_db.to_num(body.get("liquido_brl"))
                    d_venda = str(body.get("data_venda") or "")[:20]
                    item = sw_db.mark_inventory_sold(
                        conn,
                        iid,
                        plataforma=plat,
                        preco_venda_usd=float(p_usd),
                        taxa_pct=float(taxa) if taxa is not None else None,
                        liquido_brl=float(liq) if liq is not None else None,
                        data_venda=d_venda,
                        fx_rates=fx,
                    )
                    if not item:
                        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                        return
                    sw_html.export_html(conn, HTML_PATH)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "item": item,
                            "items": sw_db.list_inventory(conn, fx_rates=fx),
                            "summary": sw_db.compute_inventory_summary(conn, fx_rates=fx),
                        },
                    )
                    return

                # /api/inventory/delete
                if not sw_db.delete_inventory_item(conn, iid):
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                    return
                sw_html.export_html(conn, HTML_PATH)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "id": iid,
                        "items": sw_db.list_inventory(conn, fx_rates=fx),
                        "summary": sw_db.compute_inventory_summary(conn, fx_rates=fx),
                    },
                )
                return
            finally:
                conn.close()

        try:
            aid = int(body.get("id") or 0)
        except Exception:
            aid = 0
        if aid <= 0:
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

        if path in ("/", "/app"):
            asset = _serve_web_file("index.html")
            if asset:
                self._send_bytes(asset[0], asset[1])
                return
            if HTML_PATH.exists():
                self._send_bytes(HTML_PATH.read_bytes(), "text/html; charset=utf-8")
                return
            msg = "<h1>Painel ainda não foi gerado. Aguarde a próxima varredura.</h1>".encode("utf-8")
            self._send_bytes(msg, "text/html; charset=utf-8")
            return

        if path in ("/legacy", "/radar_sw.html"):
            if not HTML_PATH.exists():
                msg = "<h1>radar_sw.html ainda não foi gerado. Aguarde a próxima varredura.</h1>".encode("utf-8")
                self._send_bytes(msg, "text/html; charset=utf-8")
                return
            self._send_bytes(HTML_PATH.read_bytes(), "text/html; charset=utf-8")
            return

        if path.startswith("/web/"):
            asset = _serve_web_file(path[len("/web/"):])
            if asset:
                self._send_bytes(asset[0], asset[1])
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        if path == "/api/dashboard":
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            with _DASHBOARD_CACHE_LOCK:
                now_m = time.monotonic()
                if not _DASHBOARD_CACHE["json_bytes"] or (now_m - _DASHBOARD_CACHE["ts"]) > 15.0:
                    conn = sw_db.get_connection(DB_PATH)
                    try:
                        sw_db.repair_ld_counts_and_prices_v1(conn)
                        payload = sw_html.build_dashboard_payload(conn)
                        payload["server_status"] = _read_status()
                        payload["ok"] = True
                        json_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                        _DASHBOARD_CACHE["json_bytes"] = json_bytes
                        _DASHBOARD_CACHE["gzip_bytes"] = gzip.compress(json_bytes, compresslevel=5)
                        _DASHBOARD_CACHE["ts"] = time.monotonic()
                    finally:
                        conn.close()
                use_gzip = "gzip" in str(self.headers.get("Accept-Encoding") or "").lower()
                out_bytes = _DASHBOARD_CACHE["gzip_bytes"] if use_gzip else _DASHBOARD_CACHE["json_bytes"]
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if use_gzip:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(out_bytes)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.end_headers()
            self.wfile.write(out_bytes)
            return

        if path.startswith("/api/account/"):
            raw_id = path[len("/api/account/"):].strip("/")
            if not raw_id.isdigit() or not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_id_or_db"})
                return
            conn = sw_db.get_connection(DB_PATH)
            try:
                detail = sw_db.get_account_detail(conn, int(raw_id))
                if not detail:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "account": detail})
            finally:
                conn.close()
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

        if path == "/api/watchlist":
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            import sw_watchlist
            conn = sw_db.get_connection(DB_PATH)
            try:
                fx = sw_db.get_fx_rates(conn)
                self._send_json(HTTPStatus.OK, {
                    "ok": True,
                    "items": sw_watchlist.list_watchlist(conn, fx_rates=fx),
                    "watchlist_ids": sw_watchlist.list_watchlist_anuncio_ids(conn),
                    "buyer_profile": sw_watchlist.compute_buyer_profile(conn),
                })
            finally:
                conn.close()
            return

        if path == "/api/inventory":
            if not DB_PATH.exists():
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "db_missing"})
                return
            conn = sw_db.get_connection(DB_PATH)
            try:
                fx = sw_db.get_fx_rates(conn)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "items": sw_db.list_inventory(conn, fx_rates=fx),
                        "summary": sw_db.compute_inventory_summary(conn, fx_rates=fx),
                    },
                )
            finally:
                conn.close()
            return

        # Qualquer outro arquivo (.env, dados/, .py) fica bloqueado
        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")


def _start_windows_keep_awake():
    """Impede o Windows de entrar em suspensão enquanto o servidor estiver ativo (sem travar a tela)."""
    if sys.platform != "win32":
        return lambda: None
    es_continuous = 0x80000000
    es_system_required = 0x00000001
    flags = es_continuous | es_system_required
    try:
        k32 = ctypes.windll.kernel32
        k32.SetThreadExecutionState(flags)
    except Exception:
        return lambda: None

    stop_evt = threading.Event()

    def _keep_loop() -> None:
        while not stop_evt.wait(60.0):
            try:
                k32.SetThreadExecutionState(flags)
            except Exception:
                break

    th = threading.Thread(target=_keep_loop, name="sw_keep_awake", daemon=True)
    th.start()

    def _stop() -> None:
        stop_evt.set()
        try:
            k32.SetThreadExecutionState(es_continuous)
        except Exception:
            pass

    return _stop


def _start_market_scheduler():
    """Agendador leve: dispara 2x/dia (04:15 e 16:15) varredura Eldorado + giro real + Meta LDs."""
    stop_evt = threading.Event()

    def _sched_loop() -> None:
        while not stop_evt.wait(900.0):
            try:
                now_dt = datetime.now()
                hm = (now_dt.hour, now_dt.minute)
                if hm >= (16, 15):
                    slot = f"{now_dt.strftime('%Y-%m-%d')}:pm"
                elif hm >= (4, 15):
                    slot = f"{now_dt.strftime('%Y-%m-%d')}:am"
                else:
                    continue
                if not DB_PATH.exists():
                    continue
                conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=3)
                try:
                    row = conn.execute(
                        "SELECT valor FROM radar_meta WHERE chave='market_floors_last_slot' LIMIT 1"
                    ).fetchone()
                    last_slot = str(row[0] or "") if row else ""
                finally:
                    conn.close()
                if last_slot != slot:
                    rw = sw_db.get_connection(DB_PATH)
                    try:
                        sw_db.set_meta(rw, "market_floors_last_slot", slot)
                    finally:
                        rw.close()
                    _spawn_market_floors(include_meta=True)
            except Exception:
                pass

    th = threading.Thread(target=_sched_loop, name="sw_market_scheduler", daemon=True)
    th.start()
    return lambda: stop_evt.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor HTTP local somente leitura do Radar SW.")
    parser.add_argument("--host", default="0.0.0.0", help="Endereço de bind (padrão: 0.0.0.0).")
    parser.add_argument("--port", type=int, default=8080, help="Porta HTTP (padrão: 8080).")
    args = parser.parse_args()

    stop_keep_awake = _start_windows_keep_awake()
    stop_market_sched = _start_market_scheduler()
    httpd = ThreadingHTTPServer((args.host, args.port), RadarWebHandler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        stop_market_sched()
        stop_keep_awake()


if __name__ == "__main__":
    main()
