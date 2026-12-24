"""Scanner ao vivo de pisos internacionais (API pública Eldorado + coleta assistida PlayerAuctions)."""

import argparse
import json
import os
import re
import statistics
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import sw_db
import sw_html

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dados"
DEFAULT_DB = DATA_DIR / "sw_mercado.db"
DEFAULT_HTML = BASE_DIR / "radar_sw.html"
FLOOR_LOCK_PATH = DATA_DIR / "market_floor.lock"
PA_PROFILE_DIR = DATA_DIR / "pa_profile"

ELDORADO_API_URL = "https://www.eldorado.gg/api/flexibleOffers"
ELDORADO_OFFER_URL = "https://www.eldorado.gg/summoners-war-accounts/oa/{offer_id}"

TARGET_SERVERS = ("Global", "Europa")
TARGET_LDS = (5, 6, 7, 8)
PA_SPREAD_FACTOR = {4: 1.10, 5: 1.10, 6: 1.10, 7: 1.08, 8: 1.08, 9: 1.08}

MIN_VALID_USD = {
    3: 25.0,
    4: 45.0,
    5: 65.0,
    6: 95.0,
    7: 135.0,
    8: 185.0,
    9: 230.0,
    10: 270.0,
}

BAIT_RE = re.compile(
    r"\b(?:random|chance|reroll|re-roll|unrolled|starter\s*pack|boosting|pilot(?:ing)?|"
    r"service|farming|redeem|wish\s*list|lucky\s*box|mystery\s*box)\b|"
    r"\bscroll\s*(?:ld|l&d|starter)|"
    r"\b1\s*scroll\b|"
    r"(?<!\d)\d+\s*l&?d\s*scrolls?\b",
    re.I,
)

LD_COUNT_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:x\s*)?(?:\*\s*)?(?:l&?d|lnd|ld5|nat\s*5\s*ld|ld\s*nat\s*5)(?:'?s|5)?\b(?!\s*scrolls?\b)",
    re.I,
)

ANTI_BOT_MARKERS = (
    "just a moment",
    "verify you are human",
    "cf-turnstile",
    "challenge-platform",
    "attention required",
    "access denied",
    "g-recaptcha",
    "hcaptcha",
)


def _pid_alive(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        res = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=6)
        return str(pid) in (res.stdout or "")
    except Exception:
        return False


def _acquire_lock() -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if FLOOR_LOCK_PATH.exists():
        try:
            info = json.loads(FLOOR_LOCK_PATH.read_text(encoding="utf-8"))
            if _pid_alive(int(info.get("pid") or 0)):
                return False
        except Exception:
            pass
    FLOOR_LOCK_PATH.write_text(
        json.dumps({"pid": os.getpid(), "started_at": datetime.now().isoformat(timespec="seconds")}),
        encoding="utf-8",
    )
    return True


def _release_lock() -> None:
    try:
        FLOOR_LOCK_PATH.unlink(missing_ok=True)
    except OSError:
        pass


def is_antibot_page(html_or_title: str) -> bool:
    low = (html_or_title or "").lower()
    return any(marker in low for marker in ANTI_BOT_MARKERS)


def _extract_server(title: str, env_values: list[dict] | None = None) -> str:
    for env in env_values or []:
        eid = str(env.get("id") or "").strip()
        val = str(env.get("value") or "").strip().lower()
        if eid == "0" or val == "global":
            return "Global"
        if eid == "4" or val in ("eu", "europe", "europa"):
            return "Europa"
        if eid == "1" or val == "asia":
            return "Ásia"
        if eid in ("2", "3", "5") or val in ("korea", "japan", "china"):
            return "Ásia"
    low = (title or "").lower()
    if re.search(r"\bglobal\b", low):
        return "Global"
    if re.search(r"\b(?:eu|europe|europa)\b", low):
        return "Europa"
    if re.search(r"\b(?:asia|korea|japan)\b", low):
        return "Ásia"
    return "Global"


FUSION_FREE_RE = re.compile(r"\b(?:veromos|jeanne|eigar|elsharion|gapsoo|sigmarus|riley|fran|kro|loren)\b", re.I)


def _is_fusion_spam(title: str) -> bool:
    hits = {m.group(0).lower() for m in FUSION_FREE_RE.finditer(title or "")}
    return len(hits) >= 2


def extract_qtd_lds_intl(title: str) -> int | None:
    """Extrai quantidade real de LD5 no título internacional sem confundir scrolls, fusões ou 6*."""
    if not title or BAIT_RE.search(title) or _is_fusion_spam(title):
        return None
    for m in LD_COUNT_RE.finditer(title):
        q = int(m.group(1))
        if 2 <= q <= 20:
            return q
    return None


def parse_intl_offer(
    title: str,
    price_usd: float | int | None,
    env_values: list[dict] | None = None,
    offer_id: str = "",
    url: str = "",
    seller: str = "",
    plataforma: str = "Eldorado",
) -> dict | None:
    """Valida oferta internacional contra iscas/starters falsos e normaliza campos."""
    clean_title = " ".join(str(title or "").split())
    if not clean_title or price_usd is None:
        return None
    try:
        p = round(float(price_usd), 2)
    except (TypeError, ValueError):
        return None
    if p <= 0:
        return None

    qtd = extract_qtd_lds_intl(clean_title)
    if qtd is None:
        return None

    min_usd = MIN_VALID_USD.get(qtd, 270.0 if qtd >= 10 else 25.0)
    if p < min_usd:
        return None

    servidor = _extract_server(clean_title, env_values)
    final_url = url or (ELDORADO_OFFER_URL.format(offer_id=offer_id) if offer_id else "")
    return {
        "offer_id": str(offer_id or ""),
        "plataforma": plataforma,
        "servidor": servidor,
        "qtd_lds": qtd,
        "price_usd": p,
        "title": clean_title[:200],
        "url": final_url,
        "seller": str(seller or "")[:80],
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (len(sorted_vals) - 1) * pct
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return float(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo))


def _eldorado_get_json(params: dict) -> dict:
    qs = urllib.parse.urlencode(params)
    url = f"{ELDORADO_API_URL}?{qs}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=18) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _consume_eldorado_results(results: list[dict], by_id: dict[str, dict]) -> list[float]:
    prices_seen: list[float] = []
    for item in results or []:
        offer = item.get("offer") or {}
        oid = str(offer.get("id") or "")
        price_obj = offer.get("pricePerUnitInUSD") or {}
        p = price_obj.get("amount")
        if p is not None:
            try:
                prices_seen.append(float(p))
            except (TypeError, ValueError):
                pass
        if not oid or oid in by_id:
            continue
        user_info = item.get("user") or {}
        parsed = parse_intl_offer(
            title=offer.get("offerTitle") or "",
            price_usd=p,
            env_values=offer.get("tradeEnvironmentValues") or [],
            offer_id=oid,
            seller=user_info.get("username") or "",
            plataforma="Eldorado",
        )
        if parsed:
            by_id[oid] = parsed
    return prices_seen


def fetch_eldorado_offers(
    max_desc_pages: int = 24,
    min_desc_usd: float = 80.0,
    delay_s: float = 0.20,
) -> list[dict]:
    """Coleta ofertas reais de Summoners War (gameId=29) na API pública da Eldorado."""
    by_id: dict[str, dict] = {}

    # Passada 1: varredura descendente de preço garante cobertura total >= US$ 80
    for page_idx in range(1, max_desc_pages + 1):
        data = _eldorado_get_json({
            "gameId": 29,
            "category": "Account",
            "offerSortingCriterion": "Price",
            "isAscending": "false",
            "pageSize": 50,
            "pageIndex": page_idx,
        })
        results = data.get("results") or []
        if not results:
            break
        prices_seen = _consume_eldorado_results(results, by_id)
        if prices_seen and min(prices_seen) < min_desc_usd:
            break
        if delay_s > 0:
            time.sleep(delay_s)

    # Passada 2: buscas direcionadas ascendentes para pisos mais baratos de 4-8 LDs e LDs ancora
    targeted_queries = (
        "4LD", "4 LD", "5LD", "5 LD", "6LD", "6 LD", "7LD", "7 LD", "8LD", "8 LD",
        "Lucifer", "Global Lucifer", "Europe Lucifer", "Lucifer Nephthys", "Lucifer Maximilian",
        "Zerath", "Nephthys", "Maximilian", "Giana", "Lora",
        "Ragdoll", "Tian Lang", "Kovarci", "Wedjat", "Han",
    )
    for q in targeted_queries:
        data = _eldorado_get_json({
            "gameId": 29,
            "category": "Account",
            "searchQuery": q,
            "offerSortingCriterion": "Price",
            "isAscending": "true",
            "pageSize": 50,
            "pageIndex": 1,
        })
        _consume_eldorado_results(data.get("results") or [], by_id)
        if delay_s > 0:
            time.sleep(delay_s)

    return list(by_id.values())


def aggregate_offers_to_floors(
    conn,
    offers: list[dict],
    plataforma: str = "Eldorado",
    fonte: str = "api_eldorado",
    servers: tuple[str, ...] = TARGET_SERVERS,
    ld_counts: tuple[int, ...] = (4, 5, 6, 7, 8, 9),
) -> list[dict]:
    """Agrupa ofertas válidas (sem Lúcifer) por (servidor, qtd_lds), calcula percentis e grava no SQLite."""
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    luci_re = re.compile(r"\bluci(?:fer)?\b|light\s*demon|demon\s*light", re.I)
    grouped: dict[tuple[str, int], list[dict]] = {}
    for off in offers:
        srv = off.get("servidor")
        q = off.get("qtd_lds")
        if srv not in servers or q not in ld_counts:
            continue
        # Mantém contas com Lúcifer fora do piso comum para não inflar 4–9 LD normais
        if off.get("tem_lucifer") or luci_re.search(str(off.get("title") or "")):
            continue
        grouped.setdefault((srv, int(q)), []).append(off)

    saved: list[dict] = []
    for (srv, q), items in sorted(grouped.items()):
        items_sorted = sorted(items, key=lambda x: x["price_usd"])
        prices = [float(x["price_usd"]) for x in items_sorted]
        top_links = [
            {
                "price_usd": round(float(x["price_usd"]), 2),
                "title": x["title"][:120],
                "url": x["url"],
                "seller": x.get("seller") or "",
            }
            for x in items_sorted[:5]
        ]
        row = sw_db.upsert_market_floor(
            conn,
            plataforma=plataforma,
            servidor=srv,
            qtd_lds=q,
            amostras=len(prices),
            min_real_usd=round(prices[0], 2),
            p10_usd=round(_percentile(prices, 0.10), 2),
            p25_usd=round(_percentile(prices, 0.25), 2),
            p50_usd=round(statistics.median(prices), 2),
            p75_usd=round(_percentile(prices, 0.75), 2),
            top_links=top_links,
            fonte=fonte,
            atualizado_em=now_s,
        )
        saved.append(row)
    return saved


def project_pa_from_eldorado(
    conn,
    servers: tuple[str, ...] = TARGET_SERVERS,
    ld_counts: tuple[int, ...] = TARGET_LDS,
    preserve_days: int = 7,
) -> int:
    """Projeta pisos PlayerAuctions a partir da Eldorado sem sobrescrever coleta assistida/manual recente."""
    cutoff = datetime.now() - timedelta(days=max(1, int(preserve_days)))
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing_pa = {}
    for r in sw_db.list_market_floors(conn):
        if r.get("plataforma") == "PlayerAuctions":
            existing_pa[(r.get("servidor"), int(r.get("qtd_lds") or 0))] = r

    eld_map = {}
    for r in sw_db.list_market_floors(conn):
        if r.get("plataforma") == "Eldorado":
            eld_map[(r.get("servidor"), int(r.get("qtd_lds") or 0))] = r

    updated = 0
    for srv in servers:
        for q in ld_counts:
            eld = eld_map.get((srv, q))
            if not eld or (eld.get("amostras") or 0) <= 0:
                continue
            cur_pa = existing_pa.get((srv, q))
            if cur_pa and cur_pa.get("fonte") in ("assistido_pa", "manual"):
                dt_pa = sw_db._parse_dt(cur_pa.get("atualizado_em") or "")
                if dt_pa != datetime.min and dt_pa >= cutoff:
                    continue
            factor = PA_SPREAD_FACTOR.get(q, 1.08)
            scale = lambda v: round(float(v) * factor, 2) if v is not None else None
            sw_db.upsert_market_floor(
                conn,
                plataforma="PlayerAuctions",
                servidor=srv,
                qtd_lds=q,
                amostras=int(eld.get("amostras") or 0),
                min_real_usd=scale(eld.get("min_real_usd")),
                p10_usd=scale(eld.get("p10_usd")),
                p25_usd=scale(eld.get("p25_usd")),
                p50_usd=scale(eld.get("p50_usd")),
                p75_usd=scale(eld.get("p75_usd")),
                top_links=[],
                fonte="projecao_eldorado",
                atualizado_em=now_s,
            )
            updated += 1
    return updated


def _extract_pa_offers_from_cards(cards: list[dict], server_hint: str = "Global", forced_qtd: int | None = None) -> list[dict]:
    parsed_list: list[dict] = []
    for c in cards:
        title = str(c.get("title") or "").strip()
        raw_p = str(c.get("price") or "").replace(",", "")
        m_p = re.search(r"(\d+(?:\.\d{1,2})?)", raw_p)
        if not m_p:
            continue
        url = str(c.get("url") or "").strip()
        oid = ""
        m_id = re.search(r"/summoners-war-account/(\d+a?\d*)", url, re.I)
        if m_id:
            oid = m_id.group(1)
        item = parse_intl_offer(
            title=title,
            price_usd=float(m_p.group(1)),
            env_values=[{"id": "0" if server_hint == "Global" else "4", "value": server_hint}],
            offer_id=oid,
            url=url,
            seller=str(c.get("seller") or ""),
            plataforma="PlayerAuctions",
        )
        if item:
            parsed_list.append(item)
    return parsed_list


def _push_pa_to_notebook(push_url: str, offers: list[dict], servers: tuple[str, ...], ld_counts: tuple[int, ...]) -> dict:
    target = push_url.rstrip("/") + "/api/market-floors/pa-sync"
    payload = json.dumps({
        "offers": offers,
        "servers": list(servers),
        "ld_counts": list(ld_counts),
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        target,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def scan_pa_assisted(
    conn,
    servers: tuple[str, ...] = ("Global", "Europa"),
    ld_counts: tuple[int, ...] = (4, 5, 6, 7, 8),
    interactive: bool = True,
    probe_html: str | None = None,
    push_url: str = "",
) -> dict:
    """Coleta assistida na PlayerAuctions com navegador visível; nunca burla CAPTCHA/Cloudflare."""
    if probe_html is not None and is_antibot_page(probe_html):
        return {"ok": False, "status": "blocked_antibot", "saved": 0}

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        return {"ok": False, "status": f"playwright_unavailable: {exc}", "saved": 0}

    PA_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    collected_by_key: dict[str, dict] = {}
    blocked = False

    query_plan: list[tuple[str, str]] = []
    for srv in servers:
        q_lds = ld_counts if srv == "Global" else tuple(q for q in ld_counts if q <= 7)
        for q in q_lds:
            query_plan.append((srv, f"{q} LD"))
    if "Global" in servers:
        for ld_kw in ("Lucifer", "Zerath", "Nephthys", "Maximilian"):
            query_plan.append(("Global", ld_kw))

    with sync_playwright() as p:
        ctx = None
        for ch in ("chrome", "msedge"):
            try:
                ctx = p.chromium.launch_persistent_context(
                    str(PA_PROFILE_DIR),
                    channel=ch,
                    headless=False,
                    args=["--disable-blink-features=AutomationControlled"],
                )
                print(f"[PA Assistido] Navegador aberto ({ch}) — {len(query_plan)} buscas planejadas.")
                break
            except Exception:
                continue
        if ctx is None:
            return {"ok": False, "status": "browser_unavailable", "saved": 0}

        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for idx, (srv, kw) in enumerate(query_plan, 1):
                pa_srv = "Global" if srv == "Global" else "Europe"
                kw_enc = urllib.parse.quote_plus(kw)
                url = (
                    f"https://www.playerauctions.com/summoners-war-account/"
                    f"?Keyword={kw_enc}&ServerName={pa_srv}&SortField=lowest-price"
                )
                print(f"[PA Assistido] ({idx}/{len(query_plan)}) {srv} • {kw}...")
                page.goto(url, wait_until="domcontentloaded", timeout=35000)
                time.sleep(2.2)
                body_txt = page.content()
                title_txt = page.title()
                if is_antibot_page(f"{title_txt}\n{body_txt[:4000]}"):
                    if not interactive:
                        blocked = True
                        break
                    print(
                        f"\n[PA Assistido] Verificação humana detectada em {srv} • {kw}.\n"
                        "Resolva na janela aberta do navegador e pressione ENTER para continuar (ou 'q' + ENTER para encerrar): "
                    )
                    ans = input().strip().lower()
                    if ans == "q":
                        blocked = True
                        break
                    time.sleep(1.5)
                    if is_antibot_page(page.title()):
                        blocked = True
                        break

                cards = page.evaluate(
                    """() => {
                        const out = [];
                        const els = document.querySelectorAll('.offer-card, [class*="OfferCard"], .offer-list-item, [class*="offer-item"], tr, article');
                        for (const el of els) {
                            const text = (el.innerText || '').trim();
                            if (!text || text.length < 15) continue;
                            const a = el.querySelector('a[href*="/summoners-war-account/"]');
                            if (!a) continue;
                            const pm = text.match(/\\$\\s*([\\d,]+(?:\\.\\d{1,2})?)/);
                            if (!pm) continue;
                            const titleEl = el.querySelector('h2, h3, .offer-title, [class*="title"]') || a;
                            out.push({
                                title: (titleEl.innerText || a.innerText || '').trim(),
                                price: pm[1],
                                url: a.href || '',
                            });
                        }
                        return out;
                    }"""
                )
                parsed = _extract_pa_offers_from_cards(cards or [], server_hint=srv)
                for it in parsed:
                    dk = it.get("offer_id") or it.get("url") or f"{srv}:{it['qtd_lds']}:{it['title'][:60]}:{it['price_usd']}"
                    collected_by_key[dk] = it
                print(f"    -> +{len(parsed)} ofertas válidas (acumulado único: {len(collected_by_key)})")
                time.sleep(1.0)
        finally:
            ctx.close()

    collected = list(collected_by_key.values())
    if blocked and not collected:
        return {"ok": False, "status": "blocked_antibot", "saved": 0}

    snap = sw_db.record_intl_offers_snapshot(conn, collected, plataforma="PlayerAuctions")
    saved = aggregate_offers_to_floors(
        conn,
        collected,
        plataforma="PlayerAuctions",
        fonte="assistido_pa",
        servers=servers,
        ld_counts=ld_counts,
    )
    if saved:
        sw_db.set_meta(conn, "pa_floors_last_run", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    push_res = None
    if push_url and collected:
        try:
            push_res = _push_pa_to_notebook(push_url, collected, servers, ld_counts)
            print(f"[PA Assistido] Sincronizado com notebook ({push_url}): {push_res}")
        except Exception as exc:
            push_res = {"ok": False, "error": str(exc)[:200]}
            print(f"[PA Assistido] AVISO: falha ao enviar ao notebook: {exc}")

    return {
        "ok": bool(saved or collected),
        "status": "ok" if (saved or collected) else "no_offers",
        "saved": len(saved),
        "offers": len(collected),
        "snapshot": snap,
        "pushed": push_res,
    }


def run_eldorado_sync(conn, include_meta: bool = True, export_html: bool = True) -> dict:
    """Executa varredura Eldorado + histórico de giro + projeção PA + Meta LDs + export HTML."""
    try:
        offers = fetch_eldorado_offers()
        snap_res = sw_db.record_intl_offers_snapshot(conn, offers, plataforma="Eldorado")
        saved_eld = aggregate_offers_to_floors(conn, offers, plataforma="Eldorado", fonte="api_eldorado")
        proj_pa = project_pa_from_eldorado(conn)
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sw_db.set_meta(conn, "market_floors_last_run", now_s)
        sw_db.set_meta(conn, "market_floors_last_error", "")

        meta_count = 0
        inv_priced = 0
        if include_meta:
            import sw_inventory_pricer
            import sw_ld_meta

            meta_res = sw_ld_meta.compute_and_save_ld_meta(conn, eld_offers=offers)
            meta_count = int(meta_res.get("saved") or 0)
            inv_res = sw_inventory_pricer.price_all_active_inventory(conn, eld_pool=offers, fetch_live=True)
            inv_priced = len(inv_res)

        if export_html:
            sw_html.export_html(conn, DEFAULT_HTML)

        return {
            "ok": True,
            "offers": len(offers),
            "snapshot": snap_res,
            "eldorado_rows": len(saved_eld),
            "pa_projected": proj_pa,
            "ld_meta_saved": meta_count,
            "inv_priced": inv_priced,
            "updated_at": now_s,
        }
    except Exception as exc:
        sw_db.set_meta(conn, "market_floors_last_error", str(exc)[:300])
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Scanner ao vivo Eldorado + coleta assistida PA.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    parser.add_argument("--eldorado", action="store_true", help="Atualizar pisos via API pública da Eldorado.")
    parser.add_argument("--meta", action="store_true", help="Recalcular ranking Meta RTA & LDs valiosos.")
    parser.add_argument("--pa-assisted", action="store_true", help="Abrir Chrome/Edge visível para atualizar pisos PA.")
    parser.add_argument("--push-url", default="", help="URL do notebook para enviar ofertas PA (ex: http://192.168.15.49:8080).")
    parser.add_argument("--no-html", action="store_true", help="Não reexportar radar_sw.html.")
    args = parser.parse_args()

    if not args.eldorado and not args.meta and not args.pa_assisted:
        args.eldorado = True
        args.meta = True

    if not _acquire_lock():
        print("MARKET_FLOOR_LOCKED_BUSY")
        return

    conn = sw_db.get_connection(Path(args.db))
    try:
        if args.pa_assisted:
            res_pa = scan_pa_assisted(conn, interactive=True, push_url=args.push_url)
            print("PA_ASSISTED_RESULT", json.dumps(res_pa, ensure_ascii=False))
            if not args.no_html:
                sw_html.export_html(conn, DEFAULT_HTML)
        elif args.eldorado:
            res = run_eldorado_sync(conn, include_meta=bool(args.meta), export_html=not args.no_html)
            print("ELDORADO_SYNC_OK", json.dumps(res, ensure_ascii=False))
        elif args.meta:
            import sw_ld_meta

            meta_res = sw_ld_meta.compute_and_save_ld_meta(conn)
            if not args.no_html:
                sw_html.export_html(conn, DEFAULT_HTML)
            print("LD_META_OK", json.dumps(meta_res, ensure_ascii=False))
    finally:
        conn.close()
        _release_lock()


if __name__ == "__main__":
    main()
