"""Despachante de notificações Discord (Webhook 1 canal) conectado ao banco SQLite."""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import sw_db

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_ENV = BASE_DIR / ".env"

COLOR_LUCIFER_BR = 0xFFD700
COLOR_LUCIFER_USD = 0xF1C40F
COLOR_BARGAIN = 0x2ECC71
COLOR_DROP = 0x27AE60
COLOR_SWIFT = 0x3498DB
COLOR_NORMAL = 0x1ABC9C
COLOR_FOREIGN = 0x95A5A6


def load_webhook_url(env_path: Path) -> str:
    env_val = (os.environ.get("DISCORD_WEBHOOK_URL") or "").strip().strip('"').strip("'")
    if env_val:
        return env_val
    if not env_path.exists():
        return ""
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        if k.strip() == "DISCORD_WEBHOOK_URL":
            return v.strip().strip('"').strip("'")
    return ""


TIER_COLORS = {
    "jackpot": COLOR_LUCIFER_BR,
    "focus_5_8": 0xE05297,
    "duo_premium": COLOR_LUCIFER_USD,
    "lucifer_usd": COLOR_LUCIFER_USD,
    "target": COLOR_BARGAIN,
    "bargain": COLOR_BARGAIN,
    "drop": COLOR_DROP,
    "drop_silent": COLOR_DROP,
    "swift": COLOR_SWIFT,
    "normal": COLOR_NORMAL,
    "foreign": COLOR_FOREIGN,
}


def evaluate_sniper_ping(row: dict, g2g: dict | None, alert: dict) -> tuple[bool, str]:
    """Modo Sniper: só dispara @everyone quando a conta vale parar tudo e comprar na hora."""
    if sw_db.is_latam_or_foreign(row):
        return False, ""
    p_now = sw_db.to_num(row.get("preco_brl"))
    if p_now is None or p_now <= 0 or p_now > 1000:
        return False, ""
    if not alert.get("urgent"):
        return False, ""
    if g2g and g2g.get("price_suspect"):
        return False, ""

    profit_mid = (g2g or {}).get("profit_mid")
    profit_min = (g2g or {}).get("profit_min")
    roi_mid = (g2g or {}).get("roi_mid") or 0
    combo_tier = (g2g or {}).get("combo_tier")
    luci = bool(row.get("tem_lucifer"))

    if combo_tier == "mega":
        if (profit_mid is not None and profit_mid >= 400) or (g2g is None and p_now <= 800):
            return True, alert.get("mention") or "@everyone 👑🔥 COMBO GOD-TIER SNIPER!"
        return False, ""

    if luci:
        if profit_mid is not None and profit_mid >= 450 and roi_mid >= 65:
            return True, alert.get("mention") or "@everyone 👑🔥 LÚCIFER SNIPER NO RANGE!"
        return False, ""

    if profit_mid is not None and profit_mid >= 550 and roi_mid >= 75 and (profit_min is not None and profit_min >= 200):
        return True, alert.get("mention") or "@everyone 🎯🔥 SNIPER ALTO LUCRO NO RANGE!"
    return False, ""


def _build_whatsapp_quick_link(row: dict) -> str:
    m = re.search(r"(?:\+?55)?\s*\(?(\d{2})\)?\s*(9?\d{4})[-\s]?(\d{4})", str(row.get("vendedores") or ""))
    if not m:
        return ""
    qtd = row.get("qtd_lds")
    lds_short = str(row.get("lds_texto") or "").strip()[:70]
    msg = f"Opa! Ainda está disponível a conta de {qtd or ''} LDs ({lds_short})? Pago no PIX agora com mid.".strip()
    return f"https://wa.me/55{m.group(1)}{m.group(2)}{m.group(3)}?text={urllib.parse.quote(msg)}"


def classify_account(
    row: dict,
    fx_rates: dict[str, float] | None = None,
    floor_overrides: dict[int, tuple[int, int]] | None = None,
) -> tuple[str, int, int, str]:
    """Retorna (ping_mention, embed_color, sort_rank, tier)."""
    alert = sw_db.evaluate_alert(row, is_bargain=bool(row.get("is_bargain")))
    g2g = sw_db.estimate_resale_margin(row, fx_rates=fx_rates, floor_overrides=floor_overrides)
    is_sniper, mention = evaluate_sniper_ping(row, g2g, alert)
    tier = alert["tier"]
    color = TIER_COLORS.get(tier, COLOR_NORMAL)
    return (mention if is_sniper else ""), color, alert["rank"], tier


def _fmt_brl(val) -> str:
    n = sw_db.to_num(val)
    if n is None:
        return "A combinar"
    return f"R$ {int(round(n)):,}".replace(",", ".")


def _clip(text: str, limit: int = 1000) -> str:
    t = (text or "").strip()
    return (t[: limit - 3] + "...") if len(t) > limit else t


def build_embed(
    row: dict,
    fx_rates: dict[str, float] | None = None,
    floor_overrides: dict[int, tuple[int, int]] | None = None,
) -> tuple[dict, str, int]:
    alert = sw_db.evaluate_alert(row, is_bargain=bool(row.get("is_bargain")))
    g2g = sw_db.estimate_resale_margin(row, fx_rates=fx_rates, floor_overrides=floor_overrides)
    is_sniper, mention = evaluate_sniper_ping(row, g2g, alert)
    tier = alert["tier"]
    color = TIER_COLORS.get(tier, COLOR_NORMAL)
    sort_rank = alert["rank"]
    p_now = sw_db.to_num(row.get("preco_brl"))
    qtd = row.get("qtd_lds")
    qtd_txt = f"{qtd} LDs" if qtd is not None else "Multi-LDs"
    srv = row.get("servidor") or "N/I"
    preco_title = _fmt_brl(p_now) if p_now is not None else (row.get("obs_preco") or "A combinar")

    prefix = (
        "👑 " if tier == "jackpot"
        else "🎯 " if tier == "focus_5_8"
        else "🔥 " if tier == "duo_premium"
        else "💎 " if tier in ("target", "bargain")
        else "📉 " if tier in ("drop", "drop_silent")
        else "⚡ " if (row.get("swift_max") or 0) >= 225
        else ""
    )
    title = _clip(f"{prefix}[{srv}] {qtd_txt} — {preco_title}", 250)

    r_ld_txt = f"\n({_fmt_brl(p_now / qtd)}/LD)" if (p_now and p_now > 0 and qtd and qtd >= 1) else ""
    obs = (row.get("obs_preco") or "").strip()
    obs_txt = f"\n{obs}" if obs and obs != preco_title else ""
    swift = row.get("swift_max")
    runas = (row.get("runas_speed") or "").strip()
    runas_val = f"Swift Max **{swift}**\n{runas}" if swift and runas else (f"Swift Max **{swift}**" if swift else (runas or "—"))

    desc_lines = []
    if g2g and not g2g.get("price_suspect"):
        pm = g2g["profit_mid"]
        pmin = g2g["profit_min"]
        desc_lines.append(
            f"💰 **Lucro Est.: {'+' if pm >= 0 else ''}{_fmt_brl(pm)} ({g2g['roi_mid']}% ROI)** • Piso: {'+' if pmin >= 0 else ''}{_fmt_brl(pmin)}"
        )
    wa_url = _build_whatsapp_quick_link(row)
    if wa_url:
        desc_lines.append(f"[⚡ Chamar no WhatsApp (PIX + mid)]({wa_url})")

    fields = [
        {"name": f"LDs ({row.get('tier_max') or '—'})", "value": _clip(row.get("lds_texto") or "—"), "inline": False},
        {"name": "Preço", "value": _clip(f"**{preco_title}**{r_ld_txt}{obs_txt}"), "inline": True},
        {"name": "vs. Mercado", "value": _clip(row.get("vs_mercado") or "—"), "inline": True},
        {"name": "Runas / Swift", "value": _clip(runas_val), "inline": True},
    ]
    if g2g:
        fields.append({"name": "💰 Revenda G2G (est.)", "value": _clip(g2g["discord_txt"]), "inline": False})
    if row.get("pvp_extras"):
        fields.append({"name": "PvP / Extras", "value": _clip(row["pvp_extras"]), "inline": False})
    fields.append({
        "name": "Vendedor / Origem",
        "value": _clip(f"{row.get('vendedores') or '—'} • {row.get('origens') or '—'}"),
        "inline": False,
    })

    embed: dict = {
        "title": title,
        "color": color,
        "fields": fields,
        "footer": {
            "text": _clip(
                f"Postado: {row.get('data_post') or '?'} • Vezes visto: {row.get('vezes_visto') or 1} • Coleta: {row.get('ultima_vez_visto') or ''}",
                200,
            )
        },
    }
    if desc_lines:
        embed["description"] = "\n".join(desc_lines)
    url = row.get("link_post") or row.get("album_url") or ""
    if url.startswith("http"):
        embed["url"] = url
    return embed, (mention if is_sniper else ""), sort_rank


def _embed_size(embed: dict) -> int:
    return len(json.dumps(embed, ensure_ascii=False))


def build_payloads(
    accounts: list[dict],
    fx_rates: dict[str, float] | None = None,
    floor_overrides: dict[int, tuple[int, int]] | None = None,
) -> list[tuple[dict, list[tuple[int, float | None]]]]:
    decorated = []
    for row in accounts:
        embed, mention, rank = build_embed(row, fx_rates=fx_rates, floor_overrides=floor_overrides)
        p_num = sw_db.to_num(row.get("preco_brl"))
        decorated.append((rank, p_num if p_num is not None else 999999999, row["id"], p_num, mention, embed))
    decorated.sort(key=lambda x: (x[0], x[1], x[2]))

    payloads: list[tuple[dict, list[tuple[int, float | None]]]] = []
    # Agrupa urgentes pelo mesmo tipo de menção (máx 5 por ping) e silenciosos em lotes de até 8
    groups: list[tuple[str, list[tuple[int, float | None, dict]]]] = []
    for _, _, aid, p_num, mention, embed in decorated:
        if not groups or groups[-1][0] != mention:
            groups.append((mention, []))
        groups[-1][1].append((aid, p_num, embed))

    for mention, items in groups:
        max_per_msg = 5 if mention else 8
        cur_embeds: list[dict] = []
        cur_ids: list[tuple[int, float | None]] = []
        cur_chars = 0
        for aid, p_num, embed in items:
            esize = _embed_size(embed)
            if cur_embeds and (len(cur_embeds) >= max_per_msg or cur_chars + esize > 5200):
                payloads.append(({
                    "content": mention,
                    "allowed_mentions": {"parse": ["everyone"] if mention else []},
                    "embeds": cur_embeds,
                }, cur_ids))
                cur_embeds, cur_ids, cur_chars = [], [], 0
            cur_embeds.append(embed)
            cur_ids.append((aid, p_num))
            cur_chars += esize
        if cur_embeds:
            payloads.append(({
                "content": mention,
                "allowed_mentions": {"parse": ["everyone"] if mention else []},
                "embeds": cur_embeds,
            }, cur_ids))
    return payloads


def post_webhook(webhook_url: str, payload: dict) -> int:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "RadarContasSW/1.0"}
    for attempt in range(2):
        req = urllib.request.Request(webhook_url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace")
            if err.code == 429 and attempt == 0:
                try:
                    wait_s = float(json.loads(body).get("retry_after", 2.0))
                except Exception:
                    wait_s = 2.0
                time.sleep(min(wait_s + 0.5, 15.0))
                continue
            raise RuntimeError(f"Discord HTTP {err.code}: {body}") from err
    raise RuntimeError("Falha inesperada ao enviar ao Discord.")


def dispatch_pending(conn, webhook_url: str, limit: int | None = None, dry_run: bool = False) -> dict:
    fx_rates = sw_db.get_fx_rates(conn)
    floor_overrides = sw_db.get_effective_floor_overrides(conn)
    pending = sw_db.get_pending_discord_accounts(conn, limit=limit)
    payloads = build_payloads(pending, fx_rates=fx_rates, floor_overrides=floor_overrides)
    urgent_count = sum(len(ids) for p, ids in payloads if p["content"])
    silent_count = sum(len(ids) for p, ids in payloads if not p["content"])

    if dry_run or not payloads:
        return {"pending": len(pending), "batches": len(payloads), "urgent": urgent_count, "silent": silent_count, "sent": 0, "payloads": payloads}

    sent = 0
    for idx, (payload, ids) in enumerate(payloads):
        if idx > 0:
            time.sleep(1.0)
        status = post_webhook(webhook_url, payload)
        if status in (200, 204):
            sw_db.mark_discord_sent(conn, ids)
            sent += len(ids)
    return {"pending": len(pending), "batches": len(payloads), "urgent": urgent_count, "silent": silent_count, "sent": sent, "payloads": payloads}


def send_session_alert(conn, webhook_url: str, service: str, detail: str = "", cooldown_hours: int = 12) -> bool:
    """Envia aviso único (com cooldown) no Discord quando login do WhatsApp ou Facebook expirar."""
    if not webhook_url:
        return False
    meta_key = f"auth_alert_{service}"
    last_s = sw_db.get_meta(conn, meta_key)
    now_dt = datetime.now()
    if last_s:
        try:
            last_dt = datetime.strptime(last_s, "%Y-%m-%d %H:%M:%S")
            if (now_dt - last_dt) < timedelta(hours=cooldown_hours):
                return False
        except ValueError:
            pass
    if service == "wpp":
        srv_label = "WhatsApp Web"
        bat_hint = "Conectar_WhatsApp.bat"
    else:
        srv_label = "Facebook"
        bat_hint = "Conectar_Facebook.bat"
    desc = (
        f"A sessão do **{srv_label}** precisa de re-autenticação para o coletor local rodar no modo rápido.\n"
        f"• Rode **`{bat_hint}`** na pasta `Radar_Contas_SW` quando puder."
    )
    if detail:
        desc += f"\n• Detalhe técnico: `{detail}`"
    payload = {
        "content": "",
        "allowed_mentions": {"parse": []},
        "embeds": [{
            "title": f"⚠️ Sessão expirada — {srv_label}",
            "description": desc,
            "color": COLOR_LUCIFER_USD,
            "footer": {"text": f"Aviso com cooldown de {cooldown_hours}h • {now_dt.strftime('%d/%m %H:%M')}"},
        }],
    }
    status = post_webhook(webhook_url, payload)
    if status in (200, 204):
        sw_db.set_meta(conn, meta_key, now_dt.strftime("%Y-%m-%d %H:%M:%S"))
        return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Envia contas pendentes do SQLite para Webhook do Discord.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    parser.add_argument("--env", default=str(DEFAULT_ENV), help="Caminho do arquivo .env.")
    parser.add_argument("--test", action="store_true", help="Envia 1 card de teste para validar o Webhook.")
    parser.add_argument("--dry-run", action="store_true", help="Monta e imprime resumo sem enviar HTTP.")
    parser.add_argument("--limit", type=int, help="Máximo de contas pendentes para enviar.")
    parser.add_argument("--mark-all-sent", action="store_true", help="Marca todas pendentes como enviadas sem postar.")
    args = parser.parse_args()

    webhook_url = load_webhook_url(Path(args.env))
    if args.test:
        if not webhook_url:
            print(f"ERRO: DISCORD_WEBHOOK_URL vazio em '{args.env}'.", file=sys.stderr)
            sys.exit(1)
        status = post_webhook(webhook_url, {
            "content": "",
            "allowed_mentions": {"parse": []},
            "embeds": [{
                "title": "✅ Radar de Contas SW conectado!",
                "description": (
                    "Webhook configurado com sucesso.\n"
                    "• **@everyone (Modo Sniper):** só alerta quando a conta tem margem alta real (Lucro ≥ R$ 400–550 e ROI ≥ 65–75% até R$ 1.000) com link rápido do WhatsApp.\n"
                    "• Contas 1-LD, 2-LD comuns e gringas chegam silenciosamente (deixe o canal em **Apenas @menções**)."
                ),
                "color": COLOR_BARGAIN,
            }],
        })
        print(f"TEST_DISCORD_OK HTTP={status}")
        return

    conn = sw_db.get_connection(Path(args.db))
    if args.mark_all_sent:
        count = sw_db.mark_all_discord_sent(conn)
        conn.close()
        print(f"Marcadas como já enviadas: {count}")
        return

    if not args.dry_run and not webhook_url:
        conn.close()
        print(f"ERRO: DISCORD_WEBHOOK_URL vazio em '{args.env}'.", file=sys.stderr)
        sys.exit(1)

    res = dispatch_pending(conn, webhook_url, limit=args.limit, dry_run=args.dry_run)
    conn.close()
    print(f"Pendentes: {res['pending']} | Lotes: {res['batches']} | Urgentes (@everyone): {res['urgent']} | Silenciosas: {res['silent']} | Enviadas: {res['sent']}")
    if args.dry_run and res["payloads"]:
        sample = [p for p, _ in res["payloads"]]
        print(json.dumps(sample, ensure_ascii=False, indent=2)[:2500])


if __name__ == "__main__":
    main()
