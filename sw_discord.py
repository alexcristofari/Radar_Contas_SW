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
    """Modo Sniper Puro: só dispara @everyone quando vale parar tudo e comprar agora (líquido real Nubank)."""
    if sw_db.is_latam_or_foreign(row):
        return False, ""
    p_now = sw_db.to_num(row.get("preco_brl"))
    if p_now is None or p_now <= 0 or p_now > 1000:
        return False, ""
    if not g2g or g2g.get("price_suspect"):
        return False, ""

    srv_norm = sw_db.norm_server(str(row.get("servidor") or ""))
    if srv_norm == "asia":
        return False, ""
    canon_lds = sw_db._parse_canon_lds(row.get("lds_canonicos"))
    if srv_norm == "" and len(canon_lds) == 0:
        return False, ""

    # Queda de preço recente permite alertar mesmo que o post original seja > 24h
    obs_low = sw_db.strip_accents(str(row.get("obs_preco") or "")).lower()
    p_ini = sw_db.to_num(row.get("preco_inicial_brl"))
    is_recent_drop = ("baixou de" in obs_low) or (p_ini is not None and p_now < p_ini * 0.96)
    seen_dt = sw_db._parse_dt(str(row.get("ultima_vez_visto") or ""))
    seen_fresh = (seen_dt != datetime.min and ((datetime.now() - seen_dt).total_seconds() / 3600.0) <= 24.0)

    dp_raw = str(row.get("data_post") or "").strip()
    if dp_raw and not (is_recent_drop and seen_fresh):
        dp_dt = sw_db._parse_dt(dp_raw)
        if dp_dt != datetime.min:
            age_h = (datetime.now() - dp_dt).total_seconds() / 3600.0
            if age_h > 24.0:
                return False, ""

    profit_mid = g2g.get("profit_mid")
    profit_min = g2g.get("profit_min")
    roi_mid = g2g.get("roi_mid") or 0
    combo_tier = g2g.get("combo_tier")
    conf_score = int(g2g.get("confidence_score") or 0)
    conf_level = str(g2g.get("confidence_level") or "baixa")
    luci = bool(row.get("tem_lucifer"))
    qtd = sw_db.to_int(row.get("qtd_lds")) or len(canon_lds)
    qtd_tier_s = sw_db.to_int(row.get("qtd_tier_s")) or 0
    combo_v4, _ = sw_db.detect_lucifer_combo_v4(row) if luci else ("", [])

    if profit_mid is None or profit_min is None:
        return False, ""

    # Tier 1A: Combo raro God-Tier com Lúcifer (SS/S+, mesmo com poucos comps na Eldorado)
    if (
        srv_norm in ("global", "europa")
        and luci
        and (combo_v4 in ("ss", "splus") or combo_tier == "mega")
        and p_now <= 750
        and conf_score >= 60
        and profit_mid >= 500
        and profit_min >= 200
        and roi_mid >= 80
    ):
        return True, alert.get("mention") or "@everyone 👑🔥 COMBO GOD-TIER SNIPER!"

    # Tier 1B: DNA Lúcifer 4+LDs (Global <= R$600 / Europa <= R$480) — ex.: #8, #10, #12
    max_luci_brl = 600 if srv_norm == "global" else 480
    if (
        srv_norm in ("global", "europa")
        and luci
        and qtd >= 4
        and p_now <= max_luci_brl
        and conf_score >= 65
        and profit_mid >= 450
        and profit_min >= 180
        and roi_mid >= 80
    ):
        return True, alert.get("mention") or "@everyone 🎯🔥 DNA LÚCIFER 4+LD SNIPER!"

    # Demais snipers exigem ALTA CONFIANÇA + piso forte
    if conf_level != "alta":
        return False, ""

    # Tier 2: Foco 5–8+ LDs Global/EU
    if qtd >= 5 and profit_mid >= 550 and roi_mid >= 90 and profit_min >= 220:
        return True, alert.get("mention") or "@everyone 🎯🔥 SNIPER ALTA CONFIANÇA!"

    # Tier 3: 4 LDs Global/EU premium com desconto agressivo
    if qtd == 4 and p_now <= 350 and qtd_tier_s >= 1 and profit_mid >= 550 and profit_min >= 250 and roi_mid >= 140:
        return True, alert.get("mention") or "@everyone 💎🔥 4LD PREMIUM SNIPER!"

    return False, ""


def _quick_eldorado_comps_for_discord(row: dict) -> list[dict]:
    """Pré-checagem rápida ao vivo (1 query, máx 6s) antes de enviar ping @everyone no Discord."""
    try:
        import sw_market_floor
        srv_n = sw_db.norm_server(str(row.get("servidor") or ""))
        srv_q = "Europe" if srv_n == "europa" else "Global"
        qtd = sw_db.to_int(row.get("qtd_lds")) or 4
        luci = bool(row.get("tem_lucifer"))
        q = f"{qtd}LD Lucifer" if luci else f"{srv_q} {qtd}LD"
        data = sw_market_floor._eldorado_get_json({
            "gameId": 29, "category": "Account", "searchQuery": q,
            "offerSortingCriterion": "Price", "isAscending": "true",
            "pageSize": 25, "pageIndex": 1,
        })
        by_id: dict[str, dict] = {}
        sw_market_floor._consume_eldorado_results(data.get("results") or [], by_id)
        matches = [
            o for o in by_id.values()
            if sw_db.norm_server(str(o.get("servidor") or "")) == srv_n
            and "alez-store" not in str(o.get("seller") or "").lower()
            and abs((sw_db.to_int(o.get("qtd_lds")) or 0) - qtd) <= 1
            and ((("lucifer" in o["title"].lower()) or ("light demon" in o["title"].lower())) == luci)
        ]
        matches.sort(key=lambda x: float(x["price_usd"]))
        return matches[:2]
    except Exception:
        return []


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
    intl_offers: list[dict] | dict | None = None,
) -> tuple[str, int, int, str]:
    """Retorna (ping_mention, embed_color, sort_rank, tier)."""
    alert = sw_db.evaluate_alert(row, is_bargain=bool(row.get("is_bargain")))
    g2g = sw_db.estimate_resale_margin(row, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_offers)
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
    intl_offers: list[dict] | dict | None = None,
) -> tuple[dict, str, int]:
    alert = sw_db.evaluate_alert(row, is_bargain=bool(row.get("is_bargain")))
    g2g = sw_db.estimate_resale_margin(row, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_offers)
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
            f"💰 **Lucro Nubank: {'+' if pm >= 0 else ''}{_fmt_brl(pm)} ({g2g['roi_mid']}% ROI)** • Piso: {'+' if pmin >= 0 else ''}{_fmt_brl(pmin)}"
        )
        desc_lines.append(
            f"🎯 Confiança: **{str(g2g.get('confidence_level') or 'baixa').upper()} ({g2g.get('confidence_score') or 0}%)** • {g2g.get('comps_count') or 0} comps reais"
        )
    try:
        import sw_watchlist
        dna = sw_watchlist.score_account_buyer_match(row, g2g, None)
        if dna.get("score") is not None:
            desc_lines.append(f"🧬 **Match com seu DNA: {dna['score']}%** ({', '.join(dna.get('reasons') or [])})")
    except Exception:
        pass
    if is_sniper:
        live_c = _quick_eldorado_comps_for_discord(row)
        if live_c:
            c_txt = " | ".join(f"[US$ {round(c['price_usd'])} ({c['qtd_lds']}LD)]({c['url']})" for c in live_c if c.get("url"))
            if c_txt:
                desc_lines.append(f"🔎 Eldorado ao vivo agora: {c_txt}")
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
    intl_offers: list[dict] | dict | None = None,
) -> list[tuple[dict, list[tuple[int, float | None]]]]:
    decorated = []
    for row in accounts:
        embed, mention, rank = build_embed(row, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_offers)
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


def dispatch_pending(
    conn,
    webhook_url: str,
    limit: int | None = None,
    dry_run: bool = False,
    sniper_only: bool = True,
) -> dict:
    fx_rates = sw_db.get_fx_rates(conn)
    floor_overrides = sw_db.get_effective_floor_overrides(conn)
    intl_buckets = sw_db._bucket_intl_offers(sw_db.list_intl_offers_history(conn))
    pending = sw_db.get_pending_discord_accounts(conn, limit=limit)

    if sniper_only:
        sniper_rows: list[dict] = []
        skipped_ids: list[tuple[int, float | None]] = []
        for row in pending:
            alert = sw_db.evaluate_alert(row, is_bargain=bool(row.get("is_bargain")))
            g2g = sw_db.estimate_resale_margin(row, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_buckets)
            is_sniper, _ = evaluate_sniper_ping(row, g2g, alert)
            if is_sniper:
                sniper_rows.append(row)
            else:
                skipped_ids.append((int(row["id"]), sw_db.to_num(row.get("preco_brl"))))
        if not dry_run and skipped_ids:
            sw_db.mark_discord_sent(conn, skipped_ids)
        target_rows = sniper_rows
        skipped_count = len(skipped_ids)
    else:
        target_rows = pending
        skipped_count = 0

    payloads = build_payloads(target_rows, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_buckets)
    urgent_count = sum(len(ids) for p, ids in payloads if p["content"])
    silent_count = sum(len(ids) for p, ids in payloads if not p["content"])

    if dry_run or not payloads:
        return {
            "pending": len(pending),
            "batches": len(payloads),
            "urgent": urgent_count,
            "silent": silent_count,
            "skipped": skipped_count,
            "sent": 0,
            "payloads": payloads,
        }

    sent = 0
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        for idx, (payload, ids) in enumerate(payloads):
            if idx > 0:
                time.sleep(1.0)
            status = post_webhook(webhook_url, payload)
            if status in (200, 204):
                sw_db.mark_discord_sent(conn, ids)
                sent += len(ids)
        if sent > 0:
            prev_total = sw_db.to_int(sw_db.get_meta(conn, "discord_sniper_sent_total", "0")) or 0
            sw_db.set_meta(conn, "discord_last_sent_ts", now_s)
            sw_db.set_meta(conn, "discord_sniper_sent_total", str(prev_total + sent))
            sw_db.set_meta(conn, "discord_last_error", "")
    except Exception as exc:
        sw_db.set_meta(conn, "discord_last_error", f"{now_s}: {str(exc)[:180]}")
        raise
    return {
        "pending": len(pending),
        "batches": len(payloads),
        "urgent": urgent_count,
        "silent": silent_count,
        "skipped": skipped_count,
        "sent": sent,
        "payloads": payloads,
    }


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
                    "Webhook configurado em **Modo Sniper Puro**.\n"
                    "• **@everyone somente em Snipers reais:** Global/EU, ≤ R$ 1.000, post ≤ 24h e lucro líquido real no Nubank ≥ R$ 500–600 (já descontando Eldorado 10% + Skrill 5%+$1 + câmbio).\n"
                    "• Contas comuns, Ásia, anônimas e fora do padrão ficam **100% em silêncio** (não poluem o canal)."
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
