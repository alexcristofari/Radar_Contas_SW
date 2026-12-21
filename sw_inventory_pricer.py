"""Precificador real exclusivo das contas em Meu Estoque (Eldorado ao vivo + LDs + estágio)."""

import argparse
import json
import re
import statistics
import time
from datetime import datetime
from pathlib import Path

import sw_db
import sw_html
import sw_market_floor

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_HTML = BASE_DIR / "radar_sw.html"

PA_PREMIUM_FACTOR = 1.09
ELDORADO_NET_FACTOR = round((1.0 - sw_db.PLATFORM_FEES["Eldorado"] / 100.0) * sw_db.WITHDRAW_SPREAD_FACTOR, 4)  # legado
SKRILL_TO_NUBANK_FACTOR = 0.91  # legado


def _round_9(val: float, minimum: int = 29) -> int:
    """Arredonda preço USD para terminar em 9 (padrão Eldorado/PA: 129, 249, 399)."""
    v = max(float(minimum), float(val))
    ten_floor = int(v // 10) * 10 + 9
    candidates = [c for c in (ten_floor - 10, ten_floor, ten_floor + 10) if c >= minimum]
    return int(min(candidates, key=lambda c: abs(c - v)))


def _extract_item_profile(item: dict, patterns: list[tuple]) -> dict:
    lds_txt = str(item.get("lds_texto") or "").strip()
    notas = str(item.get("notas") or "").strip()
    titulo = str(item.get("titulo") or "").strip()
    full = f"{lds_txt} {titulo} {notas}".strip()
    low = sw_db.strip_accents(full).lower()

    canons = sw_db.extract_canonical_lds(full, patterns)
    has_luci = bool(item.get("tem_lucifer")) or ("Lucifer" in canons) or bool(re.search(r"\bluci(?:fer)?\b", low))
    if has_luci and "Lucifer" not in canons:
        canons = ["Lucifer", *canons]

    qtd = sw_db.to_int(item.get("qtd_lds")) or max(2, len(canons))
    srv = str(item.get("servidor") or "Global")
    srv_norm = sw_db.norm_server(srv) or "global"

    swift_max = None
    m_sw = re.findall(r"(?:swift|swft)\s*\+?\s*(\d{3})", low)
    if m_sw:
        swift_max = max(int(x) for x in m_sw)

    estagio = "Mid"
    if re.search(r"\b(?:end\s*game|endgame|late\s*game|lategame|g[123]|p[123]|c[23]|rta\s*ready|50\+?\s*mobs)\b", low) or (swift_max and swift_max >= 220):
        estagio = "Endgame"
    elif re.search(r"\b(?:starter|reroll|early)\b", low):
        estagio = "Starter"

    return {
        "qtd_lds": qtd,
        "servidor": srv,
        "srv_norm": srv_norm,
        "canons": canons,
        "canons_set": set(canons),
        "has_luci": has_luci,
        "swift_max": swift_max,
        "estagio": estagio,
        "pvp_extras": notas,
    }


def _is_own_listing(comp: dict, item: dict, item_canons: set[str], comp_canons: set[str]) -> bool:
    """Evita comparar a conta contra o próprio anúncio publicado pelo usuário na Eldorado."""
    comp_p = float(comp.get("price_usd") or 0)
    listed_eld = sw_db.to_num(item.get("preco_eldorado_usd"))
    listed_pa = sw_db.to_num(item.get("preco_pa_usd"))
    overlap = len(item_canons & comp_canons)
    for lp in (listed_eld, listed_pa):
        if lp and lp > 0 and abs(comp_p - float(lp)) <= 3.0 and (overlap >= min(2, max(1, len(item_canons))) or comp.get("qtd_lds") == item.get("qtd_lds")):
            if overlap >= 2 or (len(item_canons) <= 2 and overlap >= 1):
                return True
    if overlap >= 4 and abs(comp_p - float(listed_eld or listed_pa or -999)) <= 15.0:
        return True
    return False


def _build_queries_for_item(prof: dict) -> list[str]:
    qtd = prof["qtd_lds"]
    has_luci = prof["has_luci"]
    canons = prof["canons"]
    queries: list[str] = []

    if has_luci:
        queries.append(f"Lucifer {qtd}LD" if qtd >= 3 else "Lucifer")
        queries.append("Lucifer")
        if "Nephthys" in prof["canons_set"]:
            queries.append("Dark Desert Queen, lucifer")
        partners = [c for c in canons if c != "Lucifer" and c in ("Nephthys", "Nicki", "Veronica", "Wedjat", "Ragdoll", "Tian Lang", "Maximillian")]
        if partners:
            queries.append(f"Lucifer {partners[0]}")
    else:
        queries.append(f"{qtd}LD")
        queries.append(f"{qtd} LD")
        for key_ld in ("Maximillian", "Tian Lang", "Kovarci", "Ragdoll", "Giana", "Lora", "Nephthys"):
            if key_ld in prof["canons_set"]:
                queries.append(f"{key_ld.replace('Maximillian', 'Maximilian')} {qtd}LD")
                queries.append(key_ld.replace("Maximillian", "Maximilian"))
                break
    return list(dict.fromkeys(queries))[:4]


def _fetch_eldorado_query_cached(query: str, cache: dict[str, list[dict]], delay_s: float = 0.15) -> list[dict]:
    if query in cache:
        return cache[query]
    offers: list[dict] = []
    try:
        data = sw_market_floor._eldorado_get_json({
            "gameId": 29,
            "category": "Account",
            "searchQuery": query,
            "offerSortingCriterion": "Price",
            "isAscending": "true",
            "pageSize": 50,
            "pageIndex": 1,
        })
        for it in data.get("results") or []:
            off = it.get("offer") or {}
            oid = str(off.get("id") or "")
            p = (off.get("pricePerUnitInUSD") or {}).get("amount")
            title = off.get("offerTitle") or ""
            envs = off.get("tradeEnvironmentValues") or []
            user_info = it.get("user") or {}
            if not p or sw_market_floor.BAIT_RE.search(title) or sw_market_floor._is_fusion_spam(title):
                continue
            p_f = float(p)
            qtd = sw_market_floor.extract_qtd_lds_intl(title)
            if qtd is None:
                if re.search(r"\b1\s*ld|\bsolo\b", title, re.I) and re.search(r"\bluci(?:fer)?\b|light\s*demon", title, re.I):
                    qtd = 1
                elif re.search(r"\bluci(?:fer)?\b|light\s*demon", title, re.I) and re.search(r"nephth?ys|dark\s*desert\s*queen", title, re.I):
                    qtd = 2
                else:
                    continue
            # Para Lucifer 2LD+ ou starter 1LD permite mínimo US$ 25; para contas comuns usa MIN_VALID_USD
            is_luci_t = bool(re.search(r"\bluci(?:fer)?\b|light\s*demon", title, re.I))
            min_p = 25.0 if is_luci_t else sw_market_floor.MIN_VALID_USD.get(qtd, 270.0 if qtd >= 10 else 25.0)
            if p_f < min_p:
                continue
            srv = sw_market_floor._extract_server(title, envs)
            offers.append({
                "offer_id": oid,
                "plataforma": "Eldorado",
                "servidor": srv,
                "qtd_lds": qtd,
                "price_usd": round(p_f, 2),
                "title": " ".join(title.split())[:160],
                "url": sw_market_floor.ELDORADO_OFFER_URL.format(offer_id=oid) if oid else "",
                "seller": str(user_info.get("username") or "")[:60],
            })
    except Exception:
        pass
    cache[query] = offers
    if delay_s > 0:
        time.sleep(delay_s)
    return offers


def price_inventory_item(
    conn,
    item: dict,
    fx_rates: dict[str, float] | None = None,
    floor_overrides: dict[int, tuple[int, int]] | None = None,
    eld_pool: list[dict] | None = None,
    query_cache: dict[str, list[dict]] | None = None,
    tier_patterns: list[tuple] | None = None,
    fetch_live: bool = True,
) -> dict:
    """Calcula previsão real de preço (Giro Rápido / Justo / Teto) para 1 conta do Meu Estoque."""
    rates = fx_rates or sw_db.get_fx_rates(conn)
    usd_brl = float(rates.get("USD", sw_db.USD_TO_BRL))
    if floor_overrides is None:
        floor_overrides = sw_db.get_effective_floor_overrides(conn)
    if tier_patterns is None:
        _, tier_patterns = sw_db.load_tier_dictionary(conn)
    cache = query_cache if query_cache is not None else {}

    prof = _extract_item_profile(item, tier_patterns)
    qtd = prof["qtd_lds"]
    srv_norm = prof["srv_norm"]
    item_canons = prof["canons_set"]
    has_luci = prof["has_luci"]

    # Baseline calibrada com o novo piso de Lúcifer + estágio + Swift + Tier S
    _, canon_patterns = (None, tier_patterns)
    tier_map, _ = sw_db.load_tier_dictionary(conn)
    qtd_tier_s = sum(1 for c in prof["canons"] if tier_map.get(c) in ("S", "S+"))
    synth_row = {
        "qtd_lds": qtd,
        "servidor": prof["servidor"],
        "tem_lucifer": 1 if has_luci else 0,
        "qtd_tier_s": qtd_tier_s,
        "lds_texto": item.get("lds_texto") or item.get("titulo") or "",
        "lds_canonicos": json.dumps(prof["canons"]),
        "pvp_extras": prof["pvp_extras"],
        "swift_max": prof["swift_max"],
        "estagio": prof["estagio"],
        "preco_brl": None,
    }
    base_res = sw_db.estimate_resale_margin(synth_row, fx_rates=rates, floor_overrides=floor_overrides) or {
        "floor_usd": 120,
        "realistic_usd": 180,
        "ceil_usd": 250,
    }

    # Agrega candidatos da piscina + buscas ao vivo Eldorado
    by_id: dict[str, dict] = {}
    for idx, off in enumerate(eld_pool or []):
        oid = str(off.get("offer_id") or off.get("url") or f"pool_{idx}")
        by_id.setdefault(oid, off)

    if fetch_live:
        for q_str in _build_queries_for_item(prof):
            for idx, off in enumerate(_fetch_eldorado_query_cached(q_str, cache)):
                oid = str(off.get("offer_id") or off.get("url") or f"{q_str}_{idx}")
                by_id.setdefault(oid, off)

    # Pontua similaridade de cada concorrente válido (excluindo auto-anúncio)
    scored: list[tuple[float, float, dict, str]] = []
    for off in by_id.values():
        off_q = sw_db.to_int(off.get("qtd_lds"))
        if off_q is None:
            continue
        off_title = str(off.get("title") or "")
        off_canons = set(sw_db.extract_canonical_lds(off_title, tier_patterns))
        off_luci = ("Lucifer" in off_canons) or bool(re.search(r"\bluci(?:fer)?\b|light\s*demon", off_title, re.I))
        if _is_own_listing(off, item, item_canons, off_canons):
            continue

        off_srv = sw_db.norm_server(str(off.get("servidor") or ""))
        if off_srv != srv_norm:
            continue
        if abs(off_q - qtd) > 1:
            continue
        if has_luci != off_luci and qtd <= 5:
            continue

        sim = 0.0
        tags = []
        if off_q == qtd:
            sim += 50.0
            tags.append(f"{off_q}LD")
        else:
            sim += 20.0
            tags.append(f"{off_q}LD (~)")

        if has_luci and off_luci:
            sim += 35.0
            tags.append("Lucifer")

        overlap = sorted((item_canons & off_canons) - {"Lucifer"})
        if overlap:
            sim += 28.0 * len(overlap)
            tags.append("+".join(overlap[:2]))

        # Bônus de estágio parecido
        t_low = off_title.lower()
        if prof["estagio"] == "Endgame" and re.search(r"\b(?:end\s*game|endgame|late\s*game|g[123]|p[123]|rta|22\d)\b", t_low):
            sim += 12.0
            tags.append("Late/RTA")
        elif prof["estagio"] == "Starter" and "starter" in t_low:
            sim += 10.0

        # Ajusta preço se qtd diferir em +-1 LD
        adj_price = float(off["price_usd"]) * ((qtd / off_q) ** 0.85 if off_q != qtd else 1.0)
        # Contas com Tier S / Combo God-Tier não devem ser distorcidas por starters genéricos muito abaixo do piso
        min_comp_sanity = float(base_res["floor_usd"]) * (0.65 if (qtd_tier_s >= 1 or has_luci) else 0.50)
        if adj_price < min_comp_sanity and not overlap:
            continue
        if adj_price > float(base_res["ceil_usd"]) * 3.5:
            continue
        scored.append((sim, round(adj_price, 2), off, " • ".join(tags)))

    scored.sort(key=lambda x: (-x[0], x[1]))
    # Quando houver concorrentes com mesmo LD / combo (alta similaridade), prioriza essa camada em vez de diluir com genéricas
    if scored:
        max_sim = scored[0][0]
        high_sim = [x for x in scored if x[0] >= max_sim - 20.0]
        top_scored = high_sim[:12] if len(high_sim) >= 2 else scored[:10]
    else:
        top_scored = []
    comp_prices = sorted(x[1] for x in top_scored)

    # Fallback para incluir também contas ±1 mesmo sem Lúcifer caso não haja comps suficientes
    used_fallback = False
    if len(comp_prices) >= 2:
        c_p10 = sw_market_floor._percentile(comp_prices, 0.15)
        c_p25 = sw_market_floor._percentile(comp_prices, 0.25)
        c_p50 = statistics.median(comp_prices)
        c_p75 = sw_market_floor._percentile(comp_prices, 0.75)

        w_comp = 0.72 if len(comp_prices) >= 4 else 0.55
        w_base = 1.0 - w_comp

        raw_fast = w_comp * (c_p25 * 0.94 if len(comp_prices) >= 4 else c_p10 * 0.95) + w_base * float(base_res["floor_usd"])
        raw_fair = w_comp * c_p50 + w_base * float(base_res["realistic_usd"])
        raw_ceil = w_comp * c_p75 + w_base * float(base_res["ceil_usd"])
        # Se a conta for Endgame / Swift 225+ e a amostra não filtrar só endgame, pequeno ajuste +8%
        if prof["estagio"] == "Endgame" and prof["swift_max"] and prof["swift_max"] >= 220:
            raw_fair *= 1.08
            raw_ceil *= 1.10
    else:
        used_fallback = True
        raw_fast = float(base_res["floor_usd"]) * 0.95
        raw_fair = float(base_res["realistic_usd"])
        raw_ceil = float(base_res["ceil_usd"])

    fast_eld = _round_9(raw_fast, minimum=49 if has_luci else 29)
    fair_eld = max(fast_eld + 20, _round_9(raw_fair, minimum=fast_eld + 20))
    ceil_eld = max(fair_eld + 30, _round_9(raw_ceil, minimum=fair_eld + 30))

    fast_pa = _round_9(fast_eld * PA_PREMIUM_FACTOR, minimum=fast_eld + 10)
    fair_pa = _round_9(fair_eld * PA_PREMIUM_FACTOR, minimum=fair_eld + 10)
    ceil_pa = _round_9(ceil_eld * PA_PREMIUM_FACTOR, minimum=ceil_eld + 10)

    custo_total = float(item.get("custo_total_brl") or (float(item.get("custo_compra_brl") or 0) + float(item.get("custo_mid_brl") or 0)))
    fast_net_brl = sw_db.calc_real_net_brl(fast_eld, usd_brl, fee_pct=sw_db.PLATFORM_FEES["Eldorado"])
    fair_net_brl = sw_db.calc_real_net_brl(fair_eld, usd_brl, fee_pct=sw_db.PLATFORM_FEES["Eldorado"])
    fast_profit_brl = round(fast_net_brl - custo_total)
    fair_profit_brl = round(fair_net_brl - custo_total)
    post_skrill_fair_brl = fair_profit_brl

    listed_eld = sw_db.to_num(item.get("preco_eldorado_usd"))
    listed_pa = sw_db.to_num(item.get("preco_pa_usd"))
    diff_pct = None
    if listed_eld and listed_eld > 0:
        diff_pct = round(((float(listed_eld) - fair_eld) / fair_eld) * 100.0, 1)
    elif listed_pa and listed_pa > 0:
        diff_pct = round(((float(listed_pa) - fair_pa) / fair_pa) * 100.0, 1)

    if diff_pct is None:
        diag = f"Sem preço listado — sugerido US$ {fair_eld}"
    elif diff_pct >= 15.0:
        diag = f"Acima do mercado (+{diff_pct:.0f}%) — pode estar travando a venda"
    elif diff_pct >= 6.0:
        diag = f"Pouco acima (+{diff_pct:.0f}%) — baixar p/ US$ {fair_eld} acelera"
    elif diff_pct >= -8.0:
        diag = f"No preço real ({diff_pct:+.0f}% vs mercado)"
    else:
        diag = f"Abaixo do mercado ({diff_pct:.0f}%) — margem para pedir US$ {fair_eld}"

    comps = [
        {
            "price_usd": off["price_usd"],
            "title": off["title"][:110],
            "url": off["url"],
            "match_tag": mtag,
        }
        for _, _, off, mtag in top_scored[:4]
    ]

    note_src = f"{len(comp_prices)} comp(s) reais na Eldorado" if not used_fallback else "Modelo calibrado Eldorado + Tier"
    eval_data = {
        "inventory_id": int(item["id"]),
        "fast_eld_usd": fast_eld,
        "fair_eld_usd": fair_eld,
        "ceil_eld_usd": ceil_eld,
        "fast_pa_usd": fast_pa,
        "fair_pa_usd": fair_pa,
        "ceil_pa_usd": ceil_pa,
        "fast_profit_brl": fast_profit_brl,
        "fair_profit_brl": fair_profit_brl,
        "post_skrill_fair_brl": post_skrill_fair_brl,
        "diagnostico": diag,
        "diff_pct": diff_pct,
        "comps_count": len(comp_prices),
        "comps": comps,
        "notas_calculo": f"{prof['estagio']} • {note_src}",
        "atualizado_em": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return sw_db.upsert_inventory_eval(conn, eval_data)


def price_all_active_inventory(
    conn,
    eld_pool: list[dict] | None = None,
    fetch_live: bool = True,
) -> dict:
    """Avalia todas as contas ativas ('estoque') em meu_estoque e grava em inventory_price_eval."""
    fx_rates = sw_db.get_fx_rates(conn)
    floor_overrides = sw_db.get_effective_floor_overrides(conn)
    _, tier_patterns = sw_db.load_tier_dictionary(conn)
    items = [it for it in sw_db.list_inventory(conn, fx_rates=fx_rates) if it.get("status") == "estoque"]

    query_cache: dict[str, list[dict]] = {}
    results: dict[str, dict] = {}
    for it in items:
        saved = price_inventory_item(
            conn,
            it,
            fx_rates=fx_rates,
            floor_overrides=floor_overrides,
            eld_pool=eld_pool,
            query_cache=query_cache,
            tier_patterns=tier_patterns,
            fetch_live=fetch_live,
        )
        results[str(it["id"])] = saved
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Precificador real das contas ativas do Meu Estoque.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    parser.add_argument("--no-live", action="store_true", help="Não consultar API da Eldorado (apenas baseline).")
    parser.add_argument("--no-html", action="store_true", help="Não reexportar radar_sw.html.")
    args = parser.parse_args()

    conn = sw_db.get_connection(Path(args.db))
    try:
        res = price_all_active_inventory(conn, fetch_live=not args.no_live)
        if not args.no_html:
            sw_html.export_html(conn, DEFAULT_HTML)
        print("INVENTORY_PRICER_OK", json.dumps({"count": len(res), "ids": list(res.keys())}, ensure_ascii=False))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
