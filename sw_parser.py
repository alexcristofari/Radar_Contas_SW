"""Normalizador e divisor multi-contas (WhatsApp e Facebook) para o Radar SW."""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

# Taxas aproximadas para conversão de moedas LATAM/USD -> BRL (editáveis conforme câmbio)
FX_TO_BRL = {
    "USD": 5.60,
    "EUR": 6.10,
    "MXN": 0.28,
    "COP": 0.00135,
    "CLP": 0.0058,
    "ARS": 0.0050,
    "PEN": 1.50,
}

BUY_ONLY_RE = re.compile(
    r"^[\*\s•_-]*(?:compro|procuro|busco|se\s+busca|wanted|wtb|lf\s+|looking\s+for|comprando\b|"
    r"alguma\s+acc|algu[eé]m\s+(?:com\s+(?:acc|conta)|vendendo)|alguien\s+(?:vende|con\s+cuenta)|"
    r"cade\s|cad[eê]\s|c>\s+|vaga\s+dispon[ií]vel|vendid[ao]|sold\b|conta\s+\d+\s+vendida|\d+\s+fotos$|boa\s+noite|bom\s+dia|algu[eé]m\s+revendedor)",
    re.I,
)
URL_RE = re.compile(r"https?://\S+", re.I)
SALE_SIGNAL_RE = re.compile(
    r"(?:\bvendo\b|\bventa\b|\bvalor\b|\bprecio\b|r\$|\+\s*mid|\blds?\b|\blnds?\b|\bnat\s*5\b|\bglobal\b|\beuropa\b|\basia\b|"
    r"\bswift\b|\bvio\b|\bmxn\b|\bcop\b|\bclp\b|\bars\b|\busd\b|\busdt\b|\bpaypal\b|\bbinance\b|imgur\.com|photos\.app\.goo\.gl|\bconta\b|\bcuenta\b|\bacc\b)",
    re.I,
)
SHORT_QUESTION_NOISE_RE = re.compile(r"^(?:dispon[ií]vel\??|quanto\??|troca\??|ainda\s+tem\??|up\b)$", re.I)
CHAT_NOISE_RE = re.compile(r"(?:algu[eé]m\s+poderia|muito\s+relativo|me\s+indicar|copiar\s+o\s+sistema|boa\s+sorte|parab[eé]ns)", re.I)

LD_LEXICON_RE = re.compile(
    r"\b(?:lucifer|l[uú]cifer|luci|giana|ragdoll|ragdol|nepthys|nephtys|nepth|nepht|nephs|asima|[áa]sima|lora|nicki|nicky|"
    r"tian\s*lang|tinalang|yeonhong|yehong|zerath|maximillian|maximilian|maxmillian|maxi|maxxi|kovarci|velaska|valeska|veronica|ver[ôo]nica|"
    r"giselle|valantis|ongyouki|talisman|talism[aã]|narsha|nasha|wedjat|wedjet|julianne|juliane|juliene|han|zeratu|zaratu|shun|"
    r"sylvia|silvia|kiki|mi\s*ying|miying|beelzebub|belzebu|belzebub|isis|akroma|eleanor|cadiz|oberon|trinity|"
    r"vancliffe|fanclive|eludia|douman|daniel|groa|n1x|ritsu|seimei|pater|patter|gojo|goju|frieren|freiren|tanjiro|tangiro|craig|nyx|laima|"
    r"woonsa|wonsa|celia|c[eé]lia|shan|geldnir|hanwul|hanwull|nigong|manannan|mannanan|thebae|shazam|jessica|jessika|"
    r"j[eé]ssica|dyeus|destiny|jagger|jager|sigrid|light\s*painter|pintor\s*de\s*luz|elena|elenoa|vivachel|vivanchel|vichachel|"
    r"leona|gandalf|gandolf|zenisek|kiara|dorothy|doroty|mortera|craka|cracka|arta|artamiel|fermion|bella|drakar|maya|lydia|"
    r"benedict|xiana|gurkha|rahul|sallah|herteit|hertheit|audrey|noctaris|drakan|euldong|devaraja|devajara|wolyung|wollyung|"
    r"alexandra|pontos|grogen|tetsuya|nobara|nezuko|hwoarang|birgitta|cristina|panda\s*dark|biscoito|actaeon|hilda|aayan|"
    r"liliana|taebaek|lilliana|rick|valdemar|inosuke|itadori|zenitsu|hyllus|sasha|shasha|ella|christine|jaara|besouro|yin\s*yang)\b",
    re.I,
)


import sw_db


def _clean_fb_ui(text: str, vendor: str) -> str:
    body = (text or "").strip()
    if vendor and body.startswith(vendor):
        body = body[len(vendor):].strip()
    skip = {
        "seguir", "ver mais", "ver menos", "ver tradução", "ver original",
        "classifique esta tradução", "autor", "responder", "facebook", "·",
    }
    rel_ts_re = re.compile(
        r"^(?:\d+\s*(?:min|h|d),?\s*h[aá]\s+|(?:segunda|ter[çc]a|quarta|quinta|sexta|s[aá]bado|domingo),\s+\d+\s+de\s+)",
        re.I,
    )
    out = []
    for ln in body.splitlines():
        st = ln.replace("\u034f", "").replace("\u200b", "").strip()
        low = st.lower()
        if low == "ver mais comentários" or low.startswith("comentar como "):
            break
        if not st or low in skip or rel_ts_re.match(st):
            continue
        if len(st) == 1 and st.isalnum():
            continue
        out.append(st)
    return "\n".join(out).strip()


def split_offers(text: str, is_fb: bool = False, vendor: str = "") -> list[str]:
    """Divide listas multi-contas de WhatsApp ou Facebook em ofertas independentes."""
    t = _clean_fb_ui(text, vendor) if is_fb else (text or "").strip()
    if not t:
        return []
    if "CONTAS SUMMONERS WAR: SUMMONADAS" in t:
        if "CONTA G3 PRONTA PRA JOGAR" in t:
            t = t[t.index("CONTA G3 PRONTA PRA JOGAR"):]
        else:
            return []

    # Listas explícitas do Facebook
    if is_fb:
        if "ACC 01." in t and "ACC 02." in t:
            parts = [p.strip() for p in re.split(r"(?=ACC\s+0?\d+\.)", t) if p.strip().startswith("ACC ")]
            if len(parts) > 1:
                return parts
        if re.search(r"(?:^|\n)1°\s*-?", t) and re.search(r"\n2°\s*-?", t):
            parts = [f"GLOBAL {p.strip()}" for p in re.split(r"(?=(?:^|\n)\d°\s*-?)", t) if re.match(r"^\d°", p.strip())]
            if len(parts) > 1:
                return parts
        if "*[1]*" in t and "*[2]*" in t:
            parts = [p.strip() for p in re.split(r"(?=\*\[\d+\]\*)", t) if p.strip().startswith("*[")]
            if len(parts) > 1:
                return parts
        if re.search(r"(?:^|\n)Conta\s+1\s*:", t, re.I) and re.search(r"\nConta\s+2\s*:", t, re.I):
            parts = [p.strip() for p in re.split(r"(?=(?:^|\n)Conta\s+\d+\s*:)", t, flags=re.I) if p.strip().lower().startswith("conta ")]
            if len(parts) > 1:
                return parts
        if re.search(r"\n1\.\s+2LD", t) and re.search(r"\n2\.\s+3LD", t):
            parts = [p.strip() for p in re.split(r"(?=(?:^|\n)\d+\.\s+\dLD)", t) if re.match(r"^\d+\.\s+\dLD", p.strip())]
            if len(parts) > 1:
                return parts
        if "VENDO contas starteds" in t:
            out = [
                f"GLOBAL STARTER {ln.strip()}"
                for ln in t.splitlines()
                if "+" in ln and re.search(r"\d+\s*\+\s*mid", ln, re.I) and "vendid" not in ln.lower()
            ]
            if out:
                return out
        if len(re.findall(r"\bcheap\b", t, re.I)) >= 2:
            parts = [p.strip() for p in re.split(r"(?=\bcheap\b)", t, flags=re.I) if p.strip().lower().startswith("cheap")]
            if len(parts) > 1:
                return parts
        return [t]

    # Listas do WhatsApp: primeiro separa divisores longos ---- ou LISTA N
    stage_parts = re.split(r"-{5,}|\nLISTA\s+\d+\n", t) if ("-----" in t or "\nLISTA " in t) else [t]
    wpp_patterns = [
        r"(?=(?:^|\n)\s*(?:OFERTA\s+\d+\s*-|(?:\d{2}|[01]\d)\s*[-–]))",
        r"(?=(?:^|\n)\s*CONTA\s+\d+\s*:)",
        r"(?=(?:^|\n)\s*\[0*\d+\]\s+)",
        r"(?=(?:^|\n)\s*ACC\s+0?\d+\.)",
        r"(?=(?:^|\n)\s*\*?0?\d\*?\s*(?:GLOBAL|\d+\s*LDs?))",
        r"(?=(?:^|\n)\s*\d\)\s+GLOBAL)",
        r"(?=(?:^|\n)\s*VENDO\s+(?:SUPER|MEGA|DUAL|CONTA\s+INICIAL|GLOBAL|CONTA\s+GLOBAL))",
        r"(?=(?:^|\n)\s*(?:ACC\s+GLOBAL|VENDO\s+ACC\s+GLOBAL|INSANE\s+ACC|INSANE\s+COMBO|ENDGAME\s+INSANA))",
        r"(?=(?:^|\n)\s*GLOBAL\s+\d+\s+LDS?\b)",
        r"(?=(?:^|\n)\s*Vendendo\s+conta\s+Europe|(?=\nConta\s+Europe))",
        r"(?=(?:^|\n)\s*(?:Trinity\+Elenoa|Kovarci\+sylvia|Shazam\+qlin|1ª:|Double LD Starter))",
    ]
    final_parts: list[str] = []
    for sp in stage_parts:
        sp = sp.strip()
        if not sp:
            continue
        matched = False
        for pat in wpp_patterns:
            parts = [p.strip() for p in re.split(pat, sp, flags=re.I) if p.strip()]
            if len(parts) > 1:
                for p in parts:
                    if (
                        re.match(r"^(?:16 NOVAS CONTAS|LISTA|BROKER SERVICES|VENDO CONTAS GB|ACEITO TROCA|Venda ou troca 3 contas|Vendo essas duas|\d{2}\s*$)", p, re.I)
                        and not URL_RE.search(p)
                        and not re.search(r"\d+\s*(?:\+|R\$|USD)", p, re.I)
                    ):
                        continue
                    final_parts.append(p)
                matched = True
                break
        if not matched:
            final_parts.append(sp)
    return final_parts


def _num_br(raw: str, kflag: bool = False) -> float | None:
    s = raw.strip().rstrip(".")
    if not s:
        return None
    if kflag:
        try:
            return float(s.replace(",", ".")) * 1000
        except ValueError:
            return None
    if "," in s and "." in s:
        s = s.replace(".", "").split(",")[0] if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        s = "".join(parts) if (len(parts[-1]) == 3 and len(parts[0]) <= 2) else parts[0]
    elif "." in s:
        parts = s.split(".")
        s = "".join(parts) if len(parts[-1]) == 3 else parts[0]
    try:
        return float(s)
    except ValueError:
        return None


def _load_live_fx() -> dict[str, float]:
    db_path = Path(__file__).resolve().parent / "dados" / "sw_mercado.db"
    if db_path.exists():
        try:
            conn = sw_db.get_connection(db_path)
            rates = sw_db.get_fx_rates(conn)
            conn.close()
            return rates
        except Exception:
            pass
    return dict(FX_TO_BRL)


def parse_price_and_lang(
    chunk: str, region: str = "BR", default_currency: str = "BRL", fx_rates: dict[str, float] | None = None
) -> tuple[float | None, str, bool, str, str]:
    """Retorna (preco_brl, obs_preco, is_foreign, idioma, moeda)."""
    fx = fx_rates or FX_TO_BRL
    low = chunk.lower()
    is_latam = (region or "").upper() == "LATAM"

    # 1. Moedas hispanas explícitas (MXN, COP, CLP, ARS, PEN) -> converte para BRL estimado
    latam_specs = (
        ("MXN", r"(?:\$?\s*([\d.,]+)\s*(k)?\s*(?:mxn|pesos?\s*mex(?:icanos?)?|mx)\b|\bmxn\s*\$?\s*([\d.,]+)\s*(k)?)"),
        ("COP", r"(?:\$?\s*([\d.,]+)\s*(k)?\s*(?:cop|pesos?\s*col(?:ombianos?)?)\b|\bcop\s*\$?\s*([\d.,]+)\s*(k)?)"),
        ("CLP", r"(?:\$?\s*([\d.,]+)\s*(k)?\s*(?:clp|pesos?\s*chil(?:enos?)?)\b|\bclp\s*\$?\s*([\d.,]+)\s*(k)?)"),
        ("ARS", r"(?:\$?\s*([\d.,]+)\s*(k)?\s*(?:ars|pesos?\s*arg(?:entinos?)?)\b|\bars\s*\$?\s*([\d.,]+)\s*(k)?)"),
        ("PEN", r"(?:(?:s/\s*([\d.,]+)\s*(k)?|([\d.,]+)\s*(k)?\s*(?:pen|soles?)\b))"),
    )
    for cur_code, pat in latam_specs:
        m = re.search(pat, chunk, re.I)
        if m:
            raw_num = m.group(1) or (m.group(3) if m.lastindex and m.lastindex >= 3 else "")
            kflag = m.group(2) or (m.group(4) if m.lastindex and m.lastindex >= 4 else "")
            val = _num_br(raw_num or "", kflag=bool(kflag))
            if val is not None and val > 0:
                brl = round(val * fx[cur_code])
                if 20 <= brl <= 50000:
                    orig_txt = f"{int(round(val)):,}".replace(",", ".")
                    return float(brl), f"[LATAM] {orig_txt} {cur_code} (~R$ {brl})", False, "es", cur_code

    # 2. Promoção explícita em R$ (BR)
    promo = re.search(r"(?:por(?:\s+apenas)?)\s*(?:R\$\s*)?([\d.,]+)", chunk, re.I)
    if promo and not is_latam and ("usd" not in low and "$" not in low or "r$" in low):
        val = _num_br(promo.group(1))
        if val is not None and 15 <= val <= 100000:
            return val, f"Promo (R$ {int(val)})", False, "pt", "BRL"

    # 3. EUR / USD / USDT / Dólares
    has_eur = "€" in chunk or bool(re.search(r"\b\d[\d.,]*\s*eur\b", low))
    has_usd = bool(
        re.search(r"(?:us\$\s*\d+|\$\s*\d+|\d+\s*(?:u\.?s\.?d\.?t?|us\b|\$us|\$|d[oó]lares?)|cheap\s+\d)", chunk, re.I)
    ) and ("r$" not in low)
    if has_eur and "r$" not in low:
        m = re.search(r"€\s*(\d[\d.,]*)|(\d[\d.,]*)\s*eur\b", chunk, re.I)
        val_txt = (m.group(1) or m.group(2)) if m else ""
        val = _num_br(val_txt) if val_txt else None
        if is_latam and val and 10 <= val <= 5000:
            brl = round(val * fx["EUR"])
            return float(brl), f"[LATAM EUR] €{int(round(val))} (~R$ {brl})", False, "es", "EUR"
        return None, f"[DÓLAR / GRINGO] €{val_txt}".strip(), True, "en", "EUR"
    if has_usd:
        m = (
            re.search(r"(\d[\d.,]*)\s*(k)?\s*(?:u\.?s\.?d\.?t?|us\b|\$us|\$|d[oó]lares?)", chunk, re.I)
            or re.search(r"(?:us)?\$\s*(\d[\d.,]*)\s*(k)?", chunk, re.I)
            or re.search(r"cheap\s+(\d[\d.,]*)", chunk, re.I)
        )
        val_txt = m.group(1) if m else ""
        kflag = m.group(2) if (m and m.lastindex and m.lastindex >= 2) else None
        val = _num_br(val_txt, kflag=bool(kflag)) if val_txt else None
        if is_latam and val and 10 <= val <= 5000:
            brl = round(val * fx["USD"])
            return float(brl), f"[LATAM USD] US$ {int(round(val))} (~R$ {brl})", False, "es", "USD"
        return None, f"[DÓLAR / GRINGO] US$ {val_txt}".strip(), True, "en", "USD"

    # 4. Post em grupo LATAM com preço em moeda local implícita (ex: "precio 1200" em grupo MXN)
    if is_latam and "r$" not in low:
        m_es = re.search(r"(?:precio|valor|venta|pido|en)\s*:?\s*\$?\s*([\d.,]+)\s*(k)?", chunk, re.I)
        if m_es:
            val = _num_br(m_es.group(1), kflag=bool(m_es.group(2)))
            cur = default_currency if default_currency in fx else "USD"
            if val is not None and val > 0:
                brl = round(val * fx[cur])
                if 20 <= brl <= 50000:
                    orig_txt = f"{int(round(val)):,}".replace(",", ".")
                    return float(brl), f"[LATAM] {orig_txt} {cur} (~R$ {brl})", False, "es", cur
        return None, "[LATAM] A combinar", False, "es", default_currency or "USD"

    has_br = bool(re.search(r"(?:\br\$|\bbrl\b|\+\s*mid\b|\bmid\s+incluso\b|\breais\b)", low))
    is_non_pt = (
        any(k in low for k in ("rune ngon", "best offer", "ib price", "pm interested", "dm me", "message me", "sell only", "fast sell", "installment payment"))
        and not has_br
    )
    if is_non_pt:
        return None, "[DÓLAR / GRINGO]", True, "en", "USD"

    price_pats = (
        r"(?:R\$|BRL)\s*:?\s*\*?\s*([\d.,]+)\s*(k)?",
        r"([\d.,]+)\s*(k)?\s*(?:R\$|(?:BRL|reais)\b)",
        r"(?:VALOR|PRE[ÇC]O|VENDA|PEDINDO|INVESTIMENTO|APENAS)\s*:?\s*(?:DE\s*[\d.,]+\s*POR\s*)?([\d.,]+)\s*(k)?",
        r"(?:FA[ÇC]O|PASSO(?:\s+POR)?|PE[ÇC]O|NO\s+PIX(?:\s+POR)?|PIX|LEVA\s+POR|SAINDO\s+POR)\s*:?\s*(?:R\$\s*)?([\d.,]+)\s*(k)?",
        r"([\d.,]+)\s*(k)?\s*(?:no\s+)?pix\b",
        r"([\d.,]+)\s*(k)?\s*(?:\+|,|mais)\s*(?:MID|MM)\b",
        r"(?:^|\n)\s*([\d.,]+)\s*(k)?\s*$",
    )
    for pat in price_pats:
        m = re.search(pat, chunk, re.I | re.M)
        if m:
            raw = m.group(1)
            kflag = m.group(2) if (m.lastindex and m.lastindex >= 2) else None
            val = _num_br(raw, kflag=bool(kflag))
            if val is not None and 15 <= val <= 100000:
                return val, "", False, "pt", "BRL"
    return None, "A combinar", False, "pt", "BRL"


def parse_server(chunk: str) -> str:
    low = chunk.lower()
    if re.search(r"\b(?:europ[aeu]|euro|server\s*eu)\b", low):
        return "Europa"
    if re.search(r"\b(?:[áa]sia|asia)\b", low):
        return "Ásia"
    if re.search(r"\b(?:global|gb|glo)\b", low):
        return "Global"
    return "Não informado"


def parse_qtd_lds(chunk: str) -> int | None:
    for idx, pat in enumerate((
        r"(?:\+\s*)?(\d{1,2})\s*(?:NATURAIS\s+L&?N?DS?|NAT\s*5?\s*L&?N?D'?S?5?|LD\s*NAT\s*5|L&?N?D'?S?5?|LNDS?|DLs?|DL)\b",
        r"\*\s*0?(\d{1,2})\s+Nat5\s+L&?N?D",
        r"Monstros\s+L&?N?D\s*\((\d{1,2})\)",
    )):
        for m in re.finditer(pat, chunk, re.I):
            if idx == 0:
                line_start = chunk.rfind("\n", 0, m.start()) + 1
                before_on_line = chunk[line_start:m.start()]
                if (m.group(0).lstrip().startswith("+") or re.search(r"\+\s*$", before_on_line)) and LD_LEXICON_RE.search(before_on_line):
                    # Evita confundir soma parcial (ex: "Velaska + Lucifer + 4 LDs") com total de LDs
                    continue
            v = int(m.group(1))
            if 0 <= v <= 40:
                return v
    low = chunk.lower()
    if "nove naturais lds" in low or re.search(r"\bnove\s+l&?n?ds?\b", low):
        return 9
    if "oito naturais lds" in low or re.search(r"\boito\s+l&?n?ds?\b", low):
        return 8
    if re.search(r"\bsete\s+l&?n?ds?\b", low):
        return 7
    if re.search(r"\bseis\s+l&?n?ds?\b", low):
        return 6
    if re.search(r"\bcinco\s+l&?n?ds?\b", low):
        return 5
    if "sem nat ld" in low or "sem ld" in low:
        return 0
    if "quad ld" in low or "quadra ld" in low:
        return 4
    if "triple ld" in low or "triplo ld" in low:
        return 3
    if re.search(r"\b(?:dual|double)\s+l&?n?d\b", low) or "2 ld cada" in low or "dupla de ld5" in low:
        return 2
    return None


def parse_swift(chunk: str) -> tuple[int | None, str]:
    speeds = [
        int(x)
        for x in re.findall(
            r"(?:swi?ft(?:\s*/?\s*will)?|max\s*(?:speed|spd)|top\s*speed|speed\s*max|set\s+mais\s+r[aá]pido)\s*(?:broken|mais\s*r[aá]pid[oa]|m[aá]ximo)?\s*[:=]?\s*\(?\s*\+?\s*(\d{3})",
            chunk,
            re.I,
        )
    ]
    swift_max = max([s for s in speeds if 180 <= s <= 260], default=None)
    vio = re.findall(r"vio(?:lent)?(?:\s*/?\s*will)?[^\n]{0,20}?(\d{3})", chunk, re.I)
    parts = []
    if swift_max:
        parts.append(f"Swift +{swift_max}")
    if vio:
        parts.append(f"Vio +{vio[0]}")
    return swift_max, " | ".join(parts)


def extract_lds(chunk: str, qtd_lds: int | None) -> str:
    lines = [URL_RE.sub("", ln).strip(" •*-[]") for ln in chunk.splitlines()]
    picked = []
    for ln in lines:
        if not ln:
            continue
        low = ln.lower()
        if any(k in low for k in ("valor", "r$", "swift", "vio", "despair", "desp ", "pergaminho", "cristal", "mana", "devilmon", "troco por")) and not LD_LEXICON_RE.search(low):
            continue
        if LD_LEXICON_RE.search(low):
            picked.append(ln)
    if picked:
        return " + ".join(picked)[:240]
    return f"{qtd_lds} LDs (ver album)" if qtd_lds is not None else URL_RE.sub("", chunk.splitlines()[0]).strip()[:120]


def normalize_records_with_quarantine(
    raw_items: list[dict], source: str, now_str: str | None = None
) -> tuple[list[dict], list[dict]]:
    """Converte blocos brutos em contas normalizadas e envia potenciais vendas sem estrutura à quarentena."""
    coletado_em = now_str or datetime.now().strftime("%d/%m/%Y %H:%M")
    fx_rates = _load_live_fx()
    is_fb = source.lower().startswith("f")
    out: list[dict] = []
    quarantined: list[dict] = []

    for item in raw_items:
        vendedor = (item.get("vendedor") or "").strip()
        data_post = (item.get("data_post") or "").strip()
        if not is_fb and (vendedor.lower() == "desconhecido" or data_post == "Recente"):
            # Bloco de WhatsApp sem timestamp/autor válido costuma ser resquício fragmentado
            if data_post == "Recente" and vendedor.lower() == "desconhecido":
                continue
        text = (item.get("texto_completo") or item.get("text") or "").strip()
        if not text:
            continue
        first_line = text.splitlines()[0].strip()
        if BUY_ONLY_RE.match(first_line) or BUY_ONLY_RE.match(text):
            continue
        ext_links = item.get("links_extras") or item.get("external_links") or []
        base_link = (item.get("link_post") or "").strip()
        origem = item.get("origem") or ("Facebook" if is_fb else "WhatsApp")
        region = str(item.get("region") or ("LATAM" if "latam" in origem.lower() else "BR")).upper()
        def_cur = str(item.get("default_currency") or ("BRL" if region == "BR" else "USD")).upper()

        for ch in split_offers(text, is_fb=is_fb, vendor=vendedor):
            low = ch.lower().strip()
            if not low or len(low) < 12 or BUY_ONLY_RE.match(low) or "algum revendedor" in low:
                continue
            if re.match(r"^(?:troco|trocando|cambio|intercambio)\b", low) and not re.search(
                r"(?:vendo|venta|valor|precio|r\$|\+\s*mid|\bpix\b|\bpasso\b|\bfa[cç]o\b|\breais\b|\bmxn\b|\bcop\b|\bclp\b|\bars\b|\busd\b|aceito\s+ofertas?\s+pra\s+venda)",
                low,
            ):
                continue

            urls = URL_RE.findall(ch)
            album = next((u for u in urls if "imgur.com" in u.lower() or "photos." in u.lower()), "")
            if not album and ext_links:
                album = next((u for u in ext_links if "imgur.com" in u.lower() or "photos." in u.lower()), "")
                if not album and len(ext_links) == 1:
                    album = ext_links[0]

            preco_brl, obs, foreign, idioma, moeda = parse_price_and_lang(ch, region=region, default_currency=def_cur, fx_rates=fx_rates)
            qtd_lds = parse_qtd_lds(ch)
            lds_text = extract_lds(ch, qtd_lds)
            has_open_plus = bool(
                re.search(r"(?:\+\s*friends?|\band\s+friends?|\be\s+companhia|\be\s+amigos|\+\s*etc\b|\+\s*(?:\d+\s+)?l&?n?ds?\b)", ch, re.I)
            )
            if qtd_lds is None and not has_open_plus:
                clean_lds = re.split(r"(?:r\$|\+\s*mid|\bj1\b)", lds_text, flags=re.I)[0]
                if len(clean_lds) <= 95 and any(sep in clean_lds for sep in (",", "+", "/")):
                    m_plus = [x.strip() for x in re.split(r"\s*(?:[+,/]|\be\b)\s*", clean_lds) if x.strip() and "ver album" not in x.lower()]
                    if 1 <= len(m_plus) <= 16 and LD_LEXICON_RE.search(clean_lds):
                        qtd_lds = len(m_plus)
                elif LD_LEXICON_RE.search(ch) and re.search(r"\bl&?n?d\b", low):
                    # Contagem simples por menção explícita de 1 LD (ex: "Ld giana", "ld besouro dark")
                    matches = set(m.group(0).lower() for m in LD_LEXICON_RE.finditer(clean_lds))
                    if len(matches) == 1:
                        qtd_lds = 1

            # Regra do usuário: desconsiderar 0/1 LD e 2 LDs sem Lúcifer
            has_luci = bool(sw_db.LUCIFER_FALLBACK_RE.search(sw_db.strip_accents(ch).lower()))
            if not sw_db.is_eligible_account(qtd_lds, has_luci, None, ch):
                continue

            if qtd_lds is None and preco_brl is None and not album and not foreign:
                stripped = ch.strip()
                if (
                    len(stripped) >= 25
                    and not SHORT_QUESTION_NOISE_RE.match(stripped)
                    and not CHAT_NOISE_RE.search(stripped)
                    and (SALE_SIGNAL_RE.search(ch) or LD_LEXICON_RE.search(ch))
                ):
                    quarantined.append({
                        "origem": origem,
                        "vendedor": vendedor,
                        "data_post": data_post,
                        "coletado_em": coletado_em,
                        "texto_bruto": stripped[:900],
                        "link_post": base_link,
                        "motivo": "sem_preco_e_qtd_ld",
                    })
                continue

            swift_max, runas_spd = parse_swift(ch)
            pvp_parts = [m.group(0) for m in re.finditer(r"\b(?:G[123]|J[123]|C[123]|P[123])\s*(?:RTA|ARENA|SIEGE|GVG)?\b", ch, re.I)]
            pvp_str = " | ".join(dict.fromkeys(p.strip() for p in pvp_parts[:4]))
            if album:
                pvp_str = f"{pvp_str} | {album}".strip(" |")

            out.append({
                "origem": origem,
                "data_post": data_post,
                "coletado_em": coletado_em,
                "vendedor": vendedor,
                "servidor": parse_server(ch),
                "qtd_lds": qtd_lds,
                "lds": lds_text,
                "preco_brl": preco_brl,
                "mid_incluso": bool(re.search(r"mid\s+incluso", low)),
                "obs_preco": obs,
                "idioma": idioma,
                "moeda": moeda,
                "swift_max": swift_max,
                "runas_speed": runas_spd,
                "pvp_extras": pvp_str,
                "link_post": base_link or album,
            })
    return out, quarantined


def normalize_records(raw_items: list[dict], source: str, now_str: str | None = None) -> list[dict]:
    """Converte blocos brutos (WhatsApp ou Facebook) em lista normalizada para sw_fb_excel.py."""
    res, _ = normalize_records_with_quarantine(raw_items, source=source, now_str=now_str)
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="Normaliza e separa listas multi-contas (WhatsApp/Facebook).")
    parser.add_argument("--input", required=True, help="JSON bruto coletado.")
    parser.add_argument("--source", required=True, choices=["whatsapp", "facebook"], help="Origem dos dados.")
    parser.add_argument("--output", required=True, help="JSON normalizado de saída.")
    parser.add_argument("--quarantine-output", help="JSON opcional para itens em quarentena.")
    args = parser.parse_args()

    payload = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    raw_items = payload.get("posts", []) if isinstance(payload, dict) else payload
    if not isinstance(raw_items, list):
        raise ValueError("JSON de entrada inválido.")
    res, quarantined = normalize_records_with_quarantine(raw_items, source=args.source)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.quarantine_output:
        q_path = Path(args.quarantine_output)
        q_path.parent.mkdir(parents=True, exist_ok=True)
        q_path.write_text(json.dumps(quarantined, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"NORMALIZE_OK source={args.source} in={len(raw_items)} total={len(res)} quarentena={len(quarantined)} arquivo={out_path}")


if __name__ == "__main__":
    main()
