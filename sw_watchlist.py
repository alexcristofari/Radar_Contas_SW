"""Watchlist ('Em Análise'), Perfil do Comprador (DNA real), Varredura Profunda Eldorado, Canela & Anti-Canibalização."""

import json
import re
import sqlite3
import statistics
from datetime import datetime
from typing import Any

import sw_db
import sw_market_floor

_RANK_VAL = {
    "G3": 6, "G2": 5, "G1": 4,
    "P3": 3, "P2": 2, "P1": 1,
    "C3": 0, "C2": -1, "C1": -2,
}

_ARENA_RE = re.compile(r"\barena[^\n]{0,14}?\b([JjPpGgCc])\s*([123])\b", re.I)
_RTA_RE = re.compile(r"\b(?:rta|world\s*arena)[^\n]{0,14}?\b([JjPpGgCc])\s*([123])\b", re.I)
_SIEGE_RE = re.compile(r"\b(?:siege|gvg|wgb)[^\n]{0,14}?\b([JjPpGgCc])\s*([123])\b", re.I)
_SLASH_RANK_RE = re.compile(r"\b([PpGgCc][123])\s*/\s*([PpGgCc][123])\b")
_VIO_RE = re.compile(r"\bvio(?:lent)?(?:\s*\+?\s*will)?[^\n]{0,14}?\+?(\d{3})\b", re.I)
_DESP_RE = re.compile(r"\bdesp(?:air)?(?:\s*\+?\s*will)?[^\n]{0,14}?\+?(\d{3})\b", re.I)
_DEVIL_RE = re.compile(r"(\d{1,3})\s*\+?\s*devil(?:mon)?s?\b|\bdevil(?:mon)?s?[^\n]{0,10}?(\d{1,3})\b", re.I)
_XTAL_K_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*k\s*(?:crista(?:is|l)|crystals?|xtals?)\b", re.I)
_XTAL_NUM_RE = re.compile(r"(\d{1,3}(?:[.,]\d{3})|\d{4,6})\s*(?:crista(?:is|l)|crystals?|xtals?)\b", re.I)
_PRICE_BRL_RE = re.compile(
    r"(?:valor|pre[çc]o|r\$)[^\d\n]{0,8}(\d{1,3}(?:\.\d{3})+|\d{2,5})(?:,\d{1,2})?\b|"
    r"\b(\d{2,5})(?:,\d{1,2})?\s*(?:reais|\+\s*mid|mid\s+incluso)\b",
    re.I,
)
_QTD_LD_RE = re.compile(r"\b(\d{1,2})\s*(?:x\s*)?(?:l&?n?d|ld\s*nat\s*5|nat\s*5\s*ld)s?\b", re.I)


def _norm_rank_token(letter: str, num: str) -> str:
    ltr = (letter or "").upper()
    if ltr == "J":  # PT-BR "J1/J2/J3" (Justiceiro) == "P1/P2/P3" (Punisher)
        ltr = "P"
    return f"{ltr}{num}"


def _norm_rank_str(val: str) -> str:
    s = str(val or "").strip().upper()
    m = re.fullmatch(r"([JPGC])\s*([123])", s)
    if not m:
        return s[:8]
    return _norm_rank_token(m.group(1), m.group(2))


def extract_ranks_and_extras(text: str) -> dict[str, Any]:
    """Extrai ranks (normalizando J->P), runas Swift/Vio/Despair, Leo, Devilmons e Cristais."""
    raw = str(text or "")
    low = sw_db.strip_accents(raw).lower()

    rank_arena = ""
    rank_rta = ""
    rank_siege = ""
    m_a = _ARENA_RE.search(raw)
    if m_a:
        rank_arena = _norm_rank_token(m_a.group(1), m_a.group(2))
    m_r = _RTA_RE.search(raw)
    if m_r:
        rank_rta = _norm_rank_token(m_r.group(1), m_r.group(2))
    m_s = _SIEGE_RE.search(raw)
    if m_s:
        rank_siege = _norm_rank_token(m_s.group(1), m_s.group(2))
    if not rank_arena and not rank_rta:
        m_sl = _SLASH_RANK_RE.search(raw)
        if m_sl:
            rank_arena = m_sl.group(1).upper()
            rank_rta = m_sl.group(2).upper()

    sw_raw = sw_db.extract_swift_from_text(raw)
    vio_hits = [int(x) for x in _VIO_RE.findall(raw) if 140 <= int(x) <= 230]
    desp_hits = [int(x) for x in _DESP_RE.findall(raw) if 140 <= int(x) <= 230]
    vio_max = max(vio_hits) if vio_hits else None
    desp_max = max(desp_hits) if desp_hits else None

    devilmons = None
    for g1, g2 in _DEVIL_RE.findall(low):
        v = int(g1 or g2)
        if 1 <= v <= 999:
            devilmons = max(devilmons or 0, v)

    cristais = None
    mk = _XTAL_K_RE.search(low)
    if mk:
        try:
            cristais = int(round(float(mk.group(1).replace(",", ".")) * 1000))
        except Exception:
            pass
    if cristais is None:
        mn = _XTAL_NUM_RE.search(low)
        if mn:
            digits = re.sub(r"[^\d]", "", mn.group(1))
            if digits.isdigit():
                val = int(digits)
                if 500 <= val <= 500000:
                    cristais = val

    tem_leo = 1 if re.search(r"\bleo\b", low) else 0
    return {
        "rank_arena": rank_arena,
        "rank_rta": rank_rta,
        "rank_siege": rank_siege,
        "swift_max": sw_raw,
        "vio_max": vio_max,
        "despair_max": desp_max,
        "tem_leo": tem_leo,
        "devilmons": devilmons,
        "cristais": cristais,
    }


def _category_for_account(qtd_lds: int | None, tem_lucifer: bool) -> str:
    q = int(qtd_lds or 0)
    if tem_lucifer:
        if q >= 5:
            return "Lúcifer 5+LD"
        if q >= 3:
            return "Lúcifer 3–4LD"
        return "Lúcifer 2LD"
    if q >= 6:
        return "6–8LD sem Lúcifer"
    if q == 5:
        return "5LD sem Lúcifer"
    return "3–4LD sem Lúcifer"


def compute_buyer_profile(conn: sqlite3.Connection) -> dict[str, Any]:
    """Calcula DNA real do comprador usando SOMENTE o Meu Estoque atual (compras + vendas)."""
    rows = conn.execute("SELECT * FROM meu_estoque ORDER BY id ASC").fetchall()
    items = [dict(r) for r in rows]
    total = len(items)
    active = [x for x in items if (x.get("status") or "estoque") == "estoque"]
    sold = [x for x in items if x.get("status") == "vendida"]

    global_n = sum(1 for x in items if sw_db.norm_server(x.get("servidor") or "") == "global")
    europa_n = sum(1 for x in items if sw_db.norm_server(x.get("servidor") or "") == "europa")
    luci_n = sum(1 for x in items if x.get("tem_lucifer"))
    costs = sorted(
        float(x.get("custo_compra_brl") or 0) + float(x.get("custo_mid_brl") or 0)
        for x in items
        if (float(x.get("custo_compra_brl") or 0) + float(x.get("custo_mid_brl") or 0)) > 0
    )

    sold_profits: list[float] = []
    sold_rois: list[float] = []
    sold_days: list[float] = []
    cat_stats: dict[str, dict[str, Any]] = {}

    for x in items:
        cat = _category_for_account(sw_db.to_int(x.get("qtd_lds")), bool(x.get("tem_lucifer")))
        cs = cat_stats.setdefault(cat, {
            "categoria": cat,
            "bought_n": 0,
            "sold_n": 0,
            "active_n": 0,
            "profits": [],
            "days": [],
            "active_prices_usd": [],
            "active_ids": [],
        })
        cs["bought_n"] += 1
        cost_t = float(x.get("custo_compra_brl") or 0) + float(x.get("custo_mid_brl") or 0)
        if x.get("status") == "vendida":
            cs["sold_n"] += 1
            liq = sw_db.to_num(x.get("liquido_brl"))
            if liq is not None and cost_t > 0:
                prof = float(liq) - cost_t
                sold_profits.append(prof)
                sold_rois.append((prof / cost_t) * 100.0)
                cs["profits"].append(prof)
            d_comp = sw_db._parse_dt(x.get("data_compra") or "")
            d_vend = sw_db._parse_dt(x.get("data_venda") or "")
            if d_comp != datetime.min and d_vend != datetime.min:
                days = max(1.0, float((d_vend - d_comp).days))
                sold_days.append(days)
                cs["days"].append(days)
        else:
            cs["active_n"] += 1
            cs["active_ids"].append(int(x["id"]))
            p_eld = sw_db.to_num(x.get("preco_eldorado_usd") or x.get("preco_pa_usd") or x.get("preco_g2g_usd"))
            if p_eld:
                cs["active_prices_usd"].append(round(float(p_eld)))

    profit_per_day_by_cat: list[dict[str, Any]] = []
    for cs in cat_stats.values():
        avg_prof = round(sum(cs["profits"]) / len(cs["profits"])) if cs["profits"] else None
        avg_days = round(sum(cs["days"]) / len(cs["days"]), 1) if cs["days"] else None
        ppd = round(avg_prof / max(1.0, avg_days)) if (avg_prof is not None and avg_days is not None) else None
        profit_per_day_by_cat.append({
            "categoria": cs["categoria"],
            "bought_n": cs["bought_n"],
            "sold_n": cs["sold_n"],
            "active_n": cs["active_n"],
            "avg_profit_brl": avg_prof,
            "avg_days": avg_days,
            "profit_per_day_brl": ppd,
            "active_ids": cs["active_ids"],
            "active_prices_usd": cs["active_prices_usd"],
        })
    profit_per_day_by_cat.sort(
        key=lambda c: (c["profit_per_day_brl"] is not None, c["profit_per_day_brl"] or 0, c["bought_n"]),
        reverse=True,
    )

    active_clusters: dict[str, dict[str, Any]] = {}
    for x in active:
        srv_n = sw_db.norm_server(x.get("servidor") or "") or "global"
        cat = _category_for_account(sw_db.to_int(x.get("qtd_lds")), bool(x.get("tem_lucifer")))
        key = f"{srv_n}|{cat}"
        cl = active_clusters.setdefault(key, {
            "servidor": "Global" if srv_n == "global" else ("Europa" if srv_n == "europa" else srv_n.title()),
            "categoria": cat,
            "ids": [],
            "prices_usd": [],
        })
        cl["ids"].append(int(x["id"]))
        pe = sw_db.to_num(x.get("preco_eldorado_usd") or x.get("preco_pa_usd") or x.get("preco_g2g_usd"))
        if pe:
            cl["prices_usd"].append(round(float(pe)))

    return {
        "total_bought": total,
        "active_count": len(active),
        "sold_count": len(sold),
        "global_pct": round((global_n / total) * 100) if total else 0,
        "europa_pct": round((europa_n / total) * 100) if total else 0,
        "lucifer_pct": round((luci_n / total) * 100) if total else 0,
        "min_cost_brl": round(costs[0]) if costs else 0,
        "median_cost_brl": round(statistics.median(costs)) if costs else 0,
        "avg_cost_brl": round(sum(costs) / len(costs)) if costs else 0,
        "max_cost_brl": round(costs[-1]) if costs else 0,
        "avg_roi_real_pct": round(sum(sold_rois) / len(sold_rois), 1) if sold_rois else 0.0,
        "avg_turnover_days": round(sum(sold_days) / len(sold_days), 1) if sold_days else 0.0,
        "total_profit_real_brl": round(sum(sold_profits), 2) if sold_profits else 0.0,
        "profit_per_day_by_cat": profit_per_day_by_cat,
        "active_clusters": list(active_clusters.values()),
    }


def build_cannibalization_warning(
    servidor: str,
    qtd_lds: int | None,
    tem_lucifer: bool,
    target_usd: float | None,
    profile: dict[str, Any] | None,
) -> str:
    if not profile:
        return ""
    srv_n = sw_db.norm_server(servidor or "") or "global"
    cat = _category_for_account(qtd_lds, tem_lucifer)
    key_match = [
        cl for cl in (profile.get("active_clusters") or [])
        if sw_db.norm_server(cl.get("servidor") or "") == srv_n and cl.get("categoria") == cat
    ]
    if not key_match:
        return ""
    cl = key_match[0]
    ids = cl.get("ids") or []
    prices = cl.get("prices_usd") or []
    if len(ids) < 2:
        return ""
    id_str = ", ".join(f"#{i}" for i in ids)
    if prices:
        p_lo, p_hi = min(prices), max(prices)
        if target_usd and p_lo <= target_usd <= p_hi + 25:
            fast_sugg = max(99, p_lo - 30)
            return (
                f"Você já tem {len(ids)} contas ativas nessa mesma faixa ({cl['servidor']} • {cat}: {id_str}, "
                f"US$ {p_lo}–{p_hi}). Para girar sem brigar com o próprio estoque, considere listar em ~US$ {fast_sugg}."
            )
        return (
            f"Atenção: você já tem {len(ids)} contas ativas em {cl['servidor']} • {cat} ({id_str}, US$ {p_lo}–{p_hi})."
        )
    return f"Atenção: você já tem {len(ids)} contas ativas em {cl['servidor']} • {cat} ({id_str})."


def score_account_buyer_match(
    row: dict[str, Any],
    g2g: dict[str, Any] | None,
    profile: dict[str, Any] | None,
) -> dict[str, Any]:
    """Calcula aderência (0–100%) de uma conta ao DNA real de compras do usuário."""
    ns = sw_db.norm_server(row.get("servidor") or "")
    qtd = sw_db.to_int(row.get("qtd_lds")) or 0
    txt = f"{row.get('lds_texto') or ''} {row.get('runas_speed') or ''} {row.get('pvp_extras') or ''} {row.get('notas') or ''}"
    canon = sw_db._parse_canon_lds(row.get("lds_canonicos"))
    luci = bool(row.get("tem_lucifer")) or ("Lucifer" in canon)
    p_now = sw_db.to_num(row.get("preco_negociado_brl") or row.get("preco_pedido_brl") or row.get("preco_brl"))

    score = 0
    reasons: list[str] = []

    if ns == "global":
        score += 25
        reasons.append("Global")
    elif ns == "europa":
        score += 15 if luci else 10
        reasons.append("Europa")
    elif ns == "asia":
        score -= 40
        reasons.append("Ásia (fora do perfil)")

    combo_v4, _ = sw_db.detect_lucifer_combo_v4(row) if luci else ("", [])
    if luci and qtd >= 3:
        if combo_v4 in ("ss", "splus"):
            score += 30
            reasons.append(f"Lúcifer + {combo_v4.upper()}")
        else:
            score += 25
            reasons.append(f"Lúcifer {qtd}LD")
    elif not luci and 5 <= qtd <= 8:
        score += 22
        reasons.append(f"Foco {qtd}LD")
    elif luci and qtd == 2:
        score += 10
        reasons.append("Lúcifer 2LD")
    elif not luci and qtd in (3, 4):
        score += 4

    if p_now is not None and p_now > 0:
        if p_now <= 750:
            score += 20
            reasons.append("Ticket ideal")
        elif p_now <= 1000:
            score += 12
        else:
            score += 2

    if g2g and not g2g.get("price_suspect"):
        pm = g2g.get("profit_mid")
        rm = g2g.get("roi_mid")
        if pm is not None and rm is not None:
            if pm >= 500 and rm >= 100:
                score += 20
                reasons.append("ROI forte")
            elif pm >= 300 and rm >= 60:
                score += 12
            elif pm >= 150:
                score += 5

    ext = extract_ranks_and_extras(txt)
    bonus = 0
    if ext["tem_leo"] and luci:
        bonus += 4
        reasons.append("Leo")
    if (ext["rank_arena"] and _RANK_VAL.get(ext["rank_arena"], -9) >= 1) or (ext["rank_rta"] and _RANK_VAL.get(ext["rank_rta"], -9) >= 1):
        bonus += 3
        reasons.append("Rank P1+/G1+")
    if ext["swift_max"] and ext["swift_max"] >= 215:
        bonus += 2
    if ext["devilmons"] and ext["devilmons"] >= 50:
        bonus += 2
        reasons.append(f"{ext['devilmons']} Dev")
    score += min(10, bonus)

    score = max(0, min(100, int(round(score))))
    target_usd = g2g.get("realistic_usd") if g2g else None
    warn = build_cannibalization_warning(row.get("servidor") or "", qtd, luci, target_usd, profile)
    return {"score": score, "reasons": reasons[:5], "cannibalization_warn": warn}


def parse_manual_watchlist_text(conn: sqlite3.Connection, raw_text: str) -> dict[str, Any]:
    """Extrai LDs, servidor, preço, ranks, runas e extras de um texto solto colado do Zap/Face."""
    raw = str(raw_text or "").strip()
    low = sw_db.strip_accents(raw).lower()
    _, patterns = sw_db.load_tier_dictionary(conn)
    canon_lds = sw_db.extract_canonical_lds(raw, patterns)
    has_luci = ("Lucifer" in canon_lds) or bool(sw_db.LUCIFER_FALLBACK_RE.search(low))
    if has_luci and "Lucifer" not in canon_lds:
        canon_lds.insert(0, "Lucifer")

    srv = "Global"
    if re.search(r"\b(?:europ[ae]?|eu)\b", low):
        srv = "Europa"
    elif re.search(r"\b(?:asia|kr|korea|jp|japan)\b", low):
        srv = "Ásia"

    m_q = _QTD_LD_RE.search(low)
    qtd_lds = int(m_q.group(1)) if m_q else (len(canon_lds) if canon_lds else None)
    if qtd_lds and canon_lds and len(canon_lds) > qtd_lds:
        qtd_lds = len(canon_lds)

    preco = None
    for m in _PRICE_BRL_RE.finditer(raw):
        digits = re.sub(r"[^\d]", "", m.group(1) or m.group(2) or "")
        if digits.isdigit():
            val = float(digits)
            if 50 <= val <= 30000:
                preco = val
                break
    mid_incluso = 1 if re.search(r"mid\s*inclus[oa]|com\s*mid\s*inclus", low) else 0

    ext = extract_ranks_and_extras(raw)
    estagio = "Endgame" if (ext["swift_max"] and ext["swift_max"] >= 220) or "late" in low or "endgame" in low else ("Starter" if "starter" in low or "early" in low else "Mid")
    lds_txt = " + ".join(canon_lds) if canon_lds else raw.splitlines()[0][:100]
    titulo = f"{srv} {qtd_lds or '?'}LD | {lds_txt}"[:110]

    return {
        "titulo": titulo,
        "servidor": srv,
        "qtd_lds": qtd_lds,
        "tem_lucifer": int(has_luci),
        "lds_texto": lds_txt,
        "lds_canonicos": json.dumps(canon_lds, ensure_ascii=False),
        "preco_pedido_brl": preco,
        "mid_incluso": mid_incluso,
        "estagio": estagio,
        "origem": "Manual",
        "status": "avaliando",
        **ext,
    }


def _enrich_watchlist_row(
    conn: sqlite3.Connection,
    row: dict[str, Any],
    fx_rates: dict[str, float] | None = None,
    profile: dict[str, Any] | None = None,
    floor_overrides: dict[int, tuple[int, int]] | None = None,
    intl_offers: list[dict] | None = None,
) -> dict[str, Any]:
    d = dict(row)
    canon = sw_db._parse_canon_lds(d.get("lds_canonicos"))
    d["lds_canon"] = canon
    tmap = sw_db._get_json_tier_map()
    d["tier_breakdown"] = [
        {"ld": ld, "tier": tmap.get(ld, "B")}
        for ld in sorted(canon, key=lambda n: (-sw_db.TIER_RANK.get(tmap.get(n, "B"), 1), n))
    ]
    d["deep_scan"] = None
    raw_ds = d.get("deep_scan_json") or ""
    if raw_ds:
        try:
            d["deep_scan"] = json.loads(raw_ds)
        except Exception:
            d["deep_scan"] = None

    eff_price = sw_db.to_num(d.get("preco_negociado_brl")) or sw_db.to_num(d.get("preco_pedido_brl"))
    d["preco_efetivo_brl"] = eff_price
    mid_fee = sw_db.estimate_mid_fee_brl(eff_price, bool(d.get("mid_incluso"))) if (eff_price and eff_price > 0) else 0
    d["mid_fee_brl"] = mid_fee
    d["custo_total_brl"] = round(eff_price + mid_fee) if (eff_price and eff_price > 0) else None

    if fx_rates is None:
        fx_rates = sw_db.get_fx_rates(conn)
    if floor_overrides is None:
        floor_overrides = sw_db.get_effective_floor_overrides(conn)
    if intl_offers is None:
        intl_offers = sw_db.list_intl_offers_history(conn)

    pseudo = {
        "servidor": d.get("servidor") or "Global",
        "qtd_lds": d.get("qtd_lds"),
        "tem_lucifer": d.get("tem_lucifer"),
        "lds_texto": d.get("lds_texto") or "",
        "lds_canonicos": d.get("lds_canonicos") or "[]",
        "preco_brl": eff_price,
        "mid_incluso": d.get("mid_incluso"),
        "swift_max": d.get("swift_max"),
        "estagio": d.get("estagio") or "Mid",
        "pvp_extras": f"{d.get('rank_arena') or ''} {d.get('rank_rta') or ''} {d.get('rank_siege') or ''} {'leo' if d.get('tem_leo') else ''} {d.get('devilmons') or ''} devilmons {d.get('cristais') or ''} crystals {d.get('notas') or ''}",
    }
    g2g = sw_db.estimate_resale_margin(pseudo, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_offers)
    d["g2g_base"] = g2g
    if profile is None:
        profile = compute_buyer_profile(conn)
    match = score_account_buyer_match(pseudo, g2g, profile)
    d["buyer_match"] = match["score"]
    d["buyer_reasons"] = match["reasons"]
    d["cannibalization_warn"] = match["cannibalization_warn"]

    usd_brl = float((fx_rates or sw_db.DEFAULT_FX_TO_BRL).get("USD", sw_db.USD_TO_BRL))
    base_usd = (d["deep_scan"] or {}).get("fair_usd") or (g2g.get("realistic_usd") if g2g else None)
    if base_usd and base_usd > 0:
        net_eld = sw_db.calc_real_net_brl(float(base_usd), usd_brl, fee_pct=sw_db.PLATFORM_FEES["Eldorado"])
        # Teto de compra (incluindo mid 10%) para atingir 100% e 150% de ROI
        max_buy_100 = max(50, round((net_eld / 2.0) / 1.10 / 10) * 10)
        max_buy_150 = max(50, round((net_eld / 2.5) / 1.10 / 10) * 10)
        d["canela"] = {
            "target_usd": round(float(base_usd)),
            "net_eld_brl": net_eld,
            "max_buy_100_roi_brl": max_buy_100,
            "max_buy_150_roi_brl": max_buy_150,
            "zap_offer_msg": f"Opa! Fecha por R$ {max_buy_100} + mid agora no Pix? Pago na hora com MM confiável.",
        }
    else:
        d["canela"] = None
    return d


def list_watchlist_anuncio_ids(conn: sqlite3.Connection) -> list[int]:
    rows = conn.execute(
        "SELECT anuncio_id FROM watchlist WHERE anuncio_id IS NOT NULL AND status != 'descartada'"
    ).fetchall()
    return [int(r["anuncio_id"]) for r in rows]


def list_watchlist(conn: sqlite3.Connection, fx_rates: dict[str, float] | None = None) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM watchlist ORDER BY CASE status WHEN 'negociando' THEN 0 WHEN 'avaliando' THEN 1 WHEN 'comprada' THEN 2 ELSE 3 END, id DESC"
    ).fetchall()
    if not rows:
        return []
    fx = fx_rates or sw_db.get_fx_rates(conn)
    profile = compute_buyer_profile(conn)
    floor_overrides = sw_db.get_effective_floor_overrides(conn)
    intl_offers = sw_db.list_intl_offers_history(conn)
    return [_enrich_watchlist_row(conn, dict(r), fx, profile, floor_overrides, intl_offers) for r in rows]


def get_watchlist_item(conn: sqlite3.Connection, wid: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM watchlist WHERE id=?", (int(wid),)).fetchone()
    if not row:
        return None
    return _enrich_watchlist_row(conn, dict(row))


def toggle_watchlist_from_anuncio(conn: sqlite3.Connection, anuncio_id: int) -> dict[str, Any]:
    """Adiciona ou remove um anúncio existente do radar na tabela watchlist."""
    aid = int(anuncio_id)
    ex = conn.execute("SELECT id FROM watchlist WHERE anuncio_id=?", (aid,)).fetchone()
    if ex:
        conn.execute("DELETE FROM watchlist WHERE id=?", (ex["id"],))
        conn.commit()
        return {"action": "removed", "item": None}

    arow = conn.execute("SELECT * FROM anuncios WHERE id=?", (aid,)).fetchone()
    if not arow:
        raise ValueError("anuncio_not_found")
    a = dict(arow)
    full_txt = f"{a.get('lds_texto') or ''} {a.get('runas_speed') or ''} {a.get('pvp_extras') or ''}"
    ext = extract_ranks_and_extras(full_txt)
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    srv = a.get("servidor") or "Global"
    qtd = sw_db.to_int(a.get("qtd_lds"))
    lds_txt = a.get("lds_texto") or ""
    titulo = f"{srv} {qtd or '?'}LD | {lds_txt}"[:110]
    cur = conn.execute(
        """INSERT INTO watchlist (
               anuncio_id, titulo, servidor, qtd_lds, tem_lucifer, lds_texto, lds_canonicos,
               preco_pedido_brl, mid_incluso, rank_arena, rank_rta, rank_siege,
               swift_max, vio_max, despair_max, tem_leo, devilmons, cristais,
               estagio, vendedor, link, origem, status, criado_em, atualizado_em
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'avaliando', ?, ?)""",
        (
            aid, titulo, srv, qtd, int(bool(a.get("tem_lucifer"))), lds_txt, a.get("lds_canonicos") or "[]",
            sw_db.to_num(a.get("preco_brl")), int(bool(a.get("mid_incluso"))),
            ext["rank_arena"], ext["rank_rta"], ext["rank_siege"],
            sw_db.to_int(a.get("swift_max")) or ext["swift_max"], ext["vio_max"], ext["despair_max"],
            ext["tem_leo"], ext["devilmons"], ext["cristais"],
            a.get("estagio") or "Mid",
            a.get("vendedor_principal") or a.get("vendedores") or "",
            a.get("link_post") or a.get("album_url") or "",
            a.get("origens") or "",
            now_s, now_s,
        ),
    )
    conn.commit()
    return {"action": "added", "item": get_watchlist_item(conn, int(cur.lastrowid))}


def upsert_watchlist_item(conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, Any]:
    """Cria (incluindo via texto manual) ou edita um item da Watchlist."""
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wid = sw_db.to_int(payload.get("id"))
    raw_text = str(payload.get("raw_text") or "").strip()

    if raw_text and not wid:
        parsed = parse_manual_watchlist_text(conn, raw_text)
        for k, v in payload.items():
            if k not in ("raw_text", "id") and v not in (None, ""):
                parsed[k] = v
        payload = parsed

    if wid and wid > 0:
        ex = conn.execute("SELECT * FROM watchlist WHERE id=?", (wid,)).fetchone()
        if not ex:
            raise ValueError("watchlist_not_found")
        cur_d = dict(ex)
        for field in (
            "titulo", "servidor", "lds_texto", "rank_arena", "rank_rta", "rank_siege",
            "estagio", "vendedor", "link", "origem", "status", "motivo_descarte", "notas",
        ):
            if field in payload:
                val = str(payload.get(field) or "").strip()
                if field in ("rank_arena", "rank_rta", "rank_siege"):
                    val = _norm_rank_str(val)
                cur_d[field] = val
        for nfield in ("qtd_lds", "swift_max", "vio_max", "despair_max", "devilmons", "cristais"):
            if nfield in payload:
                cur_d[nfield] = sw_db.to_int(payload.get(nfield))
        for ffield in ("preco_pedido_brl", "preco_negociado_brl"):
            if ffield in payload:
                cur_d[ffield] = sw_db.to_num(payload.get(ffield))
        for bfield in ("tem_lucifer", "mid_incluso", "tem_leo"):
            if bfield in payload:
                cur_d[bfield] = 1 if payload.get(bfield) in (True, 1, "1", "true", "on") else 0

        if "lds_texto" in payload:
            _, patterns = sw_db.load_tier_dictionary(conn)
            canon = sw_db.extract_canonical_lds(cur_d["lds_texto"], patterns)
            if cur_d["tem_lucifer"] and "Lucifer" not in canon:
                canon.insert(0, "Lucifer")
            elif "Lucifer" in canon:
                cur_d["tem_lucifer"] = 1
            cur_d["lds_canonicos"] = json.dumps(canon, ensure_ascii=False)

        conn.execute(
            """UPDATE watchlist SET
                   titulo=?, servidor=?, qtd_lds=?, tem_lucifer=?, lds_texto=?, lds_canonicos=?,
                   preco_pedido_brl=?, preco_negociado_brl=?, mid_incluso=?,
                   rank_arena=?, rank_rta=?, rank_siege=?,
                   swift_max=?, vio_max=?, despair_max=?, tem_leo=?, devilmons=?, cristais=?,
                   estagio=?, vendedor=?, link=?, origem=?, status=?, motivo_descarte=?, notas=?,
                   atualizado_em=?
               WHERE id=?""",
            (
                cur_d["titulo"][:140], cur_d["servidor"][:24], cur_d["qtd_lds"], int(bool(cur_d["tem_lucifer"])),
                cur_d["lds_texto"][:300], cur_d["lds_canonicos"],
                cur_d["preco_pedido_brl"], cur_d["preco_negociado_brl"], int(bool(cur_d["mid_incluso"])),
                cur_d["rank_arena"][:10], cur_d["rank_rta"][:10], cur_d["rank_siege"][:10],
                cur_d["swift_max"], cur_d["vio_max"], cur_d["despair_max"],
                int(bool(cur_d["tem_leo"])), cur_d["devilmons"], cur_d["cristais"],
                cur_d["estagio"][:20], cur_d["vendedor"][:80], cur_d["link"][:300], cur_d["origem"][:60],
                cur_d["status"][:20], cur_d["motivo_descarte"][:200], cur_d["notas"][:500],
                now_s, wid,
            ),
        )
        conn.commit()
        return get_watchlist_item(conn, wid)  # type: ignore[return-value]

    _, patterns = sw_db.load_tier_dictionary(conn)
    lds_txt = str(payload.get("lds_texto") or "").strip()
    canon = sw_db._parse_canon_lds(payload.get("lds_canonicos")) or sw_db.extract_canonical_lds(lds_txt, patterns)
    has_luci = bool(payload.get("tem_lucifer")) or ("Lucifer" in canon) or bool(sw_db.LUCIFER_FALLBACK_RE.search(sw_db.strip_accents(lds_txt).lower()))
    if has_luci and "Lucifer" not in canon:
        canon.insert(0, "Lucifer")
    srv = str(payload.get("servidor") or "Global").strip() or "Global"
    qtd = sw_db.to_int(payload.get("qtd_lds")) or (len(canon) if canon else None)
    titulo = str(payload.get("titulo") or f"{srv} {qtd or '?'}LD | {lds_txt}").strip()[:140]
    cur = conn.execute(
        """INSERT INTO watchlist (
               anuncio_id, titulo, servidor, qtd_lds, tem_lucifer, lds_texto, lds_canonicos,
               preco_pedido_brl, preco_negociado_brl, mid_incluso,
               rank_arena, rank_rta, rank_siege,
               swift_max, vio_max, despair_max, tem_leo, devilmons, cristais,
               estagio, vendedor, link, origem, status, motivo_descarte, notas,
               criado_em, atualizado_em
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            sw_db.to_int(payload.get("anuncio_id")), titulo, srv[:24], qtd, int(has_luci),
            lds_txt[:300], json.dumps(canon, ensure_ascii=False),
            sw_db.to_num(payload.get("preco_pedido_brl")), sw_db.to_num(payload.get("preco_negociado_brl")),
            1 if payload.get("mid_incluso") in (True, 1, "1", "true", "on") else 0,
            _norm_rank_str(str(payload.get("rank_arena") or "")),
            _norm_rank_str(str(payload.get("rank_rta") or "")),
            _norm_rank_str(str(payload.get("rank_siege") or "")),
            sw_db.to_int(payload.get("swift_max")),
            sw_db.to_int(payload.get("vio_max")),
            sw_db.to_int(payload.get("despair_max")),
            1 if payload.get("tem_leo") in (True, 1, "1", "true", "on") else 0,
            sw_db.to_int(payload.get("devilmons")),
            sw_db.to_int(payload.get("cristais")),
            str(payload.get("estagio") or "Mid")[:20],
            str(payload.get("vendedor") or "")[:80],
            str(payload.get("link") or "")[:300],
            str(payload.get("origem") or "Manual")[:60],
            str(payload.get("status") or "avaliando")[:20],
            str(payload.get("motivo_descarte") or "")[:200],
            str(payload.get("notas") or "")[:500],
            now_s, now_s,
        ),
    )
    conn.commit()
    return get_watchlist_item(conn, int(cur.lastrowid))  # type: ignore[return-value]


def delete_watchlist_item(conn: sqlite3.Connection, wid: int) -> bool:
    cur = conn.execute("DELETE FROM watchlist WHERE id=?", (int(wid),))
    conn.commit()
    return bool(cur.rowcount and cur.rowcount > 0)


def _compute_deep_adjustments(d: dict[str, Any]) -> tuple[float, list[str]]:
    """Calcula bônus realista de Rank + Runas + Extras sobre o valor base."""
    pct = 0.0
    tags: list[str] = []

    best_rank = -99
    best_lbl = ""
    for lbl, rstr in (("Arena", d.get("rank_arena")), ("RTA", d.get("rank_rta")), ("Siege", d.get("rank_siege"))):
        rk = _norm_rank_str(str(rstr or ""))
        if rk in _RANK_VAL and _RANK_VAL[rk] > best_rank:
            best_rank = _RANK_VAL[rk]
            best_lbl = f"{lbl} {rk}"
    if best_rank >= 5:
        pct += 0.10
        tags.append(f"{best_lbl} (+10%)")
    elif best_rank == 4:
        pct += 0.06
        tags.append(f"{best_lbl} (+6%)")
    elif best_rank >= 1:
        pct += 0.04
        tags.append(f"{best_lbl} (+4%)")

    sw_raw = sw_db.to_int(d.get("swift_max"))
    sw_b100 = sw_db.normalize_swift_base100(sw_raw, str(d.get("notas") or ""))
    r_pct = 0.0
    if sw_b100 and sw_b100 >= 225:
        r_pct += 0.08
        tags.append(f"Swift +{sw_b100}b100 (+8%)")
    elif sw_b100 and sw_b100 >= 215:
        r_pct += 0.04
        tags.append(f"Swift +{sw_b100}b100 (+4%)")
    vio = sw_db.to_int(d.get("vio_max"))
    if vio and vio >= 180:
        r_pct += 0.04
        tags.append(f"Vio +{vio} (+4%)")
    desp = sw_db.to_int(d.get("despair_max"))
    if desp and desp >= 180:
        r_pct += 0.02
        tags.append(f"Despair +{desp} (+2%)")
    pct += min(0.12, r_pct)

    dev = sw_db.to_int(d.get("devilmons"))
    if dev and dev >= 100:
        pct += 0.06
        tags.append(f"{dev} Devilmons (+6%)")
    elif dev and dev >= 50:
        pct += 0.03
        tags.append(f"{dev} Devilmons (+3%)")

    xtal = sw_db.to_int(d.get("cristais"))
    if xtal and xtal >= 10000:
        pct += 0.04
        tags.append(f"{xtal} Cristais (+4%)")

    if d.get("tem_leo") and d.get("tem_lucifer"):
        pct += 0.05
        tags.append("Leo+Lúcifer (+5%)")

    return min(0.28, pct), tags


def run_deep_scan_for_watchlist(conn: sqlite3.Connection, wid: int) -> dict[str, Any]:
    """Executa varredura específica ao vivo na Eldorado para 1 conta em análise e grava dossiê completo."""
    item = get_watchlist_item(conn, wid)
    if not item:
        raise ValueError("watchlist_not_found")

    srv = str(item.get("servidor") or "Global")
    srv_q = "Europe" if sw_db.norm_server(srv) == "europa" else ("Asia" if sw_db.norm_server(srv) == "asia" else "Global")
    qtd = sw_db.to_int(item.get("qtd_lds")) or 4
    luci = bool(item.get("tem_lucifer"))
    canon = item.get("lds_canon") or []
    tmap = sw_db._get_json_tier_map()
    non_luci_sorted = sorted(
        [x for x in canon if x != "Lucifer"],
        key=lambda n: (-sw_db.TIER_RANK.get(tmap.get(n, "B"), 1), n),
    )

    queries: list[str] = []
    if luci:
        for p in non_luci_sorted[:2]:
            queries.append(f"Lucifer {p}")
        queries.extend([f"{qtd}LD Lucifer", f"{qtd} LD Lucifer", f"{srv_q} Lucifer"])
    else:
        if non_luci_sorted:
            queries.append(f"{qtd}LD {non_luci_sorted[0]}")
        queries.extend([f"{qtd}LD", f"{qtd} LD", f"{srv_q} {qtd}LD"])

    seen_q: list[str] = []
    for q in queries:
        if q not in seen_q:
            seen_q.append(q)

    by_id: dict[str, dict] = {}
    errors: list[str] = []
    for q in seen_q[:5]:
        try:
            data = sw_market_floor._eldorado_get_json({
                "gameId": 29,
                "category": "Account",
                "searchQuery": q,
                "offerSortingCriterion": "Price",
                "isAscending": "true",
                "pageSize": 50,
                "pageIndex": 1,
            })
            sw_market_floor._consume_eldorado_results(data.get("results") or [], by_id)
        except Exception as exc:
            errors.append(f"{q}: {exc}")

    live_offers = list(by_id.values())
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if live_offers:
        try:
            sw_db.record_intl_offers_snapshot(conn, live_offers, plataforma="Eldorado", now_s=now_s)
        except Exception:
            pass

    intl_offers = sw_db.list_intl_offers_history(conn)
    fx = sw_db.get_fx_rates(conn)
    usd_brl = float(fx.get("USD", sw_db.USD_TO_BRL))
    floor_overrides = sw_db.get_effective_floor_overrides(conn)

    pseudo = {
        "servidor": srv,
        "qtd_lds": qtd,
        "tem_lucifer": int(luci),
        "lds_texto": item.get("lds_texto") or "",
        "lds_canonicos": json.dumps(canon, ensure_ascii=False),
        "preco_brl": item.get("preco_efetivo_brl"),
        "mid_incluso": item.get("mid_incluso"),
        "swift_max": item.get("swift_max"),
        "estagio": item.get("estagio") or "Mid",
        "pvp_extras": f"{item.get('rank_arena') or ''} {item.get('rank_rta') or ''} {item.get('rank_siege') or ''} {'leo' if item.get('tem_leo') else ''}",
    }
    base_g2g = sw_db.estimate_resale_margin(pseudo, fx_rates=fx, floor_overrides=floor_overrides, intl_offers=intl_offers)
    base_floor = float((base_g2g or {}).get("floor_usd") or 120)
    base_mid = float((base_g2g or {}).get("realistic_usd") or 160)
    base_ceil = float((base_g2g or {}).get("ceil_usd") or 200)

    # Ajustes finos de Rank + Runas + Extras (sem inflar em cima de valor já alto)
    adj_pct, adj_tags = _compute_deep_adjustments(item)
    # Remove parte já possivelmente contabilizada por swift/leo no base_g2g
    net_adj = max(0.0, min(0.20, adj_pct * 0.70))

    fast_usd = max(25, round(base_floor * (1.0 + net_adj * 0.6)))
    fair_usd = max(fast_usd + 10, round(base_mid * (1.0 + net_adj)))
    patient_pa_usd = max(fair_usd + 15, round(base_ceil * (1.0 + net_adj) * 1.06))

    cost_t = item.get("custo_total_brl")

    def _scen(usd: int, plat: str) -> dict[str, Any]:
        fee = sw_db.PLATFORM_FEES[plat]
        net = sw_db.calc_real_net_brl(usd, usd_brl, fee_pct=fee)
        prof = round(net - cost_t) if cost_t else None
        roi = round((prof / cost_t) * 100) if (prof is not None and cost_t and cost_t > 0) else None
        return {"usd": usd, "platform": plat, "net_brl": net, "profit_brl": prof, "roi_pct": roi}

    # Seleciona Top 6 concorrentes reais ao vivo (filtrando servidor + loja própria)
    ns_target = sw_db.norm_server(srv) or "global"
    canon_set = set(canon) - {"Lucifer"}
    scored_live: list[tuple[int, float, dict]] = []
    for o in live_offers:
        if "alez-store" in str(o.get("seller") or "").lower():
            continue
        o_title = str(o.get("title") or "")
        o_low = o_title.lower()
        o_luci = ("lucifer" in o_low) or ("light demon" in o_low)
        if luci != o_luci:
            continue
        o_srv = sw_db.norm_server(str(o.get("servidor") or ""))
        if o_srv != ns_target:
            continue
        o_q = sw_db.to_int(o.get("qtd_lds")) or 0
        if abs(o_q - qtd) > 1:
            continue
        overlap = sum(1 for ld in canon_set if ld.lower() in o_low)
        rel = (3 if o_q == qtd else 1) + overlap * 3
        scored_live.append((rel, float(o["price_usd"]), {
            "price_usd": round(float(o["price_usd"]), 2),
            "qtd_lds": o_q,
            "servidor": o.get("servidor") or srv,
            "seller": o.get("seller") or "",
            "title": o_title[:130],
            "url": o.get("url") or "",
            "overlap": overlap,
        }))
    scored_live.sort(key=lambda x: (-x[0], x[1]))
    top_live = [x[2] for x in scored_live[:6]]

    deep_res = {
        "scanned_at": now_s,
        "queries": seen_q[:5],
        "offers_fetched": len(live_offers),
        "errors": errors,
        "adj_pct": round(net_adj * 100, 1),
        "adj_tags": adj_tags,
        "fast_usd": fast_usd,
        "fair_usd": fair_usd,
        "patient_pa_usd": patient_pa_usd,
        "scenarios": {
            "fast": _scen(fast_usd, "Eldorado"),
            "fair": _scen(fair_usd, "Eldorado"),
            "patient_pa": _scen(patient_pa_usd, "PlayerAuctions"),
        },
        "live_comps": top_live,
    }
    conn.execute(
        "UPDATE watchlist SET deep_scan_json=?, deep_scan_at=?, atualizado_em=? WHERE id=?",
        (json.dumps(deep_res, ensure_ascii=False), now_s, now_s, int(wid)),
    )
    conn.commit()
    return get_watchlist_item(conn, wid)  # type: ignore[return-value]
