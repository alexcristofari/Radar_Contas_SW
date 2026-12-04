"""Coletor do Facebook via Chrome local (Playwright) com parada antecipada no SQLite."""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from playwright.sync_api import TimeoutError as PwTimeoutError
from playwright.sync_api import sync_playwright

import sw_db
from sw_whatsapp import cleanup_stale_profile_lock

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PROFILE = BASE_DIR / "dados" / "fb_profile"
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_OUT = BASE_DIR / "dados" / "sw_fb_raw.json"
DEFAULT_GROUP_URL = "https://www.facebook.com/groups/184067825291662?sorting_setting=CHRONOLOGICAL"


def launch_fb_context(pw, profile_dir: Path, minimized: bool = False):
    profile_dir.mkdir(parents=True, exist_ok=True)
    cleanup_stale_profile_lock(profile_dir)
    args = ["--disable-notifications"]
    if minimized:
        args.append("--start-minimized")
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
    m = re.match(r"^(\d+)\s*(min|m|h|hr|hrs|d|sem|w)\b", s)
    if not m:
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


def _extract_visible_posts(page) -> list[dict]:
    js = """
    () => {
        const feed = document.querySelector('[role="feed"]');
        if (!feed) return [];
        const nodes = Array.from(feed.children);
        const results = [];
        for (const el of nodes) {
            const rawText = (el.innerText || '').trim();
            if (!rawText || rawText.length < 20) continue;
            if (el.getAttribute('aria-hidden') === 'true') continue;

            // Tenta expandir "Ver mais" / "See more" antes de capturar o texto
            for (const btn of el.querySelectorAll('[role="button"], div[tabindex="0"], span[role="button"]')) {
                const bt = (btn.innerText || '').trim().toLowerCase();
                if (bt === 'ver mais' || bt === 'see more') {
                    try { btn.click(); } catch (e) {}
                }
            }

            const fullText = (el.innerText || '').trim().slice(0, 3500);
            const authorEl = el.querySelector('h2 a, h3 a, a[href*="/user/"], strong a');
            let vendedor = authorEl ? (authorEl.innerText || '').trim() : '';
            if (!vendedor) {
                const lines = fullText.split(/\\n+/).map(s => s.trim()).filter(Boolean);
                if (lines.length) vendedor = lines[0].slice(0, 80);
            }

            let linkPost = '';
            let dataPost = '';
            const links = Array.from(el.querySelectorAll('a[href]'));
            for (const a of links) {
                const href = a.href || '';
                if (/\\/(?:posts|permalink)\\//i.test(href) || /multi_permalinks=/i.test(href)) {
                    if (!linkPost) linkPost = href;
                    const t = (a.innerText || a.getAttribute('aria-label') || '').trim();
                    if (t && t.length <= 35 && !dataPost) dataPost = t;
                }
            }
            if (!dataPost) {
                for (const sp of el.querySelectorAll('a span, abbr')) {
                    const t = (sp.innerText || sp.getAttribute('aria-label') || '').trim();
                    if (/^(agora|just now|ontem|yesterday|\\d+\\s*(?:min|m|h|d|sem|w))\\b/i.test(t)) {
                        dataPost = t;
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

            const isPinned = /(?:publica[çc][ãa]o\\s+fixada|destaque|pinned\\s+post|featured)/i.test(rawText.slice(0, 180));
            results.push({
                origem: 'Facebook',
                vendedor,
                data_post: dataPost,
                link_post: linkPost,
                texto_completo: fullText,
                links_extras: extras,
                is_pinned: isPinned,
            });
        }
        return results;
    }
    """
    return page.evaluate(js)


def run_scan(
    profile_dir: Path,
    group_url: str,
    hours: int,
    max_posts: int,
    db_path: Path | None,
    out_path: Path,
    incremental: bool = False,
) -> int:
    known_links: set[str] = set()
    if incremental and db_path and db_path.exists():
        conn = sw_db.get_connection(db_path)
        known_links = sw_db.get_known_fb_links(conn, limit=300)
        conn.close()

    collected: list[dict] = []
    seen_keys: set[str] = set()
    new_count = 0
    t_run0 = time.perf_counter()
    t_boot0 = time.perf_counter()
    scrolls_used = 0

    with sync_playwright() as pw:
        ctx = launch_fb_context(pw, profile_dir, minimized=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(group_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(2.0)

        block_reason = _check_auth_or_block(page)
        if block_reason:
            t_boot = round(time.perf_counter() - t_boot0, 2)
            print(f"{block_reason} (t_boot={t_boot:.2f}s)", file=sys.stderr, flush=True)
            ctx.close()
            if db_path and db_path.exists():
                conn = sw_db.get_connection(db_path)
                sw_db.set_meta(conn, "fb_last_timings", json.dumps({
                    "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": block_reason,
                    "t_boot": t_boot,
                    "t_feed": 0.0,
                    "t_total": round(time.perf_counter() - t_run0, 2),
                    "scrolls_used": 0,
                }))
                conn.close()
            return 2

        try:
            page.wait_for_selector('[role="feed"]', timeout=25000)
        except PwTimeoutError:
            t_boot = round(time.perf_counter() - t_boot0, 2)
            block_reason = _check_auth_or_block(page) or "FACEBOOK_FEED_TIMEOUT"
            print(f"{block_reason} (t_boot={t_boot:.2f}s)", file=sys.stderr, flush=True)
            ctx.close()
            if db_path and db_path.exists():
                conn = sw_db.get_connection(db_path)
                sw_db.set_meta(conn, "fb_last_timings", json.dumps({
                    "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": block_reason,
                    "t_boot": t_boot,
                    "t_feed": 0.0,
                    "t_total": round(time.perf_counter() - t_run0, 2),
                    "scrolls_used": 0,
                }))
                conn.close()
            return 2

        time.sleep(1.5)
        t_boot = round(time.perf_counter() - t_boot0, 2)
        t_feed0 = time.perf_counter()
        known_streak = 0
        no_new_scrolls = 0
        non_pinned_seen = 0
        stop_reason = "limit"

        for _ in range(30):
            # Primeira passada expande "Ver mais", pequena pausa para DOM atualizar textos curtos
            _ = _extract_visible_posts(page)
            time.sleep(0.35)
            batch = _extract_visible_posts(page)

            added_this_round = 0
            should_stop = False
            for raw in batch:
                clean_link = _clean_fb_link(raw.get("link_post") or "")
                extras = [_clean_fb_link(u) for u in (raw.get("links_extras") or [])]
                key = clean_link or f"{raw.get('vendedor', '')}|{raw.get('texto_completo', '')[:120]}"
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                added_this_round += 1

                is_pinned = bool(raw.get("is_pinned"))
                age_h = _estimate_age_hours(raw.get("data_post") or "")

                if not is_pinned:
                    non_pinned_seen += 1
                    if clean_link and clean_link in known_links:
                        known_streak += 1
                        if incremental and known_streak >= 2:
                            stop_reason = "known_links"
                            should_stop = True
                            break
                        continue
                    known_streak = 0
                    if non_pinned_seen > 3 and age_h is not None and age_h > hours:
                        stop_reason = "hours_cutoff"
                        should_stop = True
                        break

                new_count += 1
                collected.append({
                    "origem": "Facebook",
                    "vendedor": raw.get("vendedor") or "",
                    "data_post": raw.get("data_post") or "",
                    "link_post": clean_link,
                    "texto_completo": raw.get("texto_completo") or "",
                    "links_extras": [u for u in extras if u],
                })
                if len(collected) >= max_posts:
                    stop_reason = "max_posts"
                    should_stop = True
                    break

            if should_stop:
                break
            no_new_scrolls = 0 if added_this_round > 0 else (no_new_scrolls + 1)
            if no_new_scrolls >= 3:
                stop_reason = "feed_end"
                break

            scrolls_used += 1
            page.evaluate("window.scrollBy(0, 1800)")
            time.sleep(1.3)

        t_feed = round(time.perf_counter() - t_feed0, 2)
        ctx.close()

    t_total = round(time.perf_counter() - t_run0, 2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(collected, ensure_ascii=False, indent=2), encoding="utf-8")

    if db_path and db_path.exists():
        conn = sw_db.get_connection(db_path)
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sw_db.set_meta(conn, "fb_last_scan_ts", now_s)
        sw_db.set_meta(conn, "fb_last_timings", json.dumps({
            "ts": now_s,
            "status": "ok",
            "stop_reason": stop_reason,
            "posts": len(collected),
            "t_boot": t_boot,
            "t_feed": t_feed,
            "t_total": t_total,
            "scrolls_used": scrolls_used,
        }))
        conn.close()

    print(
        f"FACEBOOK_SCAN_OK total_posts={len(collected)} novos_ate_parada={new_count} "
        f"motivo_parada={stop_reason} t_boot={t_boot:.2f}s t_feed={t_feed:.2f}s scrolls={scrolls_used} arquivo={out_path}",
        flush=True,
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Coletor rápido do Facebook via Chrome local (Playwright).")
    parser.add_argument("--profile", default=str(DEFAULT_PROFILE), help="Diretório do perfil Chrome do Facebook.")
    parser.add_argument("--login", action="store_true", help="Abre Chrome para fazer login no Facebook.")
    parser.add_argument("--group-url", default=DEFAULT_GROUP_URL, help="URL do grupo do Facebook.")
    parser.add_argument("--hours", type=int, default=12, help="Janela máxima em horas.")
    parser.add_argument("--max-posts", type=int, default=60, help="Limite máximo de posts coletados.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    parser.add_argument("--output", default=str(DEFAULT_OUT), help="JSON de saída.")
    parser.add_argument("--incremental", action="store_true", help="Para ao encontrar posts seguidos já salvos no SQLite.")
    args = parser.parse_args()

    profile_dir = Path(args.profile)
    if args.login:
        sys.exit(run_login(profile_dir, args.group_url))

    db_path = Path(args.db) if args.db else None
    sys.exit(
        run_scan(
            profile_dir=profile_dir,
            group_url=args.group_url,
            hours=args.hours,
            max_posts=args.max_posts,
            db_path=db_path,
            out_path=Path(args.output),
            incremental=args.incremental,
        )
    )


if __name__ == "__main__":
    main()
