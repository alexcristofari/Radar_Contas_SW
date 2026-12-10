"""Coletor do WhatsApp Web via Chrome local (Playwright) restrito aos grupos autorizados."""

import argparse
import json
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import TimeoutError as PwTimeoutError
from playwright.sync_api import sync_playwright

import sw_db

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PROFILE = BASE_DIR / "dados" / "wpp_profile"
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_OUT = BASE_DIR / "dados" / "sw_wpp_raw.json"
PRE_TEXT_RE = re.compile(r"^\[(\d{1,2}:\d{2}(?:\s*[AP]M)?),\s*(\d{1,2}/\d{1,2}/\d{2,4})\]\s*(.+?):\s*$", re.I)
ALBUM_RE = re.compile(r"https?://(?:(?:www\.)?imgur\.com/(?:a|gallery)/[A-Za-z0-9_-]+|photos\.app\.goo\.gl/[A-Za-z0-9_-]+)", re.I)


def parse_wpp_dt(time_str: str, date_str: str) -> datetime | None:
    for dfmt in ("%d/%m/%Y", "%m/%d/%Y", "%d/%m/%y", "%m/%d/%y"):
        for tfmt in ("%H:%M", "%I:%M %p"):
            try:
                return datetime.strptime(f"{date_str.strip()} {time_str.strip().upper()}", f"{dfmt} {tfmt}")
            except ValueError:
                continue
    return None


def cleanup_stale_profile_lock(profile_dir: Path) -> None:
    """Remove locks órfãos de perfil Chrome apenas quando nenhum Chrome ativo estiver usando esse diretório."""
    lock_names = ("lockfile", "SingletonLock", "SingletonCookie", "SingletonSocket")
    existing = [profile_dir / name for name in lock_names if (profile_dir / name).exists()]
    if not existing:
        return
    needle = profile_dir.name.replace("'", "''")
    ps = (
        "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
        f"Where-Object {{ $_.CommandLine -like '*{needle}*' }} | Select-Object -ExpandProperty ProcessId"
    )
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=8)
        active_pids = [ln.strip() for ln in (res.stdout or "").splitlines() if ln.strip().isdigit()]
    except Exception:
        active_pids = []
    if active_pids:
        return
    for lf in existing:
        try:
            lf.unlink(missing_ok=True)
        except OSError:
            pass


def launch_context(pw, profile_dir: Path, minimized: bool = False):
    profile_dir.mkdir(parents=True, exist_ok=True)
    cleanup_stale_profile_lock(profile_dir)
    extra_args = ["--start-minimized"] if minimized else []
    return pw.chromium.launch_persistent_context(
        str(profile_dir),
        channel="chrome",
        headless=False,
        viewport={"width": 1280, "height": 860},
        args=extra_args,
    )


def run_login(profile_dir: Path) -> int:
    opened = False
    try:
        with sync_playwright() as pw:
            ctx = launch_context(pw, profile_dir, minimized=False)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)
            opened = True
            print("WHATSAPP_QR_READY", flush=True)
            try:
                page.wait_for_selector("#pane-side", timeout=300000)
            except PwTimeoutError:
                print("WHATSAPP_LOGIN_TIMEOUT: QR Code não foi escaneado em 5 minutos.", file=sys.stderr, flush=True)
                ctx.close()
                return 2
            time.sleep(8)
            ctx.close()
            print("WHATSAPP_LOGIN_OK", flush=True)
            return 0
    except Exception as exc:
        if opened:
            print(f"WHATSAPP_CLOSED_BY_USER: {exc}", flush=True)
            return 0
        print(f"WHATSAPP_LAUNCH_ERROR: {exc}", file=sys.stderr, flush=True)
        return 1


def _find_search_box(page):
    for sel in (
        '#side div[contenteditable="true"]',
        '#side [aria-label*="Pesquisar"]',
        '#side [aria-label*="Search"]',
    ):
        loc = page.locator(sel).first
        if loc.count() > 0:
            return loc
    return None


def _norm_group(text: str) -> str:
    """Normaliza nome de grupo removendo símbolos (®, Ⓡ, ™), invisíveis, acentos e espaços extras."""
    cleaned = re.sub(r"[\u00ae\u24c7\u2122\ufe0f\u200b-\u200f\u202a-\u202e]", "", text or "")
    no_acc = "".join(c for c in unicodedata.normalize("NFKD", cleaned) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", no_acc).strip().lower()


def _clear_sidebar_search(page) -> None:
    for sel in ('#side button[aria-label*="Cancelar"]', '#side button[aria-label*="Limpar"]', '#side [data-icon="x-alt"]'):
        btn = page.locator(sel).first
        if btn.count() > 0 and btn.is_visible():
            btn.click()
            time.sleep(0.5)
            return


def _main_matches_group(page, target_norm: str) -> bool:
    for el in page.locator('#main header span[title], #main header span[dir="auto"]').all():
        txt = (el.get_attribute("title") or el.inner_text() or "").strip()
        if _norm_group(txt) == target_norm:
            return True
    return False


def _click_matching_group(page, target_norm: str) -> bool:
    count = page.locator('#pane-side span[title]').count()
    matching_titles = []
    for i in range(count):
        title = (page.locator('#pane-side span[title]').nth(i).get_attribute("title") or "").strip()
        if _norm_group(title) == target_norm:
            matching_titles.append(i)
    for idx in reversed(matching_titles):
        el = page.locator('#pane-side span[title]').nth(idx)
        if el.count() == 0:
            continue
        el.click()
        time.sleep(0.8)
        if _main_matches_group(page, target_norm):
            return True
        back = page.locator('#side [aria-label*="Voltar"], #side [aria-label*="Back"], #side [data-icon="back"]').first
        if back.count() > 0 and back.is_visible():
            back.click()
            time.sleep(0.5)
    return False


def _dismiss_blocking_dialogs(page) -> None:
    """Fecha modais de boas-vindas/novidades do WhatsApp Web que bloqueiam cliques na barra lateral."""
    for _ in range(3):
        dlg = page.locator('[role="dialog"][aria-modal="true"]').first
        if dlg.count() == 0 or not dlg.is_visible():
            return
        clicked = False
        for sel in (
            '[role="dialog"][aria-modal="true"] button[aria-label*="Fechar"]',
            '[role="dialog"][aria-modal="true"] button[aria-label*="Close"]',
            '[role="dialog"][aria-modal="true"] [data-icon="x"]',
            '[role="dialog"][aria-modal="true"] button',
        ):
            btns = page.locator(sel)
            for i in range(min(btns.count(), 5)):
                b = btns.nth(i)
                try:
                    if not b.is_visible():
                        continue
                    txt = (b.inner_text() or b.get_attribute("aria-label") or "").strip().lower()
                    if sel.endswith("button") and not any(
                        k in txt for k in ("continuar", "continue", "ok", "fechar", "close", "agora nao", "agora não", "not now", "pular", "skip", "entendi", "got it")
                    ):
                        continue
                    b.click(timeout=3000)
                    time.sleep(0.5)
                    clicked = True
                    break
                except Exception:
                    continue
            if clicked:
                break
        if not clicked:
            try:
                page.keyboard.press("Escape")
                time.sleep(0.5)
            except Exception:
                return


def _open_group(page, group_name: str) -> bool:
    target_norm = _norm_group(group_name)
    _dismiss_blocking_dialogs(page)
    _clear_sidebar_search(page)
    if _click_matching_group(page, target_norm):
        return True

    search = _find_search_box(page)
    if not search:
        return False
    search.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    query = re.sub(r"\s+", " ", re.sub(r"[\u00ae\u24c7\u2122\ufe0f]", "", group_name or "")).strip()
    page.keyboard.type(query, delay=15)
    time.sleep(0.9)
    ok = _click_matching_group(page, target_norm)
    _clear_sidebar_search(page)
    return ok


WEEKDAY_PT = {
    "segunda": 0, "segunda-feira": 0, "monday": 0,
    "terca": 1, "terca-feira": 1, "tuesday": 1,
    "quarta": 2, "quarta-feira": 2, "wednesday": 2,
    "quinta": 3, "quinta-feira": 3, "thursday": 3,
    "sexta": 4, "sexta-feira": 4, "friday": 4,
    "sabado": 5, "saturday": 5,
    "domingo": 6, "sunday": 6,
}
PRICE_HINT_RE = re.compile(r"(?:r\$\s*\d|\d+\s*(?:\+\s*(?:mid|mm)|r\$)|valor\s*:?\s*\d)", re.I)
NEW_OFFER_START_RE = re.compile(r"^\s*(?:vendo|global|europ[ae]|asia|conta|\+?\d+\s*lds?)\b", re.I)


def _resolve_date_hint(hint: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", (hint or "").strip().lower()) if not unicodedata.combining(c))
    if not s:
        return ""
    today = datetime.now().date()
    if s in ("hoje", "today"):
        return today.strftime("%d/%m/%Y")
    if s in ("ontem", "yesterday"):
        return (today - timedelta(days=1)).strftime("%d/%m/%Y")
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", s)
    if m:
        y = m.group(3)
        if len(y) == 2:
            y = "20" + y
        return f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{y}"
    if s in WEEKDAY_PT:
        target_wd = WEEKDAY_PT[s]
        for delta in range(1, 8):
            d = today - timedelta(days=delta)
            if d.weekday() == target_wd:
                return d.strftime("%d/%m/%Y")
    return ""


def _extract_group_messages(page, group_name: str, cutoff: datetime, max_scrolls: int = 55) -> list[dict]:
    cutoff_ms = int(cutoff.timestamp() * 1000)
    js_scroll_and_extract = """
    async ([maxScrolls, cutoffMs]) => {
        const main = document.querySelector('#main');
        if (!main) return [];
        let scroller = null;
        const sampleMsg = main.querySelector('[data-pre-plain-text], [role="row"]');
        let cur = sampleMsg ? sampleMsg.parentElement : null;
        while (cur && cur !== main) {
            if (cur.scrollHeight > cur.clientHeight + 50 && getComputedStyle(cur).overflowY.match(/auto|scroll/)) {
                scroller = cur;
                break;
            }
            cur = cur.parentElement;
        }
        if (!scroller) {
            for (const el of main.querySelectorAll('div')) {
                if (el.scrollHeight > el.clientHeight + 50 && getComputedStyle(el).overflowY.match(/auto|scroll/)) {
                    scroller = el;
                    break;
                }
            }
        }
        const collected = new Map();
        const dayRe = /^(hoje|today|ontem|yesterday|\\d{1,2}\\/\\d{1,2}\\/\\d{2,4}|segunda(?:-feira)?|ter[cç]a(?:-feira)?|quarta(?:-feira)?|quinta(?:-feira)?|sexta(?:-feira)?|s[aá]bado|domingo|monday|tuesday|wednesday|thursday|friday|saturday|sunday)$/i;
        const noiseHeaderRe = /^(encaminhada|forwarded|encaminhada com frequ[eê]ncia|frequently forwarded|ler mais|read more|clique para.*|baixar.*|\\+\\d{1,3}|\\d{1,2}:\\d{2}(?:\\s*[ap]m)?)$/i;

        const parsePreMs = (pre) => {
            const m = pre.match(/^\\[(\\d{1,2}:\\d{2})(?:\\s*([AP]M))?,\\s*(\\d{1,2})\\/(\\d{1,2})\\/(\\d{2,4})\\]/i);
            if (!m) return null;
            let [hh, mm] = m[1].split(':').map(Number);
            if (m[2]) {
                const ampm = m[2].toUpperCase();
                if (ampm === 'PM' && hh < 12) hh += 12;
                if (ampm === 'AM' && hh === 12) hh = 0;
            }
            let d = Number(m[3]), mo = Number(m[4]), yr = Number(m[5]);
            if (yr < 100) yr += 2000;
            if (mo > 12) { const tmp = d; d = mo; mo = tmp; }
            return new Date(yr, mo - 1, d, hh, mm, 0).getTime();
        };

        const parseDateHintMs = (dateTxt, timeTxt) => {
            if (!timeTxt) return null;
            const tm = timeTxt.match(/^(\\d{1,2}):(\\d{2})(?:\\s*([AP]M))?$/i);
            if (!tm) return null;
            let hh = Number(tm[1]), mm = Number(tm[2]);
            if (tm[3]) {
                const ampm = tm[3].toUpperCase();
                if (ampm === 'PM' && hh < 12) hh += 12;
                if (ampm === 'AM' && hh === 12) hh = 0;
            }
            const now = new Date();
            let d = now.getDate(), mo = now.getMonth() + 1, yr = now.getFullYear();
            const low = (dateTxt || '').trim().toLowerCase();
            if (/^ontem$|^yesterday$/i.test(low)) {
                const prev = new Date(yr, mo - 1, d - 1, hh, mm, 0);
                return prev.getTime();
            }
            const dm = low.match(/^(\\d{1,2})\\/(\\d{1,2})\\/(\\d{2,4})$/);
            if (dm) {
                d = Number(dm[1]); mo = Number(dm[2]); yr = Number(dm[3]);
                if (yr < 100) yr += 2000;
                if (mo > 12) { const tmp = d; d = mo; mo = tmp; }
                return new Date(yr, mo - 1, d, hh, mm, 0).getTime();
            }
            if (/^hoje$|^today$/i.test(low)) {
                return new Date(yr, mo - 1, d, hh, mm, 0).getTime();
            }
            return null;
        };

        const extractCaptionText = (root) => {
            const els = Array.from(root.querySelectorAll('.selectable-text')).filter(el => {
                let p = el.parentElement;
                while (p && p !== root) {
                    if (p.classList && p.classList.contains('selectable-text')) return false;
                    p = p.parentElement;
                }
                return true;
            });
            const parts = els.map(e => (e.innerText || '').trim()).filter(Boolean);
            return Array.from(new Set(parts)).join('\\n').trim();
        };

        const grab = async () => {
            for (let pass = 0; pass < 6; pass++) {
                let clicked = false;
                const candEls = main.querySelectorAll('button, [role="button"], span[role="button"], span.read-more-button, [data-testid*="read-more"], span');
                for (const btn of candEls) {
                    if (btn.tagName === 'SPAN' && !btn.getAttribute('role') && !btn.classList.contains('read-more-button') && btn.children.length > 0) {
                        continue;
                    }
                    const txt = (btn.innerText || '').trim();
                    if (/^(?:\\.\\.\\.\\s*)?(ler mais|read more|leer m[aá]s)$/i.test(txt)) {
                        try {
                            btn.scrollIntoView({ block: 'center', inline: 'nearest' });
                            btn.click();
                            clicked = true;
                        } catch (e) {}
                    }
                }
                if (!clicked) break;
                await new Promise(r => setTimeout(r, 350));
            }

            let activeDate = '';
            let oldCount = 0;
            const root = scroller || main;
            const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
            let node;
            while ((node = walker.nextNode())) {
                const isRow = node.getAttribute && node.getAttribute('role') === 'row';
                if (isRow) {
                    const preEl = node.querySelector('[data-pre-plain-text]');
                    const pre = preEl ? (preEl.getAttribute('data-pre-plain-text') || '') : '';
                    if (!preEl && !node.querySelector('.selectable-text')) {
                        const dtTxt = (node.innerText || '').trim();
                        if (dtTxt && dayRe.test(dtTxt)) activeDate = dtTxt;
                        continue;
                    }
                    if (pre) {
                        const ms = parsePreMs(pre);
                        if (ms && ms < (cutoffMs - 3600000)) oldCount += 1;
                    }
                    let text = preEl ? (extractCaptionText(preEl) || (preEl.innerText || '').trim()) : extractCaptionText(node);
                    if (!text) continue;
                    const links = Array.from(node.querySelectorAll('a[href]')).map(a => a.href);

                    let timeHint = '';
                    let authorHint = '';
                    if (!pre) {
                        const rawLines = (node.innerText || '').split(/\\n+/).map(s => s.trim()).filter(Boolean);
                        for (let i = rawLines.length - 1; i >= 0; i--) {
                            const tm = rawLines[i].match(/^(\\d{1,2}:\\d{2}(?:\\s*[AP]M)?)$/i);
                            if (tm) { timeHint = tm[1]; break; }
                        }
                        if (!timeHint) {
                            for (const sp of node.querySelectorAll('span')) {
                                const st = (sp.innerText || '').trim();
                                const tm = st.match(/^(\\d{1,2}:\\d{2}(?:\\s*[AP]M)?)$/i);
                                if (tm) timeHint = tm[1];
                            }
                        }
                        for (const ln of rawLines) {
                            if (text.includes(ln) || noiseHeaderRe.test(ln)) continue;
                            if (/\\+\\d[\\d\\s()-]{6,}/.test(ln)) { authorHint = ln; break; }
                            if (!authorHint && ln.length >= 2 && ln.length <= 45) authorHint = ln;
                        }
                        const hintMs = parseDateHintMs(activeDate, timeHint);
                        if (hintMs && hintMs < (cutoffMs - 3600000)) oldCount += 1;
                    }

                    const keyBase = pre || `${timeHint}|${authorHint}`;
                    const key = keyBase + '||' + text.slice(0, 80);
                    const prev = collected.get(key);
                    if (!prev || text.length > prev.text.length || (!prev.dateHint && activeDate) || (!prev.authorHint && authorHint)) {
                        collected.set(key, {
                            pre,
                            text,
                            links,
                            dateHint: activeDate || (prev ? prev.dateHint : ''),
                            timeHint: timeHint || (prev ? prev.timeHint : ''),
                            authorHint: authorHint || (prev ? prev.authorHint : ''),
                        });
                    }
                } else if (!node.closest('[role="row"]')) {
                    if (node.children.length === 0 || (node.children.length <= 2 && (node.innerText || '').length < 28)) {
                        const txt = (node.innerText || '').trim();
                        if (txt && dayRe.test(txt)) {
                            activeDate = txt;
                        }
                    }
                }
            }
            return oldCount >= 4;
        };

        let stopEarly = await grab();
        let topHits = 0;
        let scrollsUsed = 0;
        let lastHeight = scroller ? scroller.scrollHeight : 0;
        for (let step = 0; step < maxScrolls && scroller; step++) {
            if (stopEarly) break;
            scrollsUsed += 1;
            scroller.scrollTop = Math.max(0, scroller.scrollTop - 950);
            await new Promise(r => setTimeout(r, 400));
            stopEarly = await grab();
            if (scroller.scrollTop === 0) {
                scroller.scrollTop = Math.min(scroller.scrollHeight, 120);
                await new Promise(r => setTimeout(r, 120));
                scroller.scrollTop = 0;
                await new Promise(r => setTimeout(r, 850));
                if (scroller.scrollHeight === lastHeight) {
                    topHits += 1;
                    if (topHits >= 3) break;
                } else {
                    topHits = 0;
                }
            } else {
                topHits = 0;
            }
            lastHeight = scroller.scrollHeight;
        }
        return {items: Array.from(collected.values()), scrollsUsed};
    }
    """
    eval_res = page.evaluate(js_scroll_and_extract, [max_scrolls, cutoff_ms])
    raw_items = eval_res.get("items", []) if isinstance(eval_res, dict) else eval_res
    scrolls_used = int(eval_res.get("scrollsUsed", 0)) if isinstance(eval_res, dict) else 0
    today_str = datetime.now().strftime("%d/%m/%Y")
    parsed = []
    last_author = "Desconhecido"
    last_date = today_str
    for item in raw_items:
        pre = (item.get("pre") or "").strip()
        text = (item.get("text") or "").strip()
        if not text:
            continue
        m = PRE_TEXT_RE.match(pre)
        dt = None
        author = (item.get("authorHint") or "").strip() or "Desconhecido"
        ts_label = ""
        if m:
            t_str, d_str, author = m.group(1), m.group(2), m.group(3).strip()
            dt = parse_wpp_dt(t_str, d_str)
            ts_label = f"{d_str} {t_str}"
            last_author = author
            last_date = d_str
        else:
            t_hint = (item.get("timeHint") or "").strip()
            d_resolved = _resolve_date_hint(item.get("dateHint") or "") or last_date
            if t_hint:
                dt = parse_wpp_dt(t_hint, d_resolved)
                ts_label = f"{d_resolved} {t_hint}"
                if dt and dt > datetime.now() + timedelta(minutes=10):
                    dt = dt - timedelta(days=1)
                    ts_label = dt.strftime("%d/%m/%Y %H:%M")
            if author == "Desconhecido" and last_author != "Desconhecido":
                # Foto em sequência imediata do mesmo remetente herda o autor anterior apenas se texto não trouxer novo contato
                author = last_author
            elif author != "Desconhecido":
                last_author = author
        if dt is not None and dt < cutoff:
            continue
        links = [u for u in (item.get("links") or []) if ALBUM_RE.search(u)]
        for u in ALBUM_RE.findall(text):
            if u not in links:
                links.append(u)
        parsed.append({"dt": dt, "ts_label": ts_label, "author": author, "text": text, "links": links})

    parsed.sort(key=lambda x: x["dt"] or datetime.max)
    # Só agrupa mensagens consecutivas do mesmo autor dentro de 3 min quando a 2ª for complemento
    # (evita grudar rajadas de contas distintas enviadas em sequência por revendedores como o SOARA)
    ld_count_re = re.compile(r"\b\d{1,2}\s*(?:l&?n?d'?s?5?|lnds?|nat\s*5\s*ld)\b", re.I)
    grouped: list[dict] = []
    for msg in parsed:
        if grouped and grouped[-1]["vendedor"].lower() == msg["author"].lower():
            prev_dt = grouped[-1]["_dt"]
            cur_dt = msg["dt"]
            prev_txt = grouped[-1]["texto_completo"]
            cur_txt = msg["text"]
            prev_has_price = bool(PRICE_HINT_RE.search(prev_txt))
            cur_has_price = bool(PRICE_HINT_RE.search(cur_txt))
            prev_has_album = bool(grouped[-1]["links_extras"] or ALBUM_RE.search(prev_txt))
            cur_has_album = bool(msg["links"] or ALBUM_RE.search(cur_txt))
            prev_has_ld = bool(ld_count_re.search(prev_txt))
            cur_has_ld = bool(ld_count_re.search(cur_txt))
            cur_starts_new = bool(NEW_OFFER_START_RE.search(cur_txt))
            both_independent = bool(
                (prev_has_price and (cur_has_price or cur_has_ld or cur_starts_new))
                or (prev_has_album and cur_has_album and (prev_has_ld or cur_has_ld))
                or (prev_has_ld and cur_has_ld)
            )
            if prev_dt and cur_dt and (cur_dt - prev_dt) <= timedelta(minutes=3) and not both_independent:
                grouped[-1]["texto_completo"] += "\n" + cur_txt
                for u in msg["links"]:
                    if u not in grouped[-1]["links_extras"]:
                        grouped[-1]["links_extras"].append(u)
                grouped[-1]["_dt"] = cur_dt
                continue
        grouped.append({
            "origem": f"WhatsApp ({group_name})",
            "vendedor": msg["author"],
            "data_post": msg["ts_label"] or "Recente",
            "texto_completo": msg["text"],
            "links_extras": list(msg["links"]),
            "_dt": msg["dt"],
        })
    for g in grouped:
        g.pop("_dt", None)
    return grouped, scrolls_used


def run_scan(
    profile_dir: Path,
    groups: list[str],
    hours: int,
    out_path: Path,
    max_scrolls: int = 55,
    db_path: Path | None = None,
    incremental: bool = False,
) -> int:
    t_run0 = time.perf_counter()
    now_dt = datetime.now()
    cutoff = now_dt - timedelta(hours=hours)
    effective_scrolls = max_scrolls
    if incremental and db_path and db_path.exists():
        conn = sw_db.get_connection(db_path)
        last_ts_str = sw_db.get_meta(conn, "wpp_last_scan_ts")
        conn.close()
        if last_ts_str:
            try:
                last_dt = datetime.strptime(last_ts_str, "%Y-%m-%d %H:%M:%S")
                gap_hours = max(0.0, (now_dt - last_dt).total_seconds() / 3600.0)
                inc_cutoff = last_dt - timedelta(minutes=45)
                cap_cutoff = now_dt - timedelta(hours=36)
                cutoff = max(inc_cutoff, cap_cutoff)
                if gap_hours <= 3.5:
                    effective_scrolls = min(max_scrolls, 28)
                elif gap_hours <= 12.0:
                    effective_scrolls = min(max_scrolls, 40)
                else:
                    effective_scrolls = max(max_scrolls, 55)
            except ValueError:
                pass

    all_posts: list[dict] = []
    group_metrics: list[dict] = []
    t_boot0 = time.perf_counter()
    with sync_playwright() as pw:
        ctx = launch_context(pw, profile_dir, minimized=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_selector("#pane-side", timeout=45000)
        except PwTimeoutError:
            print("WHATSAPP_AUTH_REQUIRED", file=sys.stderr, flush=True)
            ctx.close()
            return 2

        time.sleep(1.5)
        _dismiss_blocking_dialogs(page)
        t_boot = round(time.perf_counter() - t_boot0, 2)
        for group_name in groups:
            tg0 = time.perf_counter()
            if not _open_group(page, group_name):
                t_open = round(time.perf_counter() - tg0, 2)
                print(f"AVISO: Grupo não encontrado: '{group_name}' ({t_open:.2f}s)", file=sys.stderr, flush=True)
                group_metrics.append({"name": group_name, "status": "not_found", "blocks": 0, "t_open": t_open, "t_extract": 0.0, "t_total": t_open, "scrolls_used": 0})
                continue
            t_open = round(time.perf_counter() - tg0, 2)
            te0 = time.perf_counter()
            msgs, scrolls_used = _extract_group_messages(page, group_name, cutoff, max_scrolls=effective_scrolls)
            t_extract = round(time.perf_counter() - te0, 2)
            t_group = round(time.perf_counter() - tg0, 2)
            group_metrics.append({
                "name": group_name,
                "status": "ok",
                "blocks": len(msgs),
                "t_open": t_open,
                "t_extract": t_extract,
                "t_total": t_group,
                "scrolls_used": scrolls_used,
            })
            print(
                f"Grupo '{group_name}': {len(msgs)} blocos extraídos | "
                f"tempo={t_group:.2f}s (abrir={t_open:.2f}s, ler={t_extract:.2f}s, scrolls={scrolls_used}/{effective_scrolls})",
                flush=True,
            )
            all_posts.extend(msgs)
        ctx.close()

    t_total = round(time.perf_counter() - t_run0, 2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(all_posts, ensure_ascii=False, indent=2), encoding="utf-8")
    if db_path and db_path.exists():
        conn = sw_db.get_connection(db_path)
        now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sw_db.set_meta(conn, "wpp_last_scan_ts", now_s)
        sw_db.set_meta(conn, "wpp_last_timings", json.dumps({
            "ts": now_s,
            "cutoff": cutoff.strftime("%d/%m %H:%M"),
            "max_scrolls": effective_scrolls,
            "t_boot": t_boot,
            "t_total": t_total,
            "groups": group_metrics,
        }, ensure_ascii=False))
        conn.close()
    print(
        f"WHATSAPP_SCAN_OK total_blocos={len(all_posts)} cutoff={cutoff.strftime('%d/%m %H:%M')} "
        f"scrolls={effective_scrolls} t_boot={t_boot:.2f}s t_total={t_total:.2f}s arquivo={out_path}",
        flush=True,
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Coletor WhatsApp Web via Chrome local.")
    parser.add_argument("--profile", default=str(DEFAULT_PROFILE), help="Diretório do perfil Chrome.")
    parser.add_argument("--login", action="store_true", help="Abre Chrome para escanear QR Code.")
    parser.add_argument("--groups", nargs="+", help="Nomes exatos dos grupos autorizados.")
    parser.add_argument("--hours", type=int, default=12, help="Janela de horas para leitura.")
    parser.add_argument("--scrolls", type=int, default=55, help="Máximo de rolagens para cima por grupo.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite para modo incremental.")
    parser.add_argument("--incremental", action="store_true", help="Usa wpp_last_scan_ts como cutoff incremental.")
    parser.add_argument("--output", default=str(DEFAULT_OUT), help="JSON de saída.")
    args = parser.parse_args()

    profile_dir = Path(args.profile)
    if args.login:
        sys.exit(run_login(profile_dir))
    if not args.groups:
        parser.error("Informe --login ou --groups <nome_grupo> ...")
    db_path = Path(args.db) if args.db else None
    sys.exit(
        run_scan(
            profile_dir,
            args.groups,
            args.hours,
            Path(args.output),
            max_scrolls=args.scrolls,
            db_path=db_path,
            incremental=args.incremental,
        )
    )


if __name__ == "__main__":
    main()
