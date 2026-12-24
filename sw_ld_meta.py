"""Motor de valoração de LDs 5* (prêmio USD na Eldorado + liquidez BR + estatísticas RTA)."""

import argparse
import json
import os
import statistics
import urllib.request
from datetime import datetime
from pathlib import Path

import sw_db

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dados"
DEFAULT_DB = DATA_DIR / "sw_mercado.db"
OVERRIDE_JSON = DATA_DIR / "rta_meta_override.json"

# Baseline curada de estatísticas RTA (Guardian/Punisher) atualizável via override ou endpoint JSON público
RTA_META_BASELINE: dict[str, dict] = {
    "Lucifer": {"win_rate": 53.2, "pick_rate": 5.4, "role": "Cleave / Leo Combo"},
    "Ragdoll": {"win_rate": 54.6, "pick_rate": 11.8, "role": "Bruiser / ATB Counter"},
    "Tian Lang": {"win_rate": 53.9, "pick_rate": 9.4, "role": "Anti-ATB / Strip"},
    "Giana": {"win_rate": 52.8, "pick_rate": 10.6, "role": "Strip / Bomb CC"},
    "Lora": {"win_rate": 53.4, "pick_rate": 9.8, "role": "Speed Strip / CC"},
    "Nephthys": {"win_rate": 53.1, "pick_rate": 7.6, "role": "Speed Lead / Debuff"},
    "Maximillian": {"win_rate": 52.7, "pick_rate": 7.1, "role": "Speed Lead / Cleave"},
    "Kovarci": {"win_rate": 53.0, "pick_rate": 8.3, "role": "Turn-1 / Immunity"},
    "Julianne": {"win_rate": 53.5, "pick_rate": 8.7, "role": "Single Target DPS"},
    "Yeonhong": {"win_rate": 52.6, "pick_rate": 7.5, "role": "Turn Cycling / Healer"},
    "Veronica": {"win_rate": 51.8, "pick_rate": 6.4, "role": "Strip / Reset"},
    "Zerath": {"win_rate": 52.4, "pick_rate": 6.2, "role": "Cleave / Ignore Def"},
    "Velaska": {"win_rate": 52.9, "pick_rate": 6.8, "role": "Bruiser / Control"},
    "Giselle": {"win_rate": 52.1, "pick_rate": 5.1, "role": "Invincibility / Bruiser"},
    "Nicki": {"win_rate": 51.9, "pick_rate": 5.6, "role": "Healer / ATK Buff"},
    "Valantis": {"win_rate": 52.0, "pick_rate": 5.2, "role": "Strip / Despair CC"},
    "Dark Stark": {"win_rate": 52.3, "pick_rate": 4.9, "role": "Collab / Control"},
    "Wedjat": {"win_rate": 52.2, "pick_rate": 5.0, "role": "Speed Lead / ATB"},
    "Han": {"win_rate": 51.7, "pick_rate": 5.8, "role": "Speed Lead / Dark Snipe"},
    "Narsha": {"win_rate": 51.4, "pick_rate": 4.8, "role": "Speed Snipe / Def Break"},
    "Talisman": {"win_rate": 51.6, "pick_rate": 4.3, "role": "Cleave / AoE Reset"},
    "Asima": {"win_rate": 51.2, "pick_rate": 4.0, "role": "DoT / AoE Def Break"},
    "Zeratu": {"win_rate": 51.8, "pick_rate": 4.4, "role": "Bruiser / Strip"},
    "Kiki": {"win_rate": 51.5, "pick_rate": 4.2, "role": "Passive Debuffs"},
    "Shun": {"win_rate": 51.3, "pick_rate": 3.8, "role": "Nuker / Ignore Shield"},
    "Sylvia": {"win_rate": 50.8, "pick_rate": 2.9, "role": "Team-Up / Siege+RTA"},
    "Ongyouki": {"win_rate": 50.6, "pick_rate": 3.3, "role": "Bruiser / Passive DMG"},
    "Mi Ying": {"win_rate": 51.0, "pick_rate": 3.7, "role": "Bruiser / Def Break"},
    "N1X": {"win_rate": 51.2, "pick_rate": 3.5, "role": "Strip / Passive Lock"},
    "Gojo Dark": {"win_rate": 51.4, "pick_rate": 3.9, "role": "Control / Passive"},
    "Gojo Light": {"win_rate": 50.9, "pick_rate": 3.4, "role": "Speed / CC"},
    "Frieren Light": {"win_rate": 51.1, "pick_rate": 3.2, "role": "Collab / Control"},
    "Frieren Dark": {"win_rate": 50.5, "pick_rate": 2.7, "role": "Collab / Nuker"},
    "Seimei": {"win_rate": 51.0, "pick_rate": 3.6, "role": "Anti-Debuff / Support"},
    "Laima": {"win_rate": 50.7, "pick_rate": 3.1, "role": "Strip / Invincibility"},
    "Woonsa": {"win_rate": 50.9, "pick_rate": 3.8, "role": "Fastest Strip"},
    "Nyx": {"win_rate": 50.4, "pick_rate": 2.6, "role": "Anti-CC / Reset"},
    "Craig": {"win_rate": 50.8, "pick_rate": 2.5, "role": "Cleave Booster"},
    "Shan": {"win_rate": 50.6, "pick_rate": 2.4, "role": "ATB + Squall"},
    "Beelzebub": {"win_rate": 50.2, "pick_rate": 2.8, "role": "Self-Revive / Snipe"},
    "Oberon": {"win_rate": 50.3, "pick_rate": 2.6, "role": "Ignore Def Snipe"},
    "Trinity": {"win_rate": 50.1, "pick_rate": 2.3, "role": "33% Speed Lead"},
    "Kiara": {"win_rate": 50.5, "pick_rate": 2.7, "role": "Single Target / Silence"},
    "Herteit": {"win_rate": 50.0, "pick_rate": 2.0, "role": "Stat Steal"},
    "Eleanor": {"win_rate": 50.4, "pick_rate": 2.4, "role": "Anti-Crit / Cleanse"},
    "Akroma": {"win_rate": 49.9, "pick_rate": 2.2, "role": "Anti-CC Tank"},
    "Cadiz": {"win_rate": 49.8, "pick_rate": 1.9, "role": "PVE + Sustain"},
    "Sigrid": {"win_rate": 50.6, "pick_rate": 2.8, "role": "Anti-Buff / Speed"},
    "Light Painter": {"win_rate": 50.4, "pick_rate": 2.3, "role": "Anti-Passive / CC"},
    "Audrey": {"win_rate": 50.2, "pick_rate": 2.1, "role": "Counter / Anti-Crit"},
    "Gurkha": {"win_rate": 49.5, "pick_rate": 1.8, "role": "Provoke Lock"},
    "Isis": {"win_rate": 49.4, "pick_rate": 1.5, "role": "Oblivion AoE"},
    "Eludia": {"win_rate": 49.7, "pick_rate": 1.7, "role": "Cleave Strip"},
    "Douman": {"win_rate": 50.3, "pick_rate": 2.2, "role": "Anti-Tank Curse"},
    "Daniel": {"win_rate": 49.9, "pick_rate": 1.8, "role": "ATB Pushback DMG"},
    "Groa": {"win_rate": 50.1, "pick_rate": 1.9, "role": "Anti-Passive / CC"},
    "Destiny": {"win_rate": 50.2, "pick_rate": 2.1, "role": "Snipe"},
    "Dyeus": {"win_rate": 49.9, "pick_rate": 1.6, "role": "Bruiser"},
    "Jagger": {"win_rate": 49.3, "pick_rate": 1.4, "role": "Anti-CC Bruiser"},
    "Pater": {"win_rate": 49.6, "pick_rate": 1.6, "role": "Cleanse / Immunity"},
    "Ritsu": {"win_rate": 49.8, "pick_rate": 1.7, "role": "Shadow Lock"},
    "Celia": {"win_rate": 49.2, "pick_rate": 1.3, "role": "Fast Sleep"},
    "Geldnir": {"win_rate": 49.5, "pick_rate": 1.2, "role": "Siege / Heal Stacks"},
    "Hanwul": {"win_rate": 49.1, "pick_rate": 1.1, "role": "Cleave Ignore Passive"},
    "Nigong": {"win_rate": 48.9, "pick_rate": 1.1, "role": "Revive / Stall"},
    "Manannan": {"win_rate": 48.8, "pick_rate": 1.0, "role": "Nuker"},
    "Thebae": {"win_rate": 48.7, "pick_rate": 0.9, "role": "HP Cleave"},
    "Shazam": {"win_rate": 48.9, "pick_rate": 1.0, "role": "Siege Tank"},
    "Jessica": {"win_rate": 49.4, "pick_rate": 1.4, "role": "Anti-Debuff"},
    "Vancliffe": {"win_rate": 49.0, "pick_rate": 1.2, "role": "Debuff Extend"},
}


def load_rta_meta_stats() -> tuple[dict[str, dict], str]:
    """Carrega stats RTA (endpoint JSON público opcional ou override local + baseline curada)."""
    stats = {k: dict(v) for k, v in RTA_META_BASELINE.items()}
    fonte = "baseline_rta"

    if OVERRIDE_JSON.exists():
        try:
            raw = json.loads(OVERRIDE_JSON.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for ld, vals in raw.items():
                    if isinstance(vals, dict):
                        stats[str(ld)] = {**stats.get(str(ld), {}), **vals}
                fonte = "override_local"
        except Exception:
            pass

    rta_url = (os.environ.get("RTA_STATS_URL") or "").strip()
    if rta_url.startswith("http"):
        try:
            req = urllib.request.Request(rta_url, headers={"User-Agent": "RadarContasSW/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                ct = (resp.headers.get("Content-Type") or "").lower()
                body = resp.read().decode("utf-8", errors="ignore")
                if "json" in ct or body.lstrip().startswith(("{", "[")):
                    parsed = json.loads(body)
                    if isinstance(parsed, dict):
                        for ld, vals in parsed.items():
                            if isinstance(vals, dict):
                                stats[str(ld)] = {**stats.get(str(ld), {}), **vals}
                        fonte = "rta_api_public"
        except Exception:
            pass

    return stats, fonte


def compute_eldorado_ld_premiums(eld_offers: list[dict], tier_patterns: list[tuple]) -> dict[str, dict]:
    """Calcula preço mediano e prêmio USD por LD canônico comparando cada oferta à mediana da mesma faixa."""
    if not eld_offers:
        return {}

    buckets: dict[tuple[str, int], list[float]] = {}
    by_qtd: dict[int, list[float]] = {}
    for off in eld_offers:
        srv = str(off.get("servidor") or "Global")
        q = off.get("qtd_lds")
        p = off.get("price_usd")
        if not q or not p or float(p) <= 0:
            continue
        buckets.setdefault((srv, int(q)), []).append(float(p))
        by_qtd.setdefault(int(q), []).append(float(p))

    med_bucket = {k: statistics.median(v) for k, v in buckets.items() if len(v) >= 2}
    med_qtd = {q: statistics.median(v) for q, v in by_qtd.items() if len(v) >= 2}

    agg: dict[str, dict] = {}
    for off in eld_offers:
        title = str(off.get("title") or "")
        q = off.get("qtd_lds")
        p = off.get("price_usd")
        srv = str(off.get("servidor") or "Global")
        if not title or not q or not p:
            continue
        base_med = med_bucket.get((srv, int(q))) or med_qtd.get(int(q))
        if not base_med or base_med <= 0:
            continue
        canons = sw_db.extract_canonical_lds(title, tier_patterns)
        if not canons:
            continue
        delta = max(-300.0, min(450.0, float(p) - float(base_med)))
        for ld in set(canons):
            cur = agg.setdefault(ld, {"prices": [], "deltas": []})
            cur["prices"].append(float(p))
            cur["deltas"].append(delta)

    out: dict[str, dict] = {}
    for ld, cur in agg.items():
        out[ld] = {
            "amostras_eld": len(cur["prices"]),
            "preco_eld_med_usd": round(statistics.median(cur["prices"]), 2),
            "premio_usd": round(statistics.median(cur["deltas"]), 2),
        }
    return out


def _score_ld(
    tier_atual: str,
    rta_wr: float | None,
    rta_pr: float | None,
    premio_usd: float | None,
    amostras_eld: int,
    taxa_giro_pct: float,
    vendidos_30d: int,
) -> float:
    tier_base = {"SSS": 48.0, "SS": 42.0, "S+": 36.0, "S": 28.0, "A": 18.0, "B": 10.0, "C": 4.0}.get(tier_atual.upper(), 10.0)

    rta_pts = 12.0
    if rta_wr is not None:
        rta_pts = max(0.0, min(22.0, 11.0 + (float(rta_wr) - 50.0) * 3.0))
    if rta_pr is not None:
        rta_pts += max(0.0, min(12.0, float(rta_pr) * 1.15))

    usd_pts = 8.0
    if premio_usd is not None and amostras_eld > 0:
        conf = min(1.0, amostras_eld / 4.0)
        raw_usd = 10.0 + (float(premio_usd) / 18.0)
        usd_pts = 8.0 * (1.0 - conf) + max(0.0, min(22.0, raw_usd)) * conf

    br_pts = min(16.0, (float(taxa_giro_pct) / 100.0) * 10.0 + min(6.0, float(vendidos_30d) * 1.5))

    total = tier_base + rta_pts + usd_pts + br_pts
    return round(max(5.0, min(99.9, total)), 1)


def _classify_trend(
    valor_score: float,
    tier_atual: str,
    premio_usd: float | None,
    rta_wr: float | None,
    rta_pr: float | None,
    taxa_giro_pct: float,
    preco_br_p50: float | None,
    ativos_agora: int,
) -> str:
    if (
        (premio_usd is not None and premio_usd >= 35.0 and (taxa_giro_pct >= 35.0 or preco_br_p50 is not None))
        or (tier_atual in ("SSS", "SS", "S+", "S") and ativos_agora > 0 and premio_usd is not None and premio_usd >= 20.0)
    ):
        return "💎 Arbitragem BR"
    if valor_score >= 70.0 or (rta_wr is not None and rta_wr >= 51.5 and (rta_pr or 0) >= 3.0):
        return "🔥 Em alta"
    if valor_score <= 35.0 and ((rta_wr is not None and rta_wr < 49.0) or (premio_usd is not None and premio_usd < -20.0)):
        return "❄️ Frio"
    return "⚖️ Estável"


def _suggest_tier(
    ld: str,
    tier_atual: str,
    valor_score: float,
    amostras_eld: int,
    rta_pr: float | None,
) -> str:
    if ld == "Lucifer" or tier_atual.upper() in ("SSS", "SS", "S+"):
        return ""
    t = tier_atual.upper()
    pr = float(rta_pr or 0.0)
    if t == "A" and valor_score >= 82.0 and (amostras_eld >= 3 or pr >= 4.5):
        return "S"
    if t == "B" and valor_score >= 68.0 and (amostras_eld >= 2 or pr >= 2.5):
        return "A"
    if t == "C" and valor_score >= 55.0:
        return "B"
    # Queridinhos da comunidade nunca sofrem downgrade automatico abaixo de S
    if ld in sw_db.FAN_FAVORITE_LDS and t in ("SSS", "SS", "S+", "S"):
        return ""
    if t == "S" and valor_score <= 42.0 and amostras_eld >= 5:
        return "A"
    if t == "A" and valor_score <= 35.0 and amostras_eld >= 4:
        return "B"
    return ""


def compute_and_save_ld_meta(conn, eld_offers: list[dict] | None = None) -> dict:
    """Cruza prêmio Eldorado + liquidez BR + stats RTA e grava ranking em ld_market_value."""
    tier_map, patterns = sw_db.load_tier_dictionary(conn)
    br_liq = sw_db.compute_br_ld_liquidity(conn, days=30)
    eld_prems = compute_eldorado_ld_premiums(eld_offers or [], patterns)
    rta_stats, rta_fonte = load_rta_meta_stats()

    all_lds = sorted(set(tier_map) | set(br_liq) | set(eld_prems) | set(rta_stats))
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    rows: list[dict] = []
    suggestions = 0
    for ld in all_lds:
        t_atual = tier_map.get(ld, "B")
        eld = eld_prems.get(ld, {})
        br = br_liq.get(ld, {})
        rta = rta_stats.get(ld, {})

        amostras_eld = int(eld.get("amostras_eld") or 0)
        p_eld_med = eld.get("preco_eld_med_usd")
        premio_usd = eld.get("premio_usd")
        rta_wr = sw_db.to_num(rta.get("win_rate"))
        rta_pr = sw_db.to_num(rta.get("pick_rate"))
        rta_role = str(rta.get("role") or "")
        vendidos_30d = int(br.get("vendidos_30d") or 0)
        ativos_agora = int(br.get("ativos_agora") or 0)
        taxa_giro_pct = float(br.get("taxa_giro_pct") or 0.0)
        preco_br_p50 = br.get("preco_br_p50")

        score = _score_ld(t_atual, rta_wr, rta_pr, premio_usd, amostras_eld, taxa_giro_pct, vendidos_30d)
        tendencia = _classify_trend(
            score, t_atual, premio_usd, rta_wr, rta_pr, taxa_giro_pct, preco_br_p50, ativos_agora
        )
        sugerido = _suggest_tier(ld, t_atual, score, amostras_eld, rta_pr)
        if sugerido:
            suggestions += 1

        rows.append({
            "ld_canonico": ld,
            "tier_atual": t_atual,
            "amostras_eld": amostras_eld,
            "preco_eld_med_usd": p_eld_med,
            "premio_usd": premio_usd,
            "rta_win_rate": rta_wr,
            "rta_pick_rate": rta_pr,
            "rta_role": rta_role,
            "rta_fonte": rta_fonte if rta else "tier_list",
            "vendidos_30d": vendidos_30d,
            "ativos_agora": ativos_agora,
            "taxa_giro_pct": taxa_giro_pct,
            "preco_br_p50": preco_br_p50,
            "valor_score": score,
            "tendencia": tendencia,
            "tier_sugerido": sugerido,
            "atualizado_em": now_s,
        })

    saved = sw_db.upsert_ld_market_values(conn, rows)
    sw_db.set_meta(conn, "ld_meta_last_run", now_s)
    return {"ok": True, "saved": saved, "suggestions": suggestions, "rta_source": rta_fonte, "updated_at": now_s}


def main() -> None:
    parser = argparse.ArgumentParser(description="Calcula ranking LD5 Meta RTA + liquidez BR + prêmio USD.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    args = parser.parse_args()
    conn = sw_db.get_connection(Path(args.db))
    try:
        res = compute_and_save_ld_meta(conn)
        print("LD_META_OK", json.dumps(res, ensure_ascii=False))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
