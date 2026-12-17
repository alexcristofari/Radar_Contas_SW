"""Coletor do Facebook via Chrome local (Playwright) com parada antecipada no SQLite."""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from playwright.sync_api import TimeoutError as PwTimeoutError
from playwright.sync_api import sync_playwright

import sw_db
from sw_whatsapp import cleanup_stale_profile_lock

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PROFILE = BASE_DIR / "dados" / "fb_profile"
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_OUT = BASE_DIR / "dados" / "sw_fb_raw.json"
DEFAULT_GROUPS_FILE = BASE_DIR / "fb_groups.json"
DEFAULT_GROUP_URL = "https://www.facebook.com/groups/184067825291662?sorting_setting=CHRONOLOGICAL"
SEARCH_BATCH_SPACED = ("5 LD", "6 LD", "7 LD", "8 LD")
SEARCH_BATCH_COMPACT = ("5LD", "6LD", "7LD", "8LD")
ALL_SEARCH_QUERIES_5_8 = SEARCH_BATCH_SPACED + SEARCH_BATCH_COMPACT


def build_group_search_url(group_url: str, query: str) -> str:
    """Gera URL direta de busca interna dentro de um grupo do Facebook."""
    m = re.search(r"/groups/([^/?#]+)", group_url or "", re.I)
    gid = m.group(1) if m else "184067825291662"
    return f"https://www.facebook.com/groups/{gid}/search/?q={quote(str(query or '').strip())}"


def select_search_queries(batch_idx: int, run_all: bool = False) -> list[str]:
    """Seleciona todas as 8 queries (full) ou alterna entre espaçadas (5 LD..8 LD) e juntas (5LD..8LD)."""
    if run_all:
        return list(ALL_SEARCH_QUERIES_5_8)
    return list(SEARCH_BATCH_SPACED) if (int(batch_idx) % 2 == 0) else list(SEARCH_BATCH_COMPACT)


def load_fb_groups(groups_file: Path, explicit_url: str = "") -> list[dict]:
    if explicit_url:
        return [{"name": "FB Principal", "url": explicit_url, "region": "BR", "default_currency": "BRL", "enabled": True, "max_scrolls": 36}]
    if groups_file.exists():
        try:
            data = json.loads(groups_file.read_text(encoding="utf-8-sig"))
            enabled = [g for g in data if isinstance(g, dict) and g.get("enabled", True) and g.get("url")]
            if enabled:
                return enabled
        except Exception:
            pass
    return [{"name": "FB BR Principal", "url": DEFAULT_GROUP_URL, "region": "BR", "default_currency": "BRL", "enabled": True, "max_scrolls": 36}]


def _ensure_newest_sort(page) -> str:
    """Garante que o feed do grupo esteja ordenado por 'Novos posts' e não 'Mais relevantes'."""
    js_check = """
    () => {
        const feed = document.querySelector('[role="feed"]');
        if (!feed) return 'no_feed';
        const first = feed.firstElementChild;
        const headTxt = (first ? (first.innerText || '') : '').trim().toLowerCase();
        if (/novos posts|new posts|publicaciones nuevas|m[aá]s recientes/i.test(headTxt)) {
            return 'already_newest';
        }
        // Procura botão de ordenação no cabeçalho do feed
        for (const el of (first || document).querySelectorAll('[role="button"], button')) {
            const t = (el.innerText || el.getAttribute('aria-label') || '').trim().toLowerCase();
            if (/mais relevantes|most relevant|atividade recente|recent activity|m[aá]s relevantes|destacados|classificar/i.test(t)) {
                try { el.click(); return 'clicked_dropdown'; } catch (e) {}
            }
        }
        return 'no_dropdown';
    }
    """
    try:
        st = page.evaluate(js_check)
    except Exception:
        return "err"
    if st != "clicked_dropdown":
        return st
    time.sleep(0.9)
    js_pick = """
    () => {
        for (const el of document.querySelectorAll('[role="menuitem"], [role="menuitemradio"], [role="option"], [role="radio"], div[tabindex="0"], span')) {
            const t = (el.innerText || '').trim().toLowerCase();
            if (/^(novos posts|new posts|publicaciones nuevas)$/i.test(t) || /^novos posts\\b|^new posts\\b|^publicaciones nuevas\\b/i.test(t)) {
                try { el.click(); return 'switched_newest'; } catch (e) {}
            }
        }
        return 'option_not_found';
    }
    """
    try:
        res = page.evaluate(js_pick)
        if res == "switched_newest":
            time.sleep(2.0)
        return res
    except Exception:
        return "err"


def launch_fb_context(pw, profile_dir: Path, minimized: bool = False):
    profile_dir.mkdir(parents=True, exist_ok=True)
    cleanup_stale_profile_lock(profile_dir)
    args = ["--disable-notifications"]
    if minimized:
        # Off-screen em vez de --start-minimized: invisível para o usuário, mas sem congelar
        # o IntersectionObserver / scroll virtualizado do feed do Facebook no Windows.
        args.append("--window-position=-2400,-2400")
    kwargs = {
        "channel": "chrome",
        "headless": False,
        "chromium_sandbox": True,
        "args": args,
    }
    if minimized:
        kwargs["viewport"] = {"width": 1280, "height": 900}
    else:
        kwargs["no_viewport"] = True
    return pw.chromium.launch_persistent_context(str(profile_dir), **kwargs)


def _check_auth_or_block(page) -> str | None:
    """Detecta login necessário, checkpoint ou CAPTCHA sem tentar contornar."""
    url = (page.url or "").lower()
    if any(k in url for k in ("/checkpoint", "/two_step_verification", "/recover")):
        return "FACEBOOK_CHECKPOINT_OR_CAPTCHA"
    if "/login" in url or "login.php" in url:
        return "FACEBOOK_AUTH_REQUIRED"
    if page.locator('input[name="email"], input[name="pass"]').count() > 0:
        return "FACEBOOK_AUTH_REQUIRED"
    captcha_sel = (
        'iframe[src*="recaptcha"], iframe[src*="hcaptcha"], '
        'iframe[src*="turnstile"], [data-sitekey]'
    )
    if page.locator(captcha_sel).count() > 0:
        return "FACEBOOK_CHECKPOINT_OR_CAPTCHA"
    return None


def run_login(profile_dir: Path, group_url: str) -> int:
    opened = False
    try:
        with sync_playwright() as pw:
            ctx = launch_fb_context(pw, profile_dir, minimized=False)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://www.facebook.com/", wait_until="domcontentloaded", timeout=60000)
            opened = True
            print("FACEBOOK_LOGIN_READY", flush=True)
            deadline = time.time() + 300
            went_to_group = False
            while time.time() < deadline:
                if _check_auth_or_block(page) is None:
                    if not went_to_group and "/groups/" not in (page.url or "").lower():
                        if page.locator('[role="feed"], [role="navigation"]').count() > 0:
                            went_to_group = True
                            page.goto(group_url, wait_until="domcontentloaded", timeout=60000)
                            time.sleep(2.5)
                            continue
                    if "/groups/" in (page.url or "").lower() and page.locator('[role="feed"]').count() > 0:
                        time.sleep(5)
                        ctx.close()
                        print("FACEBOOK_LOGIN_OK", flush=True)
                        return 0
                time.sleep(2.5)
            ctx.close()
            print("FACEBOOK_LOGIN_TIMEOUT: Login não concluído em 5 minutos.", file=sys.stderr, flush=True)
            return 2
    except Exception as exc:
        if opened:
            print(f"FACEBOOK_CLOSED_BY_USER: {exc}", flush=True)
            return 0
        print(f"FACEBOOK_LAUNCH_ERROR: {exc}", file=sys.stderr, flush=True)
        return 1


def _clean_fb_link(raw_url: str) -> str:
    if not raw_url:
        return ""
    try:
        p = urlparse(raw_url)
        if "l.facebook.com" in p.netloc.lower() and p.path.startswith("/l.php"):
            u = parse_qs(p.query).get("u", [""])[0]
            if u:
                return unquote(u)
        if "facebook.com" in p.netloc.lower():
            qs = parse_qs(p.query)
            if "multi_permalinks" in qs:
                pid = qs["multi_permalinks"][0]
                return f"https://www.facebook.com{p.path.rstrip('/')}/posts/{pid}"
            return sw_db.normalize_url(raw_url)
    except Exception:
        pass
    return raw_url.strip()


def _estimate_age_hours(data_post: str) -> float | None:
    s = (data_post or "").strip().lower()
    if not s:
        return None
    if any(k in s for k in ("agora", "just now", "poucos segundos", "a few seconds")):
        return 0.0
    if "ontem" in s or "yesterday" in s:
        return 24.0
    m = re.search(r"(?:^|\b)(\d+)\s*(min|m|h|hr|hrs|d|sem|w)\b", s)
    if not m:
        if "uma hora" in s or "1 hora" in s:
            return 1.0
        return None
    val = int(m.group(1))
    unit = m.group(2)
    if unit in ("min", "m"):
        return val / 60.0
    if unit in ("h", "hr", "hrs"):
        return float(val)
    if unit == "d":
        return float(val * 24)
    if unit in ("sem", "w"):
        return float(val * 168)
    return None


def _clean_fb_text(raw_text: str) -> str:
    """Remove spam repetido de 'Facebook', linhas ofuscadas de 1 letra e rodapé de comentário."""
    lines = []
    for ln in (raw_text or "").splitlines():
        s = ln.replace("\u034f", "").replace("\u200b", "").replace("\u00a0", " ").strip()
        if not s:
            continue
        low = s.lower()
        if low == "facebook" or low == "·":
            continue
        if low.startswith("comentar como ") or low.startswith("escreva um coment"):
            break
        # Linhas de ofuscação de timestamp do FB (1 caractere isolado por linha)
        if len(s) == 1 and s.isalnum():
            continue
        lines.append(s)
    return "\n".join(lines).strip()


def _extract_visible_posts(page) -> list[dict]:
    js = """
    () => {
        const feed = document.querySelector('[role="feed"]');
        let nodes = feed ? Array.from(feed.children) : [];
        if (nodes.length < 1 || !feed) {
            const arts = Array.from(document.querySelectorAll('[role="main"] [role="article"]'));
            if (arts.length) nodes = arts;
        }
        if (!nodes.length) return [];
        const results = [];
        const relTimeRe = /^(?:agora|just now|ontem|yesterday|\\d+\\s*(?:min|m|h|hr|hrs|d|sem|w)\\b|há\\s+)/i;
        for (const [domIdx, el] of nodes.entries()) {
            const rawText = (el.innerText || '').trim();
            const hasImages = el.querySelectorAll('img[src*="scontent"], img[src*="fbcdn"]').length > 0;
            if (!rawText || rawText.length < (hasImages ? 4 : 8)) continue;
            if (el.getAttribute('aria-hidden') === 'true') continue;
            if (/^classificar feed do grupo/i.test(rawText)) continue;

            // Tenta expandir "Ver mais" / "Ver más" / "See more" antes de capturar o texto
            for (const btn of el.querySelectorAll('[role="button"], div[tabindex="0"], span[role="button"]')) {
                const bt = (btn.innerText || '').trim().toLowerCase();
                if (/^(?:ver\\s+m[aá]is|ver\\s+m[aá]s|see\\s+more|ler\\s+mais|read\\s+more)\\b/i.test(bt)) {
                    try { btn.click(); } catch (e) {}
                }
            }

            const fullText = (el.innerText || '').trim().slice(0, 12000);
            const cleanLines = fullText
                .split(/\\n+/)
                .map(s => s.replace(/[\\u034f\\u200b]/g, '').trim())
                .filter(s => s && s.toLowerCase() !== 'facebook' && s !== '·' && !(s.length === 1 && /[a-z0-9]/i.test(s)));

            let vendedor = '';
            for (const cand of el.querySelectorAll('h2 a, h3 a, a[href*="/user/"], h2, h3, strong a, strong')) {
                const t = (cand.innerText || cand.getAttribute('aria-label') || '').trim();
                if (t && t.length >= 2 && t.length <= 70 && t.toLowerCase() !== 'facebook' && !/^novos posts$/i.test(t)) {
                    vendedor = t;
                    break;
                }
            }
            if (!vendedor && cleanLines.length) vendedor = cleanLines[0].slice(0, 80);

            let linkPost = '';
            let dataPost = '';
            const grpMatch = (window.location.href || '').match(/\\/groups\\/(\\d+)/i);
            const grpId = grpMatch ? grpMatch[1] : '';
            const links = Array.from(el.querySelectorAll('a[href]'));
            for (const a of links) {
                const href = a.href || '';
                if (/\\/(?:posts|permalink)\\//i.test(href) || /multi_permalinks=/i.test(href)) {
                    if (!linkPost) linkPost = href;
                    const t = (a.innerText || a.getAttribute('aria-label') || '').trim();
                    if (t && t.length <= 45 && !dataPost) dataPost = t;
                }
            }
            if (!linkPost && grpId) {
                for (const a of links) {
                    const href = a.href || '';
                    const pm = href.match(/[?&]set=(?:pcb|gm)\\.(\\d{10,22})/i);
                    if (pm) {
                        linkPost = `https://www.facebook.com/groups/${grpId}/posts/${pm[1]}/`;
                        break;
                    }
                }
            }
            if (!dataPost) {
                for (const ln of cleanLines.slice(0, 6)) {
                    if (relTimeRe.test(ln)) {
                        dataPost = ln.split(',')[0].trim();
                        break;
                    }
                }
            }
            if (!dataPost) {
                for (const sp of el.querySelectorAll('a span, abbr, span')) {
                    const t = (sp.innerText || sp.getAttribute('aria-label') || '').trim();
                    if (t.length <= 40 && relTimeRe.test(t)) {
                        dataPost = t.split(',')[0].trim();
                        break;
                    }
                }
            }

            const extras = [];
            for (const a of links) {
                const href = a.href || '';
                if (/(?:imgur\\.com|photos\\.app\\.goo\\.gl|photos\\.google\\.com|l\\.facebook\\.com)/i.test(href)) {
                    if (!extras.includes(href)) extras.push(href);
                }
            }

            const isPinned = /(?:publica[çc][ãa]o\\s+fixada|destaque|pinned\\s+post|featured)/i.test(cleanLines.slice(0, 4).join(' '));
            results.push({
                dom_idx: domIdx,
                origem: 'Facebook',
                vendedor,
                data_post: dataPost,
                link_post: linkPost,
                texto_completo: fullText,
                links_extras: extras,
                is_pinned: isPinned,
                has_images: hasImages,
            });
        }
        return results;
    }
    """
    return page.evaluate(js)


def _resolve_permalink_by_hover(page, dom_idx: int, group_url: str) -> str:
    """Fallback para posts sem foto: faz hover rápido no link de data para o Facebook popular /posts/<id>/."""
    m = re.search(r"/groups/(\d+)", group_url or "")
    if not m:
        return ""
    gid = m.group(1)
    try:
        card = page.locator('[role="feed"] > div').nth(dom_idx)
        ts_links = card.locator(f'a[href*="/groups/{gid}?"]')
        cnt = min(ts_links.count(), 3)
        for i in range(cnt):
            try:
                ts_links.nth(i).hover(timeout=900)
                time.sleep(0.12)
                href = ts_links.nth(i).get_attribute("href") or ""
                if "/posts/" in href or "/permalink/" in href:
                    return _clean_fb_link(href)
            except Exception:
                continue
    except Exception:
        pass
    return ""


def _scan_single_group(
    page,
    grp: dict,
    effective_hours: float,
    max_posts: int,
    known_links: set[str],
    known_sigs: set[str],
    incremental: bool,
) -> tuple[list[dict], dict]:
    gname = grp.get("name") or "Facebook"
    gurl = grp["url"]
    region = str(grp.get("region") or "BR").upper()
    def_cur = str(grp.get("default_currency") or ("BRL" if region == "BR" else "USD")).upper()
    max_scrolls = int(grp.get("max_scrolls") or 30)
    origem_label = "Facebook" if region == "BR" else f"Facebook ({gname.replace('FB ', '').strip()})"

    tg0 = time.perf_counter()
    page.goto(gurl, wait_until="domcontentloaded", timeout=60000)
    time.sleep(2.0)

    block_reason = _check_auth_or_block(page)
    if block_reason:
        return [], {"name": gname, "status": block_reason, "posts": 0, "scrolls": 0, "t_total": round(time.perf_counter() - tg0, 2)}

    try:
        page.wait_for_selector('[role="feed"]', timeout=20000)
    except PwTimeoutError:
        br = _check_auth_or_block(page) or "feed_timeout"
        return [], {"name": gname, "status": br, "posts": 0, "scrolls": 0, "t_total": round(time.perf_counter() - tg0, 2)}

    time.sleep(1.5)
    sort_status = _ensure_newest_sort(page)
    is_chronological = sort_status in ("already_newest", "switched_newest")

    collected: list[dict] = []
    seen_keys: set[str] = set()
    known_streak = 0
    old_streak = 0
    no_new_scrolls = 0
    non_pinned_seen = 0
    scrolls_used = 0
    stop_reason = "limit"

    for _ in range(max_scrolls):
        _ = _extract_visible_posts(page)
        time.sleep(0.75)
        batch = _extract_visible_posts(page)

        added_this_round = 0
        should_stop = False
        for raw in batch:
            clean_text = _clean_fb_text(raw.get("texto_completo") or "")
            has_images = bool(raw.get("has_images"))
            if len(clean_text) < 6 or (
                len(clean_text) < 12 and not has_images and not re.search(r"\d|\bld\b|\bnat\b", clean_text, re.I)
            ):
                continue
            clean_link = _clean_fb_link(raw.get("link_post") or "")
            if not clean_link and isinstance(raw.get("dom_idx"), int):
                clean_link = _resolve_permalink_by_hover(page, raw["dom_idx"], gurl)
            extras_raw = [_clean_fb_link(u) for u in (raw.get("links_extras") or [])]
            extras = list(dict.fromkeys(u for u in extras_raw if u))
            vendedor = (raw.get("vendedor") or "").strip()
            key = clean_link or f"idx:{raw.get('dom_idx')}|{vendedor}|{clean_text[:90]}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            added_this_round += 1

            is_pinned = bool(raw.get("is_pinned"))
            age_h = _estimate_age_hours(raw.get("data_post") or "")

            if not is_pinned:
                non_pinned_seen += 1
                album_hit = any(sw_db.normalize_url(u) in known_links for u in extras)
                v_norm = sw_db.strip_accents(vendedor).lower().strip()
                body_norm = re.sub(r"\s+", " ", sw_db.strip_accents(clean_text).lower()).strip()
                sig_hit = bool(
                    v_norm and any(sig.startswith(f"{v_norm}|") and sig.split("|", 1)[1] in body_norm for sig in known_sigs)
                )
                is_known = bool((clean_link and clean_link in known_links) or album_hit or sig_hit)
                if is_known:
                    known_streak += 1
                else:
                    known_streak = 0

                if age_h is not None and age_h > effective_hours:
                    old_streak += 1
                elif age_h is not None:
                    old_streak = 0

                if is_chronological and non_pinned_seen > 8 and old_streak >= 3:
                    stop_reason = "hours_cutoff"
                    should_stop = True
                    break

            collected.append({
                "origem": origem_label,
                "region": region,
                "default_currency": def_cur,
                "vendedor": vendedor,
                "data_post": raw.get("data_post") or "",
                "link_post": clean_link,
                "texto_completo": clean_text,
                "links_extras": extras,
                "has_images": has_images,
            })
            if not is_pinned and is_chronological and incremental and known_streak >= 10:
                stop_reason = "known_posts"
                should_stop = True
                break
            if len(collected) >= max_posts:
                stop_reason = "max_posts"
                should_stop = True
                break

        if should_stop:
            break
        no_new_scrolls = 0 if added_this_round > 0 else (no_new_scrolls + 1)
        if no_new_scrolls >= 6:
            stop_reason = "feed_end"
            break

        scrolls_used += 1
        page.evaluate("window.scrollBy(0, 820)")
        time.sleep(0.95)

    metric = {
        "name": gname,
        "status": "ok",
        "sort": sort_status,
        "stop_reason": stop_reason,
        "posts": len(collected),
        "scrolls": scrolls_used,
        "t_total": round(time.perf_counter() - tg0, 2),
    }
    print(
        f"FB Grupo '{gname}': {len(collected)} posts | sort={sort_status} | "
        f"parada={stop_reason} | scrolls={scrolls_used} | tempo={metric['t_total']}s",
        flush=True,
    )
    return collected, metric


def _apply_search_recent_filter(page) -> str:
    """Ativa filtro 'Mais recentes' / 'Most recent' na busca do grupo; senão mantém padrão (Mais vistos)."""
    js = """
    () => {
        const candSel = '[role="switch"], input[type="checkbox"], [role="button"], [role="radio"], label, span';
        const cands = Array.from(document.querySelectorAll(candSel));
        for (const el of cands) {
            const txt = (el.innerText || el.getAttribute('aria-label') || '').trim().toLowerCase();
            if (!/^(?:publica[çc][õo]es\\s+mais\\s+recentes|mais\\s+recentes|most\\s+recent|recent\\s+posts|m[aá]s\\s+recientes)$/i.test(txt)) {
                continue;
            }
            const sw = el.closest('[role="switch"], [role="checkbox"], [role="radio"]') || el;
            const checked = (sw.getAttribute('aria-checked') || (sw.checked ? 'true' : '')).toLowerCase();
            if (checked === 'true') return 'already_recent';
            try { sw.click(); return 'recent_on'; } catch (e) {}
            try { el.click(); return 'recent_on'; } catch (e) {}
        }
        return 'top_default';
    }
    """
    try:
        st = page.evaluate(js)
        if st == "recent_on":
            time.sleep(1.8)
        return st
    except Exception:
        return "top_default"


def _search_group_queries(
    page,
    grp: dict,
    queries: list[str],
    known_links: set[str],
    known_sigs: set[str],
    incremental: bool,
    max_scrolls_per_query: int = 5,
    max_age_hours: float = 168.0,
) -> tuple[list[dict], list[dict], str | None]:
    """Pesquisa ativamente termos 5-8 LD dentro do grupo usando 'Mais recentes' (ou Mais vistos padrão)."""
    gname = grp.get("name") or "Facebook"
    gurl = grp["url"]
    region = str(grp.get("region") or "BR").upper()
    def_cur = str(grp.get("default_currency") or ("BRL" if region == "BR" else "USD")).upper()
    origem_label = "Facebook" if region == "BR" else f"Facebook ({gname.replace('FB ', '').strip()})"

    found_posts: list[dict] = []
    search_metrics: list[dict] = []
    seen_keys: set[str] = set()

    for query in queries:
        tq0 = time.perf_counter()
        s_url = build_group_search_url(gurl, query)
        try:
            page.goto(s_url, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            search_metrics.append({"group": gname, "query": query, "sort": "goto_err", "posts": 0, "scrolls": 0, "t_total": round(time.perf_counter() - tq0, 2)})
            continue
        time.sleep(1.6)
        block_reason = _check_auth_or_block(page)
        if block_reason:
            return found_posts, search_metrics, block_reason

        try:
            page.wait_for_selector('[role="feed"], [role="main"] [role="article"]', timeout=15000)
        except PwTimeoutError:
            search_metrics.append({"group": gname, "query": query, "sort": "empty", "posts": 0, "scrolls": 0, "t_total": round(time.perf_counter() - tq0, 2)})
            continue

        time.sleep(1.0)
        sort_mode = _apply_search_recent_filter(page)
        is_recent = sort_mode in ("recent_on", "already_recent")

        q_count = 0
        known_streak = 0
        old_streak = 0
        no_new_scrolls = 0
        scrolls_used = 0

        for _ in range(max_scrolls_per_query):
            _ = _extract_visible_posts(page)
            time.sleep(0.55)
            batch = _extract_visible_posts(page)

            added_round = 0
            should_stop = False
            for raw in batch:
                clean_text = _clean_fb_text(raw.get("texto_completo") or "")
                has_images = bool(raw.get("has_images"))
                if len(clean_text) < 8:
                    continue
                clean_link = _clean_fb_link(raw.get("link_post") or "")
                extras_raw = [_clean_fb_link(u) for u in (raw.get("links_extras") or [])]
                extras = list(dict.fromkeys(u for u in extras_raw if u))
                vendedor = (raw.get("vendedor") or "").strip()
                key = clean_link or f"s:{query}|{vendedor}|{clean_text[:90]}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                added_round += 1

                age_h = _estimate_age_hours(raw.get("data_post") or "")
                if age_h is not None and age_h > max_age_hours:
                    old_streak += 1
                    if is_recent and old_streak >= 3:
                        should_stop = True
                        break
                    continue
                elif age_h is not None:
                    old_streak = 0

                album_hit = any(sw_db.normalize_url(u) in known_links for u in extras)
                v_norm = sw_db.strip_accents(vendedor).lower().strip()
                body_norm = re.sub(r"\s+", " ", sw_db.strip_accents(clean_text).lower()).strip()
                sig_hit = bool(
                    v_norm and any(sig.startswith(f"{v_norm}|") and sig.split("|", 1)[1] in body_norm for sig in known_sigs)
                )
                is_known = bool((clean_link and clean_link in known_links) or album_hit or sig_hit)
                known_streak = (known_streak + 1) if is_known else 0

                found_posts.append({
                    "origem": origem_label,
                    "region": region,
                    "default_currency": def_cur,
                    "vendedor": vendedor,
                    "data_post": raw.get("data_post") or "",
                    "link_post": clean_link,
                    "texto_completo": clean_text,
                    "links_extras": extras,
                    "has_images": has_images,
                })
                q_count += 1
                if incremental and known_streak >= 6:
                    should_stop = True
                    break

            if should_stop:
                break
            no_new_scrolls = 0 if added_round > 0 else (no_new_scrolls + 1)
            if no_new_scrolls >= 2:
                break
            scrolls_used += 1
            page.evaluate("window.scrollBy(0, 820)")
            time.sleep(0.85)

        search_metrics.append({
            "group": gname,
            "query": query,
            "sort": sort_mode,
            "posts": q_count,
            "scrolls": scrolls_used,
            "t_total": round(time.perf_counter() - tq0, 2),
        })

    return found_posts, search_metrics, None


def run_scan(
    profile_dir: Path,
    groups: list[dict],
    hours: int,
    max_posts: int,
    db_path: Path | None,
    out_path: Path,
    incremental: bool = False,
    search_5_8: bool = True,
    search_all: bool = False,
) -> int:
    known_links: set[str] = set()
    known_sigs: set[str] = set()
    effective_hours = float(hours)
    search_batch_idx = 0
    if db_path and db_path.exists():
        conn = sw_db.get_connection(db_path)
        raw_b = sw_db.get_meta(conn, "fb_search_batch_idx", "0")
        try:
            search_batch_idx = int(raw_b or 0)
        except ValueError:
            search_batch_idx = 0
        if incremental:
            known_links = sw_db.get_known_fb_links(conn, limit=400)
            known_sigs = sw_db.get_known_fb_signatures(conn, limit=350)
            last_ts_str = sw_db.get_meta(conn, "fb_last_scan_ts")
            if last_ts_str:
                try:
                    last_dt = datetime.strptime(last_ts_str, "%Y-%m-%d %H:%M:%S")
                    gap_h = max(0.0, (datetime.now() - last_dt).total_seconds() / 3600.0)
                    effective_hours = min(float(hours), max(10.0, gap_h + 2.0))
                except ValueError:
                    pass
        conn.close()

    all_collected: list[dict] = []
    group_metrics: list[dict] = []
    search_metrics: list[dict] = []
    t_run0 = time.perf_counter()
    t_boot0 = time.perf_counter()
    auth_blocked: str | None = None

    with sync_playwright() as pw:
        ctx = launch_fb_context(pw, profile_dir, minimized=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        t_boot = round(time.perf_counter() - t_boot0, 2)
        t_feed0 = time.perf_counter()

        for grp in groups:
            g_posts, g_metric = _scan_single_group(
                page=page,
                grp=grp,
                effective_hours=effective_hours,
                max_posts=max_posts,
                known_links=known_links,
                known_sigs=known_sigs,
                incremental=incremental,
            )
            group_metrics.append(g_metric)
            if g_metric["status"] in ("FACEBOOK_AUTH_REQUIRED", "FACEBOOK_CHECKPOINT_OR_CAPTCHA"):
                auth_blocked = g_metric["status"]
                print(f"{auth_blocked} em '{grp.get('name')}'", file=sys.stderr, flush=True)
                break
            all_collected.extend(g_posts)

        if search_5_8 and not auth_blocked:
            search_queries = select_search_queries(search_batch_idx, run_all=(search_all or not incremental))
            search_targets = [
                g for g in groups
                if g.get("search_5_8", str(g.get("region") or "").upper() == "BR" or "9.5k" in str(g.get("name") or "").lower())
            ]
            if not search_targets and groups:
                search_targets = groups[:1]
            seen_collected = {
                (p.get("link_post") or f"{p.get('vendedor','')}|{p.get('texto_completo','')[:90]}")
                for p in all_collected
            }
            for sgrp in search_targets:
                s_posts, s_mets, s_auth = _search_group_queries(
                    page=page,
                    grp=sgrp,
                    queries=search_queries,
                    known_links=known_links,
                    known_sigs=known_sigs,
                    incremental=incremental,
                )
                search_metrics.extend(s_mets)
                for sp in s_posts:
                    sk = sp.get("link_post") or f"{sp.get('vendedor','')}|{sp.get('texto_completo','')[:90]}"
                    if sk not in seen_collected:
                        seen_collected.add(sk)
                        all_collected.append(sp)
                if s_auth:
                    auth_blocked = s_auth
                    break

        t_feed = round(time.perf_counter() - t_feed0, 2)
        ctx.close()

    t_total = round(time.perf_counter() - t_run0, 2)
    if auth_blocked and not all_collected:
        if db_path and db_path.exists():
            conn = sw_db.get_connection(db_path)
            sw_db.set_meta(conn, "fb_last_timings", json.dumps({
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": auth_blocked,
                "t_boot": t_boot,
                "t_feed": t_feed,
                "t_total": t_total,
                "scrolls_used": 0,
                "groups": group_metrics,
            }, ensure_ascii=False))
            conn.close()
        return 2

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(all_collected, ensure_ascii=False, indent=2), encoding="utf-8")

    total_scrolls = sum(int(m.get("scrolls") or 0) for m in group_metrics)
    if db_path and db_path.exists():
        conn = sw_db.get_connection(db_path)
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sw_db.set_meta(conn, "fb_last_scan_ts", now_s)
        if search_5_8:
            sw_db.set_meta(conn, "fb_search_batch_idx", str((search_batch_idx + 1) % 2))
        sw_db.set_meta(conn, "fb_last_timings", json.dumps({
            "ts": now_s,
            "status": "ok",
            "posts": len(all_collected),
            "t_boot": t_boot,
            "t_feed": t_feed,
            "t_total": t_total,
            "scrolls_used": total_scrolls,
            "groups": group_metrics,
            "searches": search_metrics,
        }, ensure_ascii=False))
        conn.close()

    print(
        f"FACEBOOK_SCAN_OK grupos={len(group_metrics)} total_posts={len(all_collected)} "
        f"t_boot={t_boot:.2f}s t_feed={t_feed:.2f}s scrolls={total_scrolls} arquivo={out_path}",
        flush=True,
    )
    return 0


FB_UNAVAILABLE_PHRASES = (
    "este conteúdo não está disponível",
    "this content isn't available",
    "não está disponível no momento",
    "content isn't available right now",
    "página não encontrada",
    "page isn't available",
)


def check_sold_fb_posts(profile_dir: Path, db_path: Path, max_checks: int = 25) -> int:
    """Verifica posts antigos do Facebook com bom custo/LD e marca os apagados como vendidos."""
    if not db_path.exists():
        print("FB_SOLD_CHECK_SKIP no_db", flush=True)
        return 0
    conn = sw_db.get_connection(db_path)
    rows = conn.execute(
        "SELECT id, link_post, preco_brl FROM anuncios "
        "WHERE status IN ('ativo', 'expirado') AND link_post LIKE '%facebook.com/groups/%/posts/%' "
        "ORDER BY (CASE WHEN status='expirado' THEN 0 ELSE 1 END), "
        "(CASE WHEN COALESCE(preco_brl, 999999) <= 1200 AND COALESCE(qtd_lds, 0) >= 4 THEN 0 ELSE 1 END), "
        "id DESC LIMIT ?",
        (max_checks,),
    ).fetchall()
    if not rows:
        conn.close()
        print("FB_SOLD_CHECK_OK checked=0 sold=0", flush=True)
        return 0

    sold_cnt = 0
    checked_cnt = 0
    auth_err = ""
    with sync_playwright() as pw:
        ctx = launch_fb_context(pw, profile_dir, minimized=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for r in rows:
            url = r["link_post"]
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(1.5)
                blk = _check_auth_or_block(page)
                if blk:
                    auth_err = blk
                    break
                checked_cnt += 1
                body_low = (page.locator("body").inner_text() or "")[:2500].lower()
                if any(ph in body_low for ph in FB_UNAVAILABLE_PHRASES):
                    sw_db.mark_account_sold(conn, int(r["id"]), motivo="post_fb_apagado")
                    sold_cnt += 1
            except Exception:
                continue
        ctx.close()

    if sold_cnt > 0:
        import sw_html
        sw_html.export_html(conn, BASE_DIR / "radar_sw.html")
    conn.close()
    if auth_err and checked_cnt == 0:
        print(f"FB_SOLD_CHECK_AUTH {auth_err}", file=sys.stderr, flush=True)
        return 2
    print(f"FB_SOLD_CHECK_OK checked={checked_cnt} sold={sold_cnt}", flush=True)
    return 0


def _extract_group_id(url: str) -> str:
    m = re.search(r"/groups/([^/?#]+)", str(url or ""), re.I)
    return m.group(1).strip().lower() if m else ""


def discover_sw_groups(profile_dir: Path, groups_file: Path) -> int:
    """Lê https://www.facebook.com/groups/joins/ no Chrome e adiciona grupos de Summoners War em fb_groups.json."""
    existing = []
    if groups_file.exists():
        try:
            existing = json.loads(groups_file.read_text(encoding="utf-8-sig"))
        except Exception:
            existing = []
    if not isinstance(existing, list):
        existing = []
    known_ids = {_extract_group_id(g.get("url", "")) for g in existing if isinstance(g, dict)}
    known_ids.discard("")

    found_raw: list[dict] = []
    with sync_playwright() as pw:
        ctx = launch_fb_context(pw, profile_dir, minimized=False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com/groups/joins/", wait_until="domcontentloaded", timeout=60000)
        time.sleep(2.5)
        blk = _check_auth_or_block(page)
        if blk:
            ctx.close()
            print(f"{blk} ao abrir groups/joins", file=sys.stderr, flush=True)
            return 2
        for _ in range(8):
            page.evaluate("window.scrollBy(0, 900)")
            time.sleep(0.8)
        js = """
        () => {
            const out = [];
            const seen = new Set();
            for (const a of document.querySelectorAll('a[href*="/groups/"]')) {
                const href = a.href || '';
                if (/\\/groups\\/(?:joins|feed|discover|create)\\b/i.test(href)) continue;
                const txt = (a.innerText || a.getAttribute('aria-label') || '').trim();
                if (!txt || /^ver grupo$|^view group$|^acessar$/i.test(txt)) continue;
                const m = href.match(/\\/groups\\/([^/?#]+)/i);
                if (!m) continue;
                const gid = m[1].toLowerCase();
                if (seen.has(gid)) continue;
                seen.add(gid);
                out.push({ gid, name: txt.split('\\n')[0].trim(), url: 'https://www.facebook.com/groups/' + m[1] + '?sorting_setting=CHRONOLOGICAL' });
            }
            return out;
        }
        """
        found_raw = page.evaluate(js) or []
        ctx.close()

    added = 0
    for g in found_raw:
        gid = str(g.get("gid") or "").strip().lower()
        name = str(g.get("name") or "").strip()
        if not gid or gid in known_ids:
            continue
        if not re.search(r"summoners?\s*war", name, re.I):
            continue
        is_trade = bool(re.search(r"compr|vend|troc|buy|sell|trade|vip|mercad", name, re.I))
        is_br = bool(re.search(r"brasil|\bbr\b|compr|vend|troc|desapeg", name, re.I))
        existing.append({
            "name": name[:70],
            "url": g["url"],
            "region": "BR" if is_br else "LATAM",
            "default_currency": "BRL" if is_br else "USD",
            "enabled": is_trade,
            "max_scrolls": 32 if is_br else 26,
        })
        known_ids.add(gid)
        added += 1
        print(f"DISCOVERED_SW_GROUP enabled={is_trade} region={'BR' if is_br else 'LATAM'} name={name}", flush=True)

    groups_file.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DISCOVER_SW_GROUPS_OK total_links={len(found_raw)} added={added} file={groups_file}", flush=True)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Coletor rápido multi-grupos do Facebook via Chrome local (Playwright).")
    parser.add_argument("--profile", default=str(DEFAULT_PROFILE), help="Diretório do perfil Chrome do Facebook.")
    parser.add_argument("--login", action="store_true", help="Abre Chrome para fazer login no Facebook.")
    parser.add_argument("--discover-sw-groups", action="store_true", help="Descobre grupos de Summoners War em facebook.com/groups/joins/.")
    parser.add_argument("--check-sold", action="store_true", help="Verifica posts antigos apagados no Facebook e marca como vendidos.")
    parser.add_argument("--max-checks", type=int, default=25, help="Limite de posts para checar no --check-sold.")
    parser.add_argument("--group-url", default="", help="URL única de grupo (sobrescreve fb_groups.json).")
    parser.add_argument("--groups-file", default=str(DEFAULT_GROUPS_FILE), help="JSON com lista de grupos BR/LATAM.")
    parser.add_argument("--hours", type=int, default=24, help="Janela máxima em horas.")
    parser.add_argument("--max-posts", type=int, default=80, help="Limite máximo de posts por grupo.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    parser.add_argument("--output", default=str(DEFAULT_OUT), help="JSON de saída.")
    parser.add_argument("--incremental", action="store_true", help="Para ao encontrar posts seguidos já salvos no SQLite.")
    parser.add_argument("--no-search", action="store_true", help="Desativa busca ativa 5-8 LDs nos grupos.")
    parser.add_argument("--search-all", action="store_true", help="Busca todas as 8 queries (5 LD..8 LD e 5LD..8LD) na mesma varredura.")
    args = parser.parse_args()

    profile_dir = Path(args.profile)
    if args.login:
        sys.exit(run_login(profile_dir, args.group_url or DEFAULT_GROUP_URL))
    if args.discover_sw_groups:
        sys.exit(discover_sw_groups(profile_dir, Path(args.groups_file)))
    if args.check_sold:
        sys.exit(check_sold_fb_posts(profile_dir, Path(args.db), max_checks=args.max_checks))

    groups = load_fb_groups(Path(args.groups_file), explicit_url=args.group_url)
    db_path = Path(args.db) if args.db else None
    sys.exit(
        run_scan(
            profile_dir=profile_dir,
            groups=groups,
            hours=args.hours,
            max_posts=args.max_posts,
            db_path=db_path,
            out_path=Path(args.output),
            incremental=args.incremental,
            search_5_8=not args.no_search,
            search_all=args.search_all,
        )
    )


if __name__ == "__main__":
    main()
