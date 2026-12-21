"""Extrator híbrido via Gemini Flash API (Free Tier + cache SQLite) para posts multi-conta/complexos."""

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import sw_db

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ENV = BASE_DIR / ".env"
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODEL = "gemini-3.5-flash"
FALLBACK_MODELS = (DEFAULT_MODEL, FALLBACK_MODEL, "gemini-flash-lite-latest")

_RAW_URL_RE = re.compile(r"https?://[^\s<>\]\)\"']+", re.I)


def load_gemini_config(env_path: Path | None = None) -> tuple[str, str]:
    """Lê GEMINI_API_KEY e GEMINI_MODEL do ambiente ou .env sem expor credenciais."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    model = os.environ.get("GEMINI_MODEL", "").strip().strip('"').strip("'")
    p = env_path if env_path is not None else DEFAULT_ENV
    if p and p.exists():
        try:
            for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
                s = ln.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                key_name = k.strip()
                val = v.strip().strip('"').strip("'")
                if key_name == "GEMINI_API_KEY" and not api_key:
                    api_key = val
                elif key_name == "GEMINI_MODEL" and not model:
                    model = val
        except OSError:
            pass
    return api_key, (model or DEFAULT_MODEL)


def is_gemini_configured(env_path: Path | None = None) -> bool:
    """Retorna True quando há uma GEMINI_API_KEY válida configurada."""
    key, _ = load_gemini_config(env_path)
    return bool(key)


def _update_ai_stats(
    conn,
    cache_hit: bool = False,
    api_call: bool = False,
    err: str | None = None,
    model: str = "",
) -> None:
    raw = sw_db.get_meta(conn, "ai_parser_stats", "{}")
    try:
        st = json.loads(raw) if raw else {}
    except Exception:
        st = {}
    if not isinstance(st, dict):
        st = {}
    st["total_calls"] = int(st.get("total_calls") or 0) + 1
    if cache_hit:
        st["cache_hits"] = int(st.get("cache_hits") or 0) + 1
    if api_call:
        st["api_calls"] = int(st.get("api_calls") or 0) + 1
    if model:
        st["last_model"] = model
    if err is not None:
        st["last_error"] = str(err)[:160]
    elif api_call:
        st["last_error"] = None
    st["last_ts"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sw_db.set_meta(conn, "ai_parser_stats", json.dumps(st, ensure_ascii=False))


def _post_gemini(prompt: str, api_key: str, model: str, timeout: int = 35) -> tuple[str, str]:
    models_to_try: list[str] = []
    for cand in (model, *FALLBACK_MODELS):
        c = str(cand or "").strip()
        if c and c not in models_to_try:
            models_to_try.append(c)

    last_err = ""
    for m_name in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent"
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.0,
                "maxOutputTokens": 4096,
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            cands = data.get("candidates") or []
            parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
            txt = "".join(str(p.get("text") or "") for p in parts).strip()
            if txt:
                return txt, m_name
            last_err = "empty_response"
        except urllib.error.HTTPError as exc:
            last_err = f"http_{exc.code}"
            if exc.code in (404, 429, 503):
                continue
            raise RuntimeError(last_err) from exc
        except Exception as exc:
            last_err = str(exc)[:120]
            raise RuntimeError(last_err) from exc
    raise RuntimeError(last_err or "gemini_failed")


def _build_prompt(chunk_text: str, ext_links: list[str], region: str, default_currency: str) -> str:
    links_hint = ", ".join(ext_links[:12]) if ext_links else "(nenhum extra)"
    return f"""Você é um parser estrito de anúncios de contas do jogo Summoners War.
Extraia TODAS as contas À VENDA no bloco abaixo (sem omitir nenhuma) como objetos em um array JSON.

REGRAS OBRIGATÓRIAS:
1. Retorne SOMENTE um array JSON `[...]` (retorne `[]` se for apenas pedido de compra/WTB, dúvida de chat, troca pura sem venda, ou anúncio já 100% vendido).
2. Ignore cabeçalhos de preview do WhatsApp ("Álbum compartilhado · Toque para ver!", domínio isolado "photos.app.goo.gl"/"imgur.com") e termos de pagamento/cabeçalho ("FORMAS DE PAGAMENTO", "FIADO", "PARCELADO", "BROKER SERVICES").
3. Pareamento estrito por conta: se houver várias contas, PAREIE CADA CONTA com SEU próprio `album_url`, SEUS próprios LDs (`qtd_lds` e `lds`), SEU preço e SUA velocidade. Em layouts `Conta -> URL -> Preço`, o preço logo abaixo da URL pertence ÀQUELA conta (nunca desloque para a próxima conta).
4. Em preços promocionais ("DE R$ 20.000 POR APENAS R$ 10.000", "De 15.000 por 9.500 + MM"), use SEMPRE o valor promocional final (`10000`, `9500`), nunca o preço antigo riscado. "+ MM" equivale a "+ MID" (`mid_incluso: false`, `moeda: "BRL"`).
5. IGNORE itens já marcados como vendidos ("Conta 1 vendida", "[0] VENDIDA", "[000000] VENDIDA", "SOLD"), mantendo todas as contas disponíveis.
6. `qtd_lds`: número inteiro de Nat5 Light & Dark da conta (NÃO conte pergaminhos/scrolls LD, NÃO conte fusões F2P se o texto não contar, e NÃO conte Nat5 elementais como Leo, Seara, Tiana, Vanessa, Oliver, Camilla, nem Nat4 LD como Deborah/Debora, Leah, Trufa/Truffle, Kinki, Molly, Martina, Amarna, Iris, Tablo, Frigate, Robo Dark/Light em `qtd_lds` ou `lds`). Use `null` se realmente não for possível saber.
7. `lds`: nomes dos LDs encontrados separados por ` + `, ou resumo curto (ex.: `"5 LDs (ver album)"`).
8. `servidor`: exatamente `"Global"`, `"Europa"`, `"Ásia"` ou `"Não informado"`.
9. `moeda`: `"BRL"`, `"USD"`, `"EUR"`, `"MXN"`, `"COP"`, `"CLP"`, `"ARS"` ou `"PEN"` (região da fonte={region}, moeda padrão={default_currency}). Se o vendedor não informou preço, use `preco_brl: null` e `preco_orig: null`.
10. `swift_max`: inteiro entre 180 e 260 se mencionado (ex.: "SPEED 224+" -> 224), senão `null`. Nunca confunda speed com preço.
11. `album_url`: URL exata de álbum (`imgur.com` / `photos.app.goo.gl` / `photos.google.com`) presente no texto ou em Links Extras (`{links_hint}`) pertencente àquela conta; senão `""`. Nunca invente URL.

Campos de cada objeto:
{{
  "servidor": "Global"|"Europa"|"Ásia"|"Não informado",
  "qtd_lds": int|null,
  "lds": str,
  "preco_brl": number|null,
  "moeda": str,
  "preco_orig": number|null,
  "mid_incluso": bool,
  "swift_max": int|null,
  "runas_speed": str,
  "pvp_extras": str,
  "album_url": str
}}

TEXTO DO ANÚNCIO:
\"\"\"
{chunk_text}
\"\"\""""


def _split_ai_chunks(raw_text: str, is_fb: bool = False, max_chars: int = 3200) -> list[str]:
    """Divide textos longos em blocos fechados por conta (nunca corta no meio e nunca trunca em 4000 chars)."""
    text = (raw_text or "").strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    import sw_parser  # import local evita ciclo no boot

    blocks = sw_parser.split_offers(text, is_fb=is_fb)
    if len(blocks) < 2:
        blocks = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    if len(blocks) < 2:
        blocks = [ln for ln in text.splitlines() if ln.strip()]

    # Quebra qualquer bloco individual gigante por fronteira de linha sem descartar conteúdo
    flat_blocks: list[str] = []
    for blk in blocks:
        if len(blk) <= max_chars:
            flat_blocks.append(blk)
            continue
        cur_lines: list[str] = []
        cur_len = 0
        for ln in blk.splitlines():
            add_len = len(ln) + (1 if cur_lines else 0)
            if cur_lines and (cur_len + add_len) > max_chars:
                flat_blocks.append("\n".join(cur_lines))
                cur_lines = [ln]
                cur_len = len(ln)
            else:
                cur_lines.append(ln)
                cur_len += add_len
        if cur_lines:
            flat_blocks.append("\n".join(cur_lines))

    chunks: list[str] = []
    cur_group: list[str] = []
    cur_len = 0
    for blk in flat_blocks:
        add_len = len(blk) + (2 if cur_group else 0)
        if cur_group and (cur_len + add_len) > max_chars:
            chunks.append("\n\n".join(cur_group))
            cur_group = [blk]
            cur_len = len(blk)
        else:
            cur_group.append(blk)
            cur_len += add_len
    if cur_group:
        chunks.append("\n\n".join(cur_group))
    return chunks or [text]


def _norm_srv_label(srv: str) -> str:
    low = sw_db.strip_accents(str(srv or "")).lower()
    if "europ" in low or low == "eu":
        return "Europa"
    if "asia" in low:
        return "Ásia"
    if "global" in low or low in ("gb", "glo"):
        return "Global"
    return "Não informado"


def _validate_ai_items(
    raw_items: list,
    raw_text: str,
    ext_links: list[str],
    region: str,
    default_currency: str,
    fx_rates: dict[str, float],
) -> list[dict]:
    allowed_urls: dict[str, str] = {}
    for u in list(_RAW_URL_RE.findall(raw_text or "")) + list(ext_links or []):
        nu = sw_db.normalize_url(u)
        if nu:
            allowed_urls[nu.lower()] = nu

    is_latam = (region or "").upper() == "LATAM"
    validated: list[dict] = []
    for obj in raw_items:
        if not isinstance(obj, dict):
            continue
        srv = _norm_srv_label(obj.get("servidor") or "")
        qtd = sw_db.to_int(obj.get("qtd_lds"))
        if qtd is not None and not (0 <= qtd <= 40):
            qtd = None
        lds_txt = str(obj.get("lds") or "").strip()[:240]
        if not lds_txt and qtd is not None:
            lds_txt = f"{qtd} LDs (ver album)"
        if not lds_txt:
            continue

        swift_val = sw_db.to_int(obj.get("swift_max"))
        if swift_val is not None and not (180 <= swift_val <= 260):
            swift_val = None
        runas_speed = str(obj.get("runas_speed") or "").strip()[:120]
        if swift_val and not runas_speed:
            runas_speed = f"Swift +{swift_val}"

        # Validação estrita do álbum para zerar alucinação de URL
        raw_album = sw_db.normalize_url(str(obj.get("album_url") or ""))
        valid_album = allowed_urls.get(raw_album.lower(), "") if raw_album else ""

        moeda = str(obj.get("moeda") or default_currency or "BRL").upper().strip()
        p_orig = sw_db.to_num(obj.get("preco_orig"))
        p_brl_raw = sw_db.to_num(obj.get("preco_brl"))

        preco_brl: float | None = None
        obs_preco = ""
        foreign = False
        idioma = "es" if is_latam else "pt"

        if moeda == "BRL":
            cand = p_brl_raw if p_brl_raw is not None else p_orig
            if cand is not None and 15 <= float(cand) <= 100000:
                preco_brl = float(round(cand, 2))
            elif is_latam:
                obs_preco = "[LATAM] A combinar"
            else:
                obs_preco = "A combinar"
            idioma = "pt"
        elif moeda in ("USD", "EUR"):
            val = p_orig if (p_orig is not None and p_orig > 0) else None
            if is_latam and val is not None and 10 <= val <= 5000 and moeda in fx_rates:
                brl = round(val * float(fx_rates[moeda]))
                preco_brl = float(brl)
                sym = "€" if moeda == "EUR" else "US$ "
                obs_preco = f"[LATAM {moeda}] {sym}{int(round(val))} (~R$ {brl})"
                idioma = "es"
            elif is_latam:
                obs_preco = "[LATAM] A combinar"
                idioma = "es"
            else:
                foreign = True
                idioma = "en"
                if val is not None:
                    sym = "€" if moeda == "EUR" else "US$ "
                    obs_preco = f"[DÓLAR / GRINGO] {sym}{int(round(val))}"
                else:
                    obs_preco = "[DÓLAR / GRINGO]"
        elif moeda in fx_rates:
            val = p_orig if (p_orig is not None and p_orig > 0) else None
            if val is not None:
                brl = round(val * float(fx_rates[moeda]))
                if 20 <= brl <= 50000:
                    preco_brl = float(brl)
                    orig_txt = f"{int(round(val)):,}".replace(",", ".")
                    obs_preco = f"[LATAM] {orig_txt} {moeda} (~R$ {brl})"
            if not obs_preco:
                obs_preco = "[LATAM] A combinar"
            idioma = "es"
        else:
            moeda = "BRL"
            cand = p_brl_raw if p_brl_raw is not None else p_orig
            if cand is not None and 15 <= float(cand) <= 100000:
                preco_brl = float(round(cand, 2))
            else:
                obs_preco = "A combinar"

        has_luci = bool(sw_db.LUCIFER_FALLBACK_RE.search(sw_db.strip_accents(lds_txt).lower()))
        if not sw_db.is_eligible_account(qtd, has_luci, None, lds_txt):
            continue
        if qtd is None and preco_brl is None and not valid_album and not foreign:
            continue

        pvp_extras = str(obj.get("pvp_extras") or "").strip()[:160]
        if valid_album and valid_album not in pvp_extras:
            pvp_extras = f"{pvp_extras} | {valid_album}".strip(" |")

        validated.append({
            "servidor": srv,
            "qtd_lds": qtd,
            "lds": lds_txt,
            "preco_brl": preco_brl,
            "mid_incluso": bool(obj.get("mid_incluso")),
            "obs_preco": obs_preco,
            "foreign": foreign,
            "idioma": idioma,
            "moeda": moeda,
            "swift_max": swift_val,
            "runas_speed": runas_speed,
            "pvp_extras": pvp_extras,
            "album_url": valid_album,
        })
    return validated


def _materialize_records(
    templates: list[dict],
    origem: str,
    vendedor: str,
    data_post: str,
    coletado_em: str,
    base_link: str,
) -> list[dict]:
    out: list[dict] = []
    for t in templates:
        album = t.get("album_url") or ""
        pvp = t.get("pvp_extras") or ""
        if album and album not in pvp:
            pvp = f"{pvp} | {album}".strip(" |")
        out.append({
            "origem": origem,
            "data_post": data_post,
            "coletado_em": coletado_em,
            "vendedor": vendedor,
            "servidor": t["servidor"],
            "qtd_lds": t["qtd_lds"],
            "lds": t["lds"],
            "preco_brl": t["preco_brl"],
            "mid_incluso": bool(t.get("mid_incluso")),
            "obs_preco": t.get("obs_preco") or "",
            "idioma": t.get("idioma") or "pt",
            "moeda": t.get("moeda") or "BRL",
            "swift_max": t.get("swift_max"),
            "runas_speed": t.get("runas_speed") or "",
            "pvp_extras": pvp,
            "link_post": base_link or album,
        })
    return out


def extract_offers_with_ai(
    raw_text: str,
    source: str,
    origem: str,
    vendedor: str,
    data_post: str,
    coletado_em: str,
    base_link: str = "",
    ext_links: list[str] | None = None,
    region: str = "BR",
    default_currency: str = "BRL",
    fx_rates: dict[str, float] | None = None,
    db_path: Path | None = None,
    env_path: Path | None = None,
) -> list[dict] | None:
    """Extrai ofertas estruturadas via Gemini Flash em chunks (zero corte em 4000 chars) com cache SQLite v2."""
    api_key, model = load_gemini_config(env_path)
    if not api_key or not raw_text or len(raw_text.strip()) < 10:
        return None

    fx = fx_rates or dict(sw_db.FX_TO_BRL if hasattr(sw_db, "FX_TO_BRL") else {"USD": sw_db.USD_TO_BRL})
    links_list = list(ext_links or [])
    is_fb = source.lower().startswith("f")
    chunks = _split_ai_chunks(raw_text, is_fb=is_fb, max_chars=3200)
    if not chunks:
        return None

    dbp = db_path if db_path is not None else DEFAULT_DB
    use_db = bool(dbp and dbp.parent.exists())

    combined_records: list[dict] = []
    ai_ok_chunks = 0

    for chunk_txt in chunks:
        text_hash = hashlib.sha1(
            f"v2|{source}|{region}|{default_currency}|{chunk_txt}|{'|'.join(links_list[:8])}".encode("utf-8", errors="ignore")
        ).hexdigest()

        cached_tpls: list[dict] | None = None
        if use_db:
            try:
                conn = sw_db.get_connection(dbp)
                try:
                    cached = sw_db.get_ai_cache(conn, text_hash)
                    if cached is not None:
                        _update_ai_stats(conn, cache_hit=True)
                        cached_tpls = cached
                finally:
                    conn.close()
            except Exception:
                pass

        if cached_tpls is not None:
            ai_ok_chunks += 1
            combined_records.extend(_materialize_records(cached_tpls, origem, vendedor, data_post, coletado_em, base_link))
            continue

        prompt = _build_prompt(chunk_txt, links_list, region, default_currency)
        try:
            resp_txt, used_model = _post_gemini(prompt, api_key, model, timeout=35)
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", resp_txt.strip(), flags=re.I | re.S)
            parsed = json.loads(cleaned)
            if not isinstance(parsed, list):
                raise ValueError("gemini_non_list_json")
            templates = _validate_ai_items(parsed, chunk_txt, links_list, region, default_currency, fx)
            if use_db:
                try:
                    conn = sw_db.get_connection(dbp)
                    try:
                        sw_db.set_ai_cache(conn, text_hash, used_model, templates)
                        _update_ai_stats(conn, api_call=True, model=used_model)
                    finally:
                        conn.close()
                except Exception:
                    pass
            ai_ok_chunks += 1
            combined_records.extend(_materialize_records(templates, origem, vendedor, data_post, coletado_em, base_link))
        except Exception as exc:
            if use_db:
                try:
                    conn = sw_db.get_connection(dbp)
                    try:
                        _update_ai_stats(conn, api_call=False, err=str(exc), model=model)
                    finally:
                        conn.close()
                except Exception:
                    pass
            if len(chunks) > 1:
                import sw_parser

                det_chunk, _ = sw_parser.normalize_records_with_quarantine(
                    [{
                        "origem": origem,
                        "vendedor": vendedor,
                        "data_post": data_post,
                        "texto_completo": chunk_txt,
                        "links_extras": links_list,
                        "link_post": base_link,
                        "region": region,
                        "default_currency": default_currency,
                    }],
                    source=source,
                    now_str=coletado_em,
                    use_ai=False,
                )
                combined_records.extend(det_chunk)

    if ai_ok_chunks == 0:
        return None
    return combined_records
