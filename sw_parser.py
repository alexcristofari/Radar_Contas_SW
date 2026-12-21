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
    r"^[\*\s•_-]*(?:compro|combro\b|como\s+acc\b|procuro|busco|se\s+busca|wanted|wtb|lf\s+|looking\s+for|comprando\b|"
    r"galera\s+estou\s+procurando|estou\s+procurando\s+conta|"
    r"alguma\s+acc|algu[eé]m\s+(?:com\s+(?:acc|conta)|vendendo)|alguien\s+(?:vende|con\s+cuenta|que\s+tenga\s+(?:una\s+)?cuenta)|"
    r"cade\s|cad[eê]\s|c>\s+|vaga\s+dispon[ií]vel|algu[eé]m\s+revendedor)",
    re.I,
)
SOLD_CHUNK_RE = re.compile(
    r"^[\*\s•_-]*(?:\[0*\d+\]\s*|#?\d{1,2}\s*[\)\.\-–—:]\s*|(?:conta|cuenta|acc|oferta)\s*#?\s*\d+\s*[\.\-–—:]\s*)?"
    r"(?:vendid[ao]s?\b|sold\b|\d+\s+fotos$)",
    re.I,
)
GREETING_LINE_RE = re.compile(
    r"^(?:[\*\s•_-]*(?:bom\s+dia|boa\s+tarde|boa\s+noite|ol[aá]|oi|salve|fala\s+(?:galera|pessoal)|hola|buenas)[^\n]{0,40})$",
    re.I,
)
GREETING_PREFIX_RE = re.compile(
    r"^[\*\s•_-]*(?:bom\s+dia|boa\s+tarde|boa\s+noite|ol[aá]|oi|salve|fala\s+(?:galera|pessoal)|hola|buenas)"
    r"(?:\s+(?:galera|pessoal|rapaziada|amigos|povo|gente|a\s+todos))?[\s,!.:;\-–—]*",
    re.I,
)
URL_RE = re.compile(r"https?://\S+", re.I)
SALE_SIGNAL_RE = re.compile(
    r"(?:\bvendo\b|\bvenda\b|\bsell\b|\bwts\b|\bdesapeg[ao]\b|\bventa\b|\bvalor\b|\bprecio\b|r\$|\+\s*mid|\blds?\b|\blnds?\b|\bnat\s*5\b|\bglobal\b|\beuropa\b|\basia\b|"
    r"\bswift\b|\bvio\b|\bmxn\b|\bcop\b|\bclp\b|\bars\b|\busd\b|\busdt\b|\bpaypal\b|\bbinance\b|imgur\.com|photos\.app\.goo\.gl|\bconta\b|\bcuenta\b|\bacc\b)",
    re.I,
)
SHORT_QUESTION_NOISE_RE = re.compile(r"^(?:dispon[ií]vel\??|quanto\??|troca\??|ainda\s+tem\??|up\b)$", re.I)
CHAT_NOISE_RE = re.compile(r"(?:algu[eé]m\s+poderia|muito\s+relativo|me\s+indicar|copiar\s+o\s+sistema|boa\s+sorte|parab[eé]ns)", re.I)

LD_LEXICON_RE = re.compile(
    r"\b(?:lucifer|l[uú]cifer|luci|giana|ragdoll|ragdol|nepthys|nephtys|nepth|nepht|nephs|asima|[áa]sima|lora|nicki|nicky|"
    r"tian\s*lang|tinalang|yeonhong|yehong|zerath|maximillian|maximilian|maxmillian|maxi|maxxi|kovarci|velaska|valeska|veronica|ver[ôo]nica|"
    r"giselle|valantis|ongyouki|talisman|talism[aã]|narsha|nasha|wedjat|wedjet|julianne|juliane|juliene|han|zeratu|zaratu|shun|"
    r"sylvia|silvia|kiki|mi\s*ying|miying|beelzebub|belzebu|belzebub|beelz|isis|akroma|eleanor|cadiz|oberon|trinity|"
    r"vancliffe|fanclive|eludia|douman|daniel|groa|n1x|ritsu|seimei|pater|patter|gojo|goju|frieren|freiren|tanjiro|tangiro|craig|nyx|laima|"
    r"woonsa|wonsa|celia|c[eé]lia|shan|geldnir|hanwul|hanwull|nigong|manannan|mannanan|thebae|shazam|jessica|jessika|"
    r"j[eé]ssica|dyeus|destiny|jagger|jager|sigrid|light\s*painter|pintor\s*de\s*luz|elena|elenoa|vivachel|vivanchel|vichachel|"
    r"leona|gandalf|gandolf|zenisek|kiara|dorothy|doroty|mortera|craka|cracka|arta|artamiel|fermion|bella|drakar|maya|lydia|"
    r"benedict|xiana|gurkha|rahul|sallah|herteit|hertheit|audrey|noctaris|drakan|euldong|devaraja|devajara|wolyung|wollyung|"
    r"alexandra|pontos|grogen|tetsuya|nobara|nezuko|hwoarang|birgitta|cristina|panda\s*dark|biscoito|actaeon|hilda|aayan|"
    r"liliana|taebaek|lilliana|rick|valdemar|inosuke|itadori|zenitsu|hyllus|sasha|shasha|ella|christine|jaara|besouro|yin\s*yang|"
    r"aragorn|legolas|frodo|sauron|gollum|fern|stark|jin|nina|paul|eivor|ezio|bayek|kassandra|altair|triss|geralt|ciri|yennefer|"
    r"megumi|yuji|sukuna|ryu|bison|chun\s*li|son\s*(?:zhang|shang)\s*lao|qitian\s*dasheng|jackson|ariana|berghild|ashour|"
    r"dark\s*hacker|light\s*hacker|hacker\s*(?:light|dark)|devil\s*maiden|puppet(?:eer)?)\b",
    re.I,
)


import sw_ai_parser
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


# Detectores de âncoras para divisão universal de listas multi-contas
SCROLL_RESOURCE_RE = re.compile(
    r"\b(?:pergaminhos?|scrolls?|sumonad[ao]s?|invocar|invoca[çc][ãa]o|invoca[çc][õo]es?|summon|p/?\s*summon|lend[áa]rios?|all\s*attribute|mystical|\bms\b|\bswc\b)\b",
    re.I,
)
PRICE_ANCHOR_RE = re.compile(
    r"(?:r\$\s*\d|\d[\d.,]*\s*(?:k\s*)?(?:r\$|reais|brl|usd|usdt|mxn|cop|clp|ars|pen|\$)\b|"
    r"(?:valor|pre[çc]o|precio|fa[çc]o|passo|pix|por)\s*:?\s*(?:r\$\s*)?\d|\d[\d.,]*\s*(?:no\s+)?pix\b|"
    r"\d[\d.,]*\s*k?\s*\+\s*(?:mid|mm)\b|\$\s*\d)",
    re.I,
)
ALBUM_ANCHOR_RE = re.compile(r"https?://(?:(?:www\.)?imgur\.com/|photos\.app\.goo\.gl/|photos\.google\.com/)", re.I)
LD_COUNT_ANCHOR_RE = re.compile(
    r"\b\d{1,2}\s*(?:naturais\s+l&?n?ds?|nat\s*5?\s*l&?n?d'?s?5?|ld\s*nat\s*5|l&?n?d'?s?5?|lnds?)\b|"
    r"\b(?:dual|double|triple|triplo|quad|quadra)\s+l&?n?d\b",
    re.I,
)
OFFER_HEAD_RE = re.compile(
    r"^\s*(?:[\*\•\-_🔥👑💎⚡📌➡️🚨⭐]+\s*)?(?:vendo\b|venta\b|acc\b|conta\b|cuenta\b|global\b|europ[ae]\b|asia\b|[áa]sia\b|"
    r"starter\b|mid\s*game\b|end\s*game\b|insane\b|\d{1,2}\s*(?:l&?n?d'?s?5?|lnds?|nat\s*5\s*ld)\b)",
    re.I,
)
EMOJI_NUM_SPLIT_RE = re.compile(r"(?=(?:^|\n)\s*[1-9]\ufe0f?\u20e3)")
DIVIDER_SPLIT_RE = re.compile(r"(?:^|\n)\s*(?:[-=_*─━]{3,}|LISTA\s+\d+)\s*(?:\n|$)", re.I)
BARE_PREVIEW_DOMAIN_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:photos\.app\.goo\.gl|photos\.google\.com|imgur\.com)/?$",
    re.I,
)
PREVIEW_CUE_RE = re.compile(
    r"(?:álbum\s+compartilhado|album\s+compartilhado|shared\s+album|toque\s+para\s+ver|tap\s+to\s+view|"
    r"discover\s+the\s+magic\s+of\s+the\s+internet\s+at\s+imgur)",
    re.I,
)
HEADER_NOISE_RE = re.compile(
    r"(?:formas?\s+de\s+pagamento|fiado\s+com\s+o\s+mid|parcelado\s+cart[ãa]o|sem\s+juros|"
    r"desconto\s+no\s+valor|broker\s+services|nova\s+lista\s+de\s+acc|todas\s+aceitam\s+parcelamento|"
    r"analiso\s+propostas\s+de\s+parcelamento|condi[çc][õo]es\s+no\s+privado)",
    re.I,
)


def _line_has_ld_count(line: str) -> bool:
    if SCROLL_RESOURCE_RE.search(line):
        return False
    return bool(LD_COUNT_ANCHOR_RE.search(line))


def _line_has_price(line: str) -> bool:
    if HEADER_NOISE_RE.search(line):
        return False
    if PRICE_ANCHOR_RE.search(line):
        return True
    if (_line_has_ld_count(line) or LD_LEXICON_RE.search(line)) and not re.search(
        r"\b(?:cristal|mana|scroll|pergaminho|ms\b|swift|vio|despair|spd|speed|dias|days|6\*|toa|100f)\b", line, re.I
    ):
        s = URL_RE.sub("", line).strip()
        m = re.search(r"(?:[-–:=|]\s*|\s+)([\d.,]+)\s*(k)?\s*[\.\!\)]*$", s, re.I)
        if m:
            val = _num_br(m.group(1), kflag=bool(m.group(2)))
            if val is not None and 80 <= val <= 15000:
                return True
    return False


def _line_has_album(line: str) -> bool:
    return bool(ALBUM_ANCHOR_RE.search(line))


def _block_is_offer_like(block: str) -> bool:
    if len(block.strip()) < 12:
        return False
    return bool(
        LD_LEXICON_RE.search(block)
        or _line_has_ld_count(block)
        or _line_has_price(block)
        or _line_has_album(block)
    )


def _split_by_explicit_numbering(t: str) -> list[str]:
    """Camada 1A: marcadores numerados explícitos (CONTA 1, 01 —, [00], #1, 1), emojis numerados)."""
    if len(re.findall(r"(?:^|\n)\s*[1-9]\ufe0f?\u20e3", t)) >= 2:
        parts = [p.strip() for p in EMOJI_NUM_SPLIT_RE.split(t) if p.strip()]
        valid = [p for p in parts if _block_is_offer_like(p) and not SOLD_CHUNK_RE.match(p.lower().strip())]
        if len(valid) >= 2:
            return valid

    numbered_pats = [
        r"(?=(?:^|\n)\s*(?:OFERTA|CONTA|CUENTA|ACC)\s*#?\s*0?\d+\s*[\.\-–—:\)]?)",
        r"(?=(?:^|\n)\s*\*\[\d+\]\*)",
        r"(?=(?:^|\n)\s*\[0*\d+\]\s+)",
        r"(?=(?:^|\n)\s*#\s*\d{1,2}\b)",
        r"(?=(?:^|\n)\s*\d{1,2}\s*[°ºª]\s*[-–—:.]?)",
        r"(?=(?:^|\n)\s*(?:0?[1-9]|[1-9]\d)\s*[\)\-–—]\s+(?!nat\s*5\b|pergaminh|scroll|cristal|mana|devilmon|reap))",
        r"(?=(?:^|\n)\s*\*?0?[1-9]\*?\s+(?:GLOBAL|EUROP[AE]|ASIA|\d{1,2}\s*L&?N?Ds?))",
    ]
    for pat in numbered_pats:
        parts = [p.strip() for p in re.split(pat, t, flags=re.I) if p.strip()]
        if len(parts) >= 2:
            valid = []
            for idx, p in enumerate(parts):
                p_low = p.lower().strip()
                if SOLD_CHUNK_RE.match(p_low):
                    continue
                if idx == 0 and (
                    (not _line_has_album(p) and not _line_has_ld_count(p) and not LD_LEXICON_RE.search(p))
                    or (HEADER_NOISE_RE.search(p) and not _line_has_album(p) and not LD_LEXICON_RE.search(p))
                ):
                    continue
                if _block_is_offer_like(p):
                    valid.append(p)
            if len(valid) >= 2:
                return valid
    return [t]


def _split_by_repeated_markers(t: str) -> list[str]:
    """Camada 1B: cabeçalhos repetidos sem numeração (VENDO GLOBAL, GLOBAL N LDS, emojis de bloco)."""
    header_pats = [
        r"(?=(?:^|\n)\s*VENDO\s+(?:SUPER|MEGA|DUAL|CONTA\s+INICIAL|GLOBAL|CONTA\s+GLOBAL|ACC\s+GLOBAL))",
        r"(?=(?:^|\n)\s*(?:ACC\s+GLOBAL|VENDO\s+ACC\s+GLOBAL|INSANE\s+ACC|INSANE\s+COMBO|ENDGAME\s+INSANA))",
        r"(?=(?:^|\n)\s*(?:GLOBAL|EUROP[AE]|[ÁA]SIA)\s+\d{1,2}\s+L&?N?DS?\b)",
        r"(?=(?:^|\n)\s*(?:🔥|👑|💎|⚡|📌|➡️|🚨)\s*(?:GLOBAL|EUROP[AE]|CONTA|ACC|VENDO|\d{1,2}\s*L&?N?Ds?))",
    ]
    for pat in header_pats:
        parts = [p.strip() for p in re.split(pat, t, flags=re.I) if p.strip()]
        if len(parts) >= 2:
            valid = []
            for idx, p in enumerate(parts):
                p_low = p.lower().strip()
                if SOLD_CHUNK_RE.match(p_low):
                    continue
                if idx == 0 and (
                    (not _line_has_album(p) and not _line_has_ld_count(p) and not LD_LEXICON_RE.search(p))
                    or (HEADER_NOISE_RE.search(p) and not _line_has_album(p) and not LD_LEXICON_RE.search(p))
                ):
                    continue
                if _block_is_offer_like(p):
                    valid.append(p)
            if len(valid) >= 2:
                return valid
    return [t]


def _split_by_state_machine(t: str) -> list[str]:
    """Camada 2: divisor universal por máquina de estados (âncoras repetidas de LD/Preço/Álbum)."""
    lines = t.splitlines()
    n_prices = sum(1 for ln in lines if _line_has_price(ln))
    n_albums = len(ALBUM_ANCHOR_RE.findall(t))
    n_ld_cnt = sum(1 for ln in lines if _line_has_ld_count(ln))
    if n_prices < 2 and n_albums < 2 and n_ld_cnt < 2:
        return [t]

    # Detecta servidor global compartilhado no cabeçalho (ex: "CONTAS GLOBAL À VENDA:")
    shared_srv = ""
    for ln in lines[:2]:
        s_low = ln.lower()
        if not _line_has_price(ln) and not LD_LEXICON_RE.search(ln):
            if "global" in s_low:
                shared_srv = "Global"
            elif "europ" in s_low:
                shared_srv = "Europa"

    blocks: list[list[str]] = []
    cur: list[str] = []
    has_ld = False
    has_ld_cnt = False
    has_price = False
    has_album = False
    saw_blank = False

    def flush() -> None:
        nonlocal cur, has_ld, has_ld_cnt, has_price, has_album
        if cur:
            blocks.append(cur)
        cur = []
        has_ld = has_ld_cnt = has_price = has_album = False

    for raw_ln in lines:
        ln = raw_ln.strip()
        if not ln:
            saw_blank = True
            continue

        ln_ld_cnt = _line_has_ld_count(ln) and not re.match(r"^\+\s*\d+", ln)
        ln_ld_mon = bool(LD_LEXICON_RE.search(ln))
        ln_price = _line_has_price(ln)
        ln_album = _line_has_album(ln)
        ln_head = bool(OFFER_HEAD_RE.match(ln))

        # Linha compacta auto-contida (ex: "5 LDs Giana + ... R$ 500") após conta já fechada
        is_self_contained = (ln_ld_cnt or ln_ld_mon) and (ln_price or ln_album)
        cur_complete = has_ld and (has_price or has_album)

        should_break = False
        if cur:
            if cur_complete and (ln_head or ln_ld_cnt or is_self_contained or (saw_blank and ln_ld_mon)):
                should_break = True
            elif has_ld_cnt and ln_ld_cnt and (has_price or has_album or ln_price or saw_blank):
                should_break = True
            elif has_price and is_self_contained:
                should_break = True
            elif has_album and ln_album and has_ld and (ln_ld_cnt or ln_ld_mon or ln_head):
                should_break = True
            elif has_ld and has_price and ln_price and not ln_album and (ln_ld_cnt or ln_ld_mon):
                should_break = True

        if should_break:
            flush()

        cur.append(ln)
        if ln_ld_cnt or ln_ld_mon:
            has_ld = True
        if ln_ld_cnt:
            has_ld_cnt = True
        if ln_price:
            has_price = True
        if ln_album:
            has_album = True
        saw_blank = False

    flush()

    valid: list[str] = []
    for b in blocks:
        txt = "\n".join(b).strip()
        if not _block_is_offer_like(txt):
            continue
        if shared_srv and parse_server(txt) == "Não informado":
            txt = f"{shared_srv}\n{txt}"
        valid.append(txt)
    return valid if len(valid) >= 2 else [t]


def _strip_wpp_link_preview(text: str) -> str:
    """Remove cabeçalho de preview de álbum/link do WhatsApp Web no topo da mensagem."""
    lines = [ln for ln in (text or "").splitlines()]
    if not lines:
        return ""
    head_limit = min(len(lines), 10)
    bare_idxs = [i for i in range(head_limit) if BARE_PREVIEW_DOMAIN_RE.match(lines[i].strip())]
    if bare_idxs:
        cut_idx = bare_idxs[-1]
        if cut_idx + 1 < len(lines):
            return "\n".join(lines[cut_idx + 1 :]).strip()
    cue_idxs = [i for i in range(min(len(lines), 6)) if PREVIEW_CUE_RE.search(lines[i])]
    if cue_idxs:
        cut_idx = cue_idxs[-1]
        if cut_idx + 1 < len(lines):
            return "\n".join(lines[cut_idx + 1 :]).strip()
    return (text or "").strip()


def _is_pure_header_block(p: str) -> bool:
    has_alb = _line_has_album(p)
    has_ld = _line_has_ld_count(p) or bool(LD_LEXICON_RE.search(p))
    if has_alb or has_ld:
        return False
    if HEADER_NOISE_RE.search(p):
        return True
    if not any(_line_has_price(ln) for ln in p.splitlines()):
        return True
    return False


def _split_by_album_blocks(t: str) -> list[str]:
    """Divide listas com 2+ álbuns nos 3 layouts: Álbum->Texto->Preço, Texto->Álbum->Preço e Texto->Preço->Álbum."""
    if len(ALBUM_ANCHOR_RE.findall(t)) < 2:
        return [t]

    # Caso A: blocos separados por linha em branco (ignora cabeçalhos/VENDIDA e cola parágrafos irmãos da mesma conta)
    paras = [p.strip() for p in re.split(r"\n\s*\n+", t) if p.strip()]
    if len(paras) >= 2:
        merged_paras: list[str] = []
        for p in paras:
            if SOLD_CHUNK_RE.match(p.lower()) or _is_pure_header_block(p):
                continue
            p_has_alb = _line_has_album(p)
            p_has_ld = _line_has_ld_count(p) or bool(LD_LEXICON_RE.search(p))
            p_has_prc = any(_line_has_price(ln) for ln in p.splitlines())
            if p_has_alb and (p_has_ld or p_has_prc):
                merged_paras.append(p)
            elif p_has_alb and not p_has_ld and not p_has_prc:
                if merged_paras and not _line_has_album(merged_paras[-1]):
                    merged_paras[-1] += "\n" + p
                else:
                    merged_paras.append(p)
            elif p_has_prc and not p_has_ld and not p_has_alb:
                if merged_paras and not any(_line_has_price(ln) for ln in merged_paras[-1].splitlines()):
                    merged_paras[-1] += "\n" + p
                else:
                    merged_paras.append(p)
            elif p_has_ld:
                merged_paras.append(p)
        valid_paras = [b for b in merged_paras if _block_is_offer_like(b) and not SOLD_CHUNK_RE.match(b.lower())]
        if len(valid_paras) >= 2 and all(len(ALBUM_ANCHOR_RE.findall(b)) <= 1 for b in valid_paras):
            return valid_paras

    # Caso B: compacto / sem linhas em branco — suporta os 3 layouts universais
    lines = [ln for ln in t.splitlines() if ln.strip()]
    # Remove linhas iniciais puramente de cabeçalho antes da 1ª oferta/álbum
    start_idx = 0
    while start_idx < len(lines):
        ln = lines[start_idx].strip()
        if _line_has_album(ln) or _line_has_ld_count(ln) or LD_LEXICON_RE.search(ln):
            break
        if HEADER_NOISE_RE.search(ln) or not _line_has_price(ln):
            start_idx += 1
            continue
        break
    lines = lines[start_idx:]

    album_idxs = [i for i, ln in enumerate(lines) if _line_has_album(ln)]
    if len(album_idxs) < 2:
        return [t]

    before_first = lines[:album_idxs[0]]
    has_offer_before_first = any(
        _line_has_price(ln) or _line_has_ld_count(ln) or LD_LEXICON_RE.search(ln)
        for ln in before_first
    )

    raw_blocks: list[list[str]] = []
    marker_or_sold_re = re.compile(
        r"^\s*(?:\[0*\d+\]|(?:0?[1-9]|[1-9]\d)\s*[\)\.\-–—]|(?:conta|acc|oferta|cuenta)\s*#?\s*\d+)",
        re.I,
    )
    if not has_offer_before_first:
        # Layout 1: Álbum -> Texto -> Preço (o álbum abre cada conta)
        for idx_pos, start_i in enumerate(album_idxs):
            end_i = album_idxs[idx_pos + 1] if (idx_pos + 1) < len(album_idxs) else len(lines)
            blk = [ln for ln in lines[start_i:end_i] if not SOLD_CHUNK_RE.match(ln.strip().lower())]
            if idx_pos == 0 and before_first:
                srv_only = [ln for ln in before_first if parse_server(ln) != "Não informado"]
                if srv_only:
                    blk = srv_only + blk
            raw_blocks.append(blk)
    else:
        # Layouts 2 e 3: Texto -> Álbum -> Preço OU Texto -> Preço -> Álbum
        prev_i = 0
        for idx_pos, alb_i in enumerate(album_idxs):
            if prev_i > alb_i:
                continue
            limit_i = album_idxs[idx_pos + 1] if (idx_pos + 1) < len(album_idxs) else len(lines)
            end_i = alb_i
            cur_has_price = any(_line_has_price(ln) for ln in lines[prev_i : end_i + 1])
            while (end_i + 1) < limit_i:
                nxt = lines[end_i + 1].strip()
                if (
                    _line_has_album(nxt)
                    or _line_has_ld_count(nxt)
                    or LD_LEXICON_RE.search(nxt)
                    or OFFER_HEAD_RE.match(nxt)
                    or marker_or_sold_re.match(nxt)
                    or SOLD_CHUNK_RE.match(nxt.lower())
                ):
                    break
                is_promo_cont = bool(re.search(r"^(?:por(?:\s+apenas)?|apenas)\b", nxt, re.I))
                if (_line_has_price(nxt) and (not cur_has_price or is_promo_cont)) or (
                    not cur_has_price and re.search(r"\b(?:mid|mm|troca|volta|pix|parcel)\b", nxt, re.I)
                ):
                    end_i += 1
                    if _line_has_price(nxt):
                        cur_has_price = True
                    continue
                break
            blk = [ln for ln in lines[prev_i : end_i + 1] if not SOLD_CHUNK_RE.match(ln.strip().lower())]
            if blk:
                raw_blocks.append(blk)
            prev_i = end_i + 1
        if prev_i < len(lines):
            tail = [ln for ln in lines[prev_i:] if not SOLD_CHUNK_RE.match(ln.strip().lower())]
            tail_txt = "\n".join(tail).strip()
            if _block_is_offer_like(tail_txt) and (_line_has_ld_count(tail_txt) or _line_has_price(tail_txt)):
                raw_blocks.append(tail)
            elif raw_blocks and tail:
                raw_blocks[-1].extend(tail)

    valid = ["\n".join(b).strip() for b in raw_blocks if _block_is_offer_like("\n".join(b)) and not SOLD_CHUNK_RE.match("\n".join(b).strip().lower())]
    return valid if len(valid) >= 2 else [t]


def split_offers(text: str, is_fb: bool = False, vendor: str = "") -> list[str]:
    """Divide listas multi-contas de WhatsApp ou Facebook em ofertas independentes (4 camadas)."""
    t = _clean_fb_ui(text, vendor) if is_fb else _strip_wpp_link_preview(text)
    if not t:
        return []
    if "CONTAS SUMMONERS WAR: SUMMONADAS" in t:
        if "CONTA G3 PRONTA PRA JOGAR" in t:
            t = t[t.index("CONTA G3 PRONTA PRA JOGAR"):]
        else:
            return []

    if is_fb and "VENDO contas starteds" in t:
        out = [
            f"GLOBAL STARTER {ln.strip()}"
            for ln in t.splitlines()
            if "+" in ln and re.search(r"\d+\s*\+\s*mid", ln, re.I) and "vendid" not in ln.lower()
        ]
        if out:
            return out
    if is_fb and len(re.findall(r"\bcheap\b", t, re.I)) >= 2:
        parts = [p.strip() for p in re.split(r"(?=\bcheap\b)", t, flags=re.I) if p.strip().lower().startswith("cheap")]
        if len(parts) > 1:
            return parts

    # Passo 0: divisores explícitos (----, ====, ____, LISTA N)
    stage_parts = [p.strip() for p in DIVIDER_SPLIT_RE.split(t) if p.strip()]
    if not stage_parts:
        stage_parts = [t]

    final_parts: list[str] = []
    for sp in stage_parts:
        # Passo 1: marcadores numerados explícitos (CONTA 1:, 01 —, [00], #1)
        p_num = _split_by_explicit_numbering(sp)
        for sub_n in p_num:
            # Passo 2: âncora universal por múltiplos álbuns (3 layouts sem deslocar preço)
            p_alb = _split_by_album_blocks(sub_n)
            if len(p_alb) >= 2:
                for item in p_alb:
                    if (
                        re.match(r"^(?:16 NOVAS CONTAS|LISTA|BROKER SERVICES|VENDO CONTAS GB|ACEITO TROCA|Venda ou troca 3 contas|Vendo essas duas|\d{2}\s*$)", item, re.I)
                        and not URL_RE.search(item)
                        and not re.search(r"\d+\s*(?:\+|R\$|USD)", item, re.I)
                    ):
                        continue
                    final_parts.append(item)
                continue
            # Passo 3: cabeçalhos repetidos sem numeração + máquina de estados estrutural
            p1 = _split_by_repeated_markers(sub_n)
            for sub_h in p1:
                p2 = _split_by_state_machine(sub_h)
                for item in p2:
                    if (
                        re.match(r"^(?:16 NOVAS CONTAS|LISTA|BROKER SERVICES|VENDO CONTAS GB|ACEITO TROCA|Venda ou troca 3 contas|Vendo essas duas|\d{2}\s*$)", item, re.I)
                        and not URL_RE.search(item)
                        and not re.search(r"\d+\s*(?:\+|R\$|USD)", item, re.I)
                    ):
                        continue
                    final_parts.append(item)
    return final_parts or [t]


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
    chunk = "\n".join(ln for ln in (chunk or "").splitlines() if not HEADER_NOISE_RE.search(ln)).strip() or chunk
    low = chunk.lower()
    is_latam = (region or "").upper() == "LATAM"
    speed_nums = {
        int(m.group(1))
        for m in re.finditer(
            r"(?:swi?ft|vio(?:lent)?|desp(?:air)?|spd|speed|top\s*speed|max\s*speed)[^\n]{0,25}?\+?(\d{3})",
            chunk,
            re.I,
        )
    }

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
    promo = re.search(r"(?:por(?:\s+apenas)?)\s*(?:R\$\s*)?([\d.,]+)\s*(k)?\b", chunk, re.I)
    if promo and not is_latam and ("usd" not in low and "$" not in low or "r$" in low):
        val = _num_br(promo.group(1), kflag=bool(promo.group(2)))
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
        m_es = re.search(
            r"(?:precio|valor|venta|pido)\s*:?\s*\$?\s*([\d.,]+)\s*(k)?(?!\s*(?:\*|nat\s*5|vio|swift|spd|dias|days))",
            chunk,
            re.I,
        )
        if m_es:
            val = _num_br(m_es.group(1), kflag=bool(m_es.group(2)))
            cur = default_currency if default_currency in fx else "USD"
            if val is not None and val > 0 and int(round(val)) not in speed_nums:
                brl = round(val * fx[cur])
                if 20 <= brl <= 50000:
                    orig_txt = f"{int(round(val)):,}".replace(",", ".")
                    return float(brl), f"[LATAM] {orig_txt} {cur} (~R$ {brl})", False, "es", cur
        return None, "[LATAM] A combinar", False, "es", default_currency or "USD"

    has_br = bool(re.search(r"(?:\br\$|\bbrl\b|\+\s*(?:mid|mm)\b|\bmid\s+incluso\b|\breais\b)", low))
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
    for idx_pat, pat in enumerate(price_pats):
        is_isolated_line_pat = (idx_pat == len(price_pats) - 1)
        min_v = 60 if is_isolated_line_pat else 15
        for m in re.finditer(pat, chunk, re.I | re.M):
            raw = m.group(1)
            kflag = m.group(2) if (m.lastindex and m.lastindex >= 2) else None
            val = _num_br(raw, kflag=bool(kflag))
            if val is None or not (min_v <= val <= 100000):
                continue
            ls = chunk.rfind("\n", 0, m.start()) + 1
            le = chunk.find("\n", m.end())
            full_ln = chunk[ls : (len(chunk) if le == -1 else le)]
            if pat.startswith("(?:^|\\n)") and (
                re.search(r"\b(?:swift|vio(?:lent)?|desp(?:air)?|spd|speed|6\*|nat\s*5|pontos|siege|dias|days)\b", full_ln, re.I)
                or int(round(val)) in speed_nums
            ):
                continue
            return val, "", False, "pt", "BRL"

    # Fallback para listas enxutas (ex: "7 lds Giana + ... 950" ou "8 lds 1.200" ou "5 lds 1k")
    if LD_LEXICON_RE.search(chunk) or _line_has_ld_count(chunk):
        for ln in reversed(chunk.splitlines()):
            s = URL_RE.sub("", ln).strip()
            if not s or re.search(r"\b(?:cristal|mana|scroll|pergaminho|ms\b|swift|vio|despair|spd|speed|dias|days|6\*|nat\s*5|toa|100f|moedas|devilmon|reap|pontos|siege|skin)\b", s, re.I):
                continue
            m_tail = re.search(r"(?:[-–:=|]\s*|\s+)([\d.,]+)\s*(k)?\s*(?:mid\s*incluso)?\s*[\.\!\)]*$", s, re.I)
            if m_tail:
                val = _num_br(m_tail.group(1), kflag=bool(m_tail.group(2)))
                if val is not None and 80 <= val <= 15000 and int(round(val)) not in speed_nums:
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
    partial_fallback: int | None = None
    for idx, pat in enumerate((
        r"(?:\+\s*)?(\d{1,2})\s*(?:NATURAIS\s+L&?N?DS?|NAT\s*5?\s*L&?N?D'?S?5?|LD\s*NAT\s*5|L&?N?D'?S?5?|LNDS?|DLs?|DL)\b",
        r"\b(\d{1,2})\s*x\s*l&?n?d'?s?5?\b",
        r"\*\s*0?(\d{1,2})\s+Nat5\s+L&?N?D",
        r"Monstros\s+L&?N?D\s*\((\d{1,2})\)",
    )):
        for m in re.finditer(pat, chunk, re.I):
            line_start = chunk.rfind("\n", 0, m.start()) + 1
            line_end = chunk.find("\n", m.end())
            full_line = chunk[line_start : (len(chunk) if line_end == -1 else line_end)]
            if SCROLL_RESOURCE_RE.search(full_line):
                # Evita confundir "20 LDs" (pergaminhos LD na sumonada) com 20 monstros Nat5 LD
                continue
            v = int(m.group(1))
            if idx == 0:
                before_on_line = chunk[line_start:m.start()]
                if v in (3, 4, 5) and re.search(r"\b(?:nat|v[aá]rios\s+nat|muitos\s+nat|alguns\s+nat|com\s+nat)\s*$", before_on_line, re.I):
                    # Evita ler "NAT 5 LD LAIMA" ou "NAT 4 LD'S" como conta de 4/5 LDs
                    continue
                after_on_line = chunk[m.end():line_end]
                if v in (3, 4, 5) and re.match(r"^\s*[*★☆]", m.group(0)[-2:] + after_on_line):
                    continue
                if re.search(rf"\b{v}\s*[*★☆]\s*l&?n?d", full_line, re.I):
                    continue
                if (m.group(0).lstrip().startswith("+") or re.search(r"\+\s*$", before_on_line)) and LD_LEXICON_RE.search(before_on_line):
                    # Soma parcial explícita: ex. "DESAPEGO GIANA + 2 LDS" -> 1 + 2 = 3; "Velaska + Lucifer + 4 LDs" -> 2 + 4 = 6
                    n_before = len({x.group(0).lower() for x in LD_LEXICON_RE.finditer(before_on_line)})
                    cand_sum = n_before + v
                    if partial_fallback is None and 1 <= cand_sum <= 40:
                        partial_fallback = cand_sum
                    continue
            if 0 <= v <= 40:
                return v
    if partial_fallback is not None:
        return partial_fallback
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
    if re.search(r"\bquatro\s+l&?n?ds?\b", low):
        return 4
    if re.search(r"\btr[eê]s\s+l&?n?ds?\b", low):
        return 3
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
            r"(?:swi?ft(?:\s*/?\s*will)?|max\s*(?:speed|spd)|top\s*speed|speed\s*max|set\s+mais\s+r[aá]pido|\+?\s*speed|\bspd)\s*(?:broken|mais\s*r[aá]pid[oa]|m[aá]ximo|max)?\s*[:=]?\s*\(?\s*\+?\s*(\d{3})",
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
    lines = [
        re.sub(r"^\s*(?:\[0*\d+\]\s*|0*\d+\]\s*|(?:0?[1-9]|[1-9]\d)\s*[\)\-–—:]\s*)", "", URL_RE.sub("", ln)).strip(" •*-[]")
        for ln in chunk.splitlines()
    ]
    picked = []
    for ln in lines:
        if not ln:
            continue
        low = ln.lower()
        if re.search(r"(?:pontos?\s*siege|skin\s+do|crista(?:l|is)|mana|devilmon|pergaminho)", low):
            continue
        if any(k in low for k in ("valor", "r$", "swift", "vio", "despair", "desp ", "troco por")) and not LD_LEXICON_RE.search(low):
            continue
        if LD_LEXICON_RE.search(low):
            picked.append(ln)
    if picked:
        return " + ".join(picked)[:240]
    if qtd_lds is not None:
        return f"{qtd_lds} LDs (ver album)"
    clean_lines = [
        ln for ln in lines
        if ln and not re.search(r"(?:pontos?\s*siege|skin\s+do|crista(?:l|is)|pergaminho)", ln, re.I)
    ]
    return (clean_lines[0] if clean_lines else URL_RE.sub("", chunk.splitlines()[0]).strip())[:120]


def normalize_records_with_quarantine(
    raw_items: list[dict],
    source: str,
    now_str: str | None = None,
    use_ai: bool = True,
    db_path: Path | None = None,
    env_path: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    """Converte blocos brutos em contas normalizadas (híbrido determinístico + Gemini Flash para listas complexas)."""
    coletado_em = now_str or datetime.now().strftime("%d/%m/%Y %H:%M")
    fx_rates = _load_live_fx()
    is_fb = source.lower().startswith("f")
    ai_enabled = bool(use_ai and sw_ai_parser.is_gemini_configured(env_path))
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
        clean_input = text if is_fb else (_strip_wpp_link_preview(text) or text)
        has_images = bool(item.get("has_images"))
        raw_lines = [ln.strip() for ln in clean_input.splitlines() if ln.strip()]
        idx_first = 0
        while idx_first < len(raw_lines) and GREETING_LINE_RE.match(raw_lines[idx_first]) and not BUY_ONLY_RE.match(raw_lines[idx_first]) and not BUY_ONLY_RE.match(GREETING_PREFIX_RE.sub("", raw_lines[idx_first])):
            idx_first += 1
        first_line = raw_lines[idx_first] if idx_first < len(raw_lines) else raw_lines[0]
        first_clean = GREETING_PREFIX_RE.sub("", first_line).strip() or first_line
        text_clean = GREETING_PREFIX_RE.sub("", "\n".join(raw_lines[idx_first:])).strip() or clean_input
        if BUY_ONLY_RE.match(first_line) or BUY_ONLY_RE.match(first_clean) or BUY_ONLY_RE.match(clean_input) or BUY_ONLY_RE.match(text_clean):
            continue
        ext_links = item.get("links_extras") or item.get("external_links") or []
        base_link = (item.get("link_post") or "").strip()
        origem = item.get("origem") or ("Facebook" if is_fb else "WhatsApp")
        region = str(item.get("region") or ("LATAM" if "latam" in origem.lower() else "BR")).upper()
        def_cur = str(item.get("default_currency") or ("BRL" if region == "BR" else "USD")).upper()

        chunks = split_offers(clean_input, is_fb=is_fb, vendor=vendedor)
        item_out: list[dict] = []
        item_quar: list[dict] = []

        for ch in chunks:
            # Remove linha inicial de item já vendido quando há outra oferta abaixo (ex: "Conta 1 vendida!\n\nConta 2: ...")
            ch_lines = ch.splitlines()
            while len(ch_lines) > 1 and re.match(r"^[\*\s•_-]*(?:conta|acc|cuenta)\s*#?\s*\d+\s*vendid[ao]\b", ch_lines[0].strip(), re.I):
                ch_lines.pop(0)
            ch = "\n".join(ch_lines).strip()
            low = ch.lower().strip()
            if not low:
                continue
            ch_lines_clean = [ln.strip() for ln in ch.splitlines() if ln.strip()]
            ch_no_greet = GREETING_PREFIX_RE.sub("", ch).strip() or ch
            ch_first = GREETING_PREFIX_RE.sub("", ch_lines_clean[0]).strip() if ch_lines_clean else low
            if BUY_ONLY_RE.match(low) or BUY_ONLY_RE.match(ch_no_greet) or BUY_ONLY_RE.match(ch_first) or SOLD_CHUNK_RE.match(low) or "algum revendedor" in low:
                continue
            if re.match(r"^(?:troco|trocando|cambio|intercambio)\b", low) and not re.search(
                r"(?:vendo|venda|vendendo|venta|sell|sale|wts|s\s*/\s*t|t\s*/\s*s|desapeg[ao]|valor|pre[çc]o|precio|r\$|\$\s*\d|\+\s*mid|\bpix\b|\bpasso\b|\bfa[cç]o\b|\breais\b|\bbrl\b|\bmxn\b|\bcop\b|\bclp\b|\bars\b|\busd\b|\busdt\b|aceito\s+ofertas?\s+pra\s+venda)",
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
            # Evita confundir 20 pergaminhos LDs (sem nomes equivalentes) com conta de 20 LDs
            if qtd_lds is not None and qtd_lds >= 12:
                distinct_names = {m.group(0).lower() for m in LD_LEXICON_RE.finditer(ch)}
                if (preco_brl is not None and preco_brl < qtd_lds * 150) and len(distinct_names) < 5:
                    qtd_lds = None
            has_short_signal = bool(has_images or preco_brl is not None or qtd_lds is not None or album or LD_LEXICON_RE.search(ch))
            if len(low) < 6 or (len(low) < 12 and not has_short_signal):
                continue
            lds_text = extract_lds(ch, qtd_lds)
            has_open_plus = bool(
                re.search(r"(?:\+\s*friends?|\band\s+friends?|\be\s+companhia|\be\s+amigos|\+\s*etc\b|\+\s*(?:\d+\s+)?l&?n?ds?\b)", ch, re.I)
            )
            if qtd_lds is None and not has_open_plus:
                clean_lds = re.split(
                    r"(?:\||r\$|\+\s*(?:mid|mm)\b|\bj[123]\b|\bg[123]\b|\bc[123]\b|\brta(?:/siege)?\b|\bsiege\b|\barena\b)",
                    lds_text,
                    flags=re.I,
                )[0]
                clean_lds = re.sub(r"^\s*(?:global|europa|[áa]sia)\s*[•|\-–—]*\s*", "", clean_lds.strip(), flags=re.I).strip(" •*-")
                vend_norm = sw_db.strip_accents(vendedor or "").lower().strip()
                if len(clean_lds) <= 120 and any(sep in clean_lds for sep in (",", "+", "/")):
                    raw_tokens = [
                        x.strip()
                        for x in re.split(r"\s*(?:[+,/]|\be\b)\s*", clean_lds)
                        if x.strip() and "ver album" not in x.lower() and not re.fullmatch(r"(?:mid|mm|rta|siege|gvg|global|europa|asia|\d+)", x.strip(), re.I)
                    ]
                    valid_ld_tokens: list[str] = []
                    seen_ld_keys: set[str] = set()
                    for tok in raw_tokens:
                        tok_norm = sw_db.strip_accents(tok).lower().strip()
                        if vend_norm and len(vend_norm) >= 4 and vend_norm in tok_norm:
                            continue
                        # Remove menções a nat5 elementais / LD4 antes de validar se sobra LD5 real
                        tok_stripped = sw_db.NON_LD5_TOKEN_RE.sub(" ", tok_norm).strip()
                        if not tok_stripped:
                            continue
                        m_ld = LD_LEXICON_RE.search(tok_stripped)
                        if m_ld:
                            key = re.sub(r"\s+", " ", m_ld.group(0).lower().strip())
                            if key not in seen_ld_keys:
                                seen_ld_keys.add(key)
                                valid_ld_tokens.append(key)
                    if 1 <= len(valid_ld_tokens) <= 16:
                        if not (len(valid_ld_tokens) <= 2 and preco_brl is not None and preco_brl >= 5000):
                            qtd_lds = len(valid_ld_tokens)
                elif LD_LEXICON_RE.search(clean_lds) and re.search(r"\bl&?n?d\b", low):
                    # Contagem simples por menção explícita de 1 LD (ex: "Ld giana", "ld besouro dark")
                    cl_stripped = sw_db.NON_LD5_TOKEN_RE.sub(" ", sw_db.strip_accents(clean_lds).lower())
                    matches = {re.sub(r"\s+", " ", m.group(0).lower().strip()) for m in LD_LEXICON_RE.finditer(cl_stripped)}
                    if len(matches) == 1:
                        qtd_lds = 1

            # Regra do usuário: desconsiderar 0/1 LD e 2 LDs sem Lúcifer
            has_luci = bool(sw_db.LUCIFER_FALLBACK_RE.search(sw_db.strip_accents(ch).lower()))
            if not sw_db.is_eligible_account(qtd_lds, has_luci, None, ch):
                continue

            if qtd_lds is None and preco_brl is None and not album and not foreign:
                stripped = ch.strip()
                min_q_len = 8 if (is_fb and has_images) else 25
                if (
                    len(stripped) >= min_q_len
                    and not SHORT_QUESTION_NOISE_RE.match(stripped)
                    and not CHAT_NOISE_RE.search(stripped)
                    and (SALE_SIGNAL_RE.search(ch) or LD_LEXICON_RE.search(ch) or (is_fb and has_images and re.search(r"\b(?:desapeg|chama|pv|inbox|dm|off)\b", ch, re.I)))
                ):
                    item_quar.append({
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

            # Rede de segurança (Camada 3): sinaliza na quarentena se um bloco ainda parece conter 2+ contas
            if (
                sum(1 for ln in ch.splitlines() if _line_has_price(ln)) >= 2
                and sum(1 for ln in ch.splitlines() if _line_has_ld_count(ln)) >= 2
            ):
                item_quar.append({
                    "origem": origem,
                    "vendedor": vendedor,
                    "data_post": data_post,
                    "coletado_em": coletado_em,
                    "texto_bruto": ch.strip()[:900],
                    "link_post": base_link,
                    "motivo": "multi_conta_nao_dividida",
                })

            item_out.append({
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

        # Camada híbrida Gemini Flash: apenas para posts complexos (multi-conta) ou que caíram em quarentena sem oferta
        if ai_enabled:
            raw_lns = clean_input.splitlines()
            is_complex = (
                len(ALBUM_ANCHOR_RE.findall(clean_input)) >= 2
                or sum(1 for ln in raw_lns if _line_has_price(ln)) >= 2
                or sum(1 for ln in raw_lns if _line_has_ld_count(ln)) >= 2
                or len(chunks) >= 2
            )
            has_text_facts = bool(
                LD_LEXICON_RE.search(clean_input)
                or _line_has_ld_count(clean_input)
                or any(_line_has_price(ln) for ln in raw_lns)
            )
            if is_complex or (not item_out and len(item_quar) > 0 and has_text_facts):
                ai_res = sw_ai_parser.extract_offers_with_ai(
                    raw_text=clean_input,
                    source=source,
                    origem=origem,
                    vendedor=vendedor,
                    data_post=data_post,
                    coletado_em=coletado_em,
                    base_link=base_link,
                    ext_links=ext_links,
                    region=region,
                    default_currency=def_cur,
                    fx_rates=fx_rates,
                    db_path=db_path,
                    env_path=env_path,
                )
                if ai_res:
                    # Rede de segurança: não deixa retorno parcial da IA descartar contas já extraídas no determinístico
                    if not item_out or len(ai_res) >= max(1, int(len(item_out) * 0.7)):
                        out.extend(ai_res)
                        continue

        out.extend(item_out)
        quarantined.extend(item_quar)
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
