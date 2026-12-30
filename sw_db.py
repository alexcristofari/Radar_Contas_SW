"""Banco de dados SQLite multi-origem, deduplicação cross-platform e detector de preços."""

import hashlib
import json
import re
import sqlite3
import statistics
import unicodedata
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

DEFAULT_DB = Path(__file__).resolve().parent / "dados" / "sw_mercado.db"

PLATFORM_FEES: dict[str, float] = {
    "PlayerAuctions": 18.0,
    "Eldorado": 10.0,
    "G2G": 12.0,
    "EpicNPC": 5.0,
    "Direto": 0.0,
}
WITHDRAW_SPREAD_FACTOR = 0.97

TIER_WEIGHT = {"SSS": 150, "SS": 120, "S+": 90, "S": 55, "A": 28, "B": 12, "C": 5}
TIER_RANK = {"SSS": 6, "SS": 5, "S+": 4, "S": 3, "A": 2, "B": 1, "C": 0}

DEFAULT_TIERS: list[tuple[str, str, str]] = [
    ("Lucifer", "SSS", "lucifer,lúcifer,luci,light demon,demon light,demônio de luz,demonio de luz,demon de luz"),
    ("Nephthys", "SS", "nephthys,nephtys,nepth,nepht,neph"),
    ("Maximillian", "SS", "maximillian,maximilian,maxmillian,maxi,maxxi"),
    ("Asima", "SS", "asima,ásima"),
    ("Giana", "S+", "giana"),
    ("Ragdoll", "S+", "ragdoll,ragdol"),
    ("Lora", "S+", "lora"),
    ("Tian Lang", "S+", "tian lang,tianlang"),
    ("Zerath", "S+", "zerath"),
    ("Wedjat", "S+", "wedjat,wedjet"),
    ("Han", "S+", "han"),
    ("Yeonhong", "S", "yeonhong,yehong"),
    ("Kovarci", "S", "kovarci"),
    ("Velaska", "S", "velaska,valeska"),
    ("Veronica", "S", "veronica,verônica"),
    ("Giselle", "S", "giselle"),
    ("Dark Stark", "S", "dark stark,stark dark,stark dark collab"),
    ("Talisman", "S", "talisman,talisma,talismã"),
    ("Nicki", "S", "nicki,nicky"),
    ("Julianne", "S", "julianne,juliane,juliene"),
    ("Sylvia", "S", "sylvia,silvia"),
    ("Trinity", "S", "trinity"),
    ("N1X", "S", "n1x,n1x h.d,hacker dark"),
    ("Frieren Dark", "S", "frieren dark"),
    ("Frieren Light", "S", "frieren light,frieren de luz,frieren collab"),
    ("Gandalf Light", "S", "gandalf light,light gandalf,gandalf luz"),
    ("Gandalf Dark", "S", "gandalf dark,dark gandalf"),
    ("Valantis", "A", "valantis"),
    ("Ongyouki", "A", "ongyouki"),
    ("Narsha", "A", "narsha,nasha"),
    ("Zeratu", "A", "zeratu,zaratu"),
    ("Shun", "A", "shun"),
    ("Kiki", "A", "kiki"),
    ("Mi Ying", "A", "mi ying,panda dark,dark panda"),
    ("Beelzebub", "A", "beelzebub,belzebu,belzebub"),
    ("Akroma", "A", "akroma"),
    ("Eleanor", "A", "eleanor"),
    ("Cadiz", "A", "cadiz"),
    ("Oberon", "A", "oberon"),
    ("Vancliffe", "A", "vancliffe"),
    ("Douman", "A", "douman"),
    ("Daniel", "A", "daniel"),
    ("Seimei", "A", "seimei"),
    ("Pater", "A", "pater"),
    ("Gojo Dark", "A", "gojo dark,gojo dark (versão sw)"),
    ("Gojo Light", "A", "gojo light,gojo light sw"),
    ("Tanjiro Light", "A", "tanjiro light,tangiro ligth,tangiro light,tanjiro light collab"),
    ("Craig", "A", "craig"),
    ("Woonsa", "A", "woonsa"),
    ("Shan", "A", "shan"),
    ("Nigong", "A", "nigong"),
    ("Destiny", "A", "destiny"),
    ("Isis", "C", "isis"),
    ("Celia", "C", "celia,célia"),
    ("Hanwul", "C", "hanwul"),
    ("Manannan", "C", "manannan,mannanan"),
    ("Thebae", "C", "thebae"),
    ("Shazam", "C", "shazam"),
    ("Ritsu", "C", "ritsu"),
    ("Eludia", "B", "eludia"),
    ("Groa", "B", "groa"),
    ("Dark Aragorn", "B", "dark aragorn,dark aragorn collab"),
    ("Nyx", "B", "nyx"),
    ("Laima", "B", "laima"),
    ("Geldnir", "B", "geldnir"),
    ("Jessica", "B", "jessica,jéssica"),
    ("Dyeus", "B", "dyeus"),
    ("Jagger", "B", "jagger"),
    ("Sigrid", "B", "sigrid"),
    ("Light Painter", "B", "light painter"),
]

ALBUM_RE = re.compile(r"https?://(?:(?:www\.)?imgur\.com/(?:a|gallery)/[A-Za-z0-9_-]+|photos\.app\.goo\.gl/[A-Za-z0-9_-]+)", re.I)
LUCIFER_FALLBACK_RE = re.compile(r"\b(?:lucifer|luci|light\s*demon|demon\s*light|demonio\s*(?:de\s*)?luz|demon\s*(?:de\s*)?luz)\b")
NOISE_TOKEN_RE = re.compile(
    r"^(?:\d+\s*lds?|sem\s+nat\s*5?\s*ld|nao\s+especificados?.*|ver\s+fotos?|"
    r"\d+\s+starters?.*|disponiveis.*|quad\s+ld|x\d+|collab|sw)$"
)

# Nat5 elementais e Nat4 LD famosos frequentemente listados junto de LD5 (NUNCA entram na contagem LD5)
NON_LD5_MONSTERS: set[str] = {
    "leo", "seara", "tiana", "deborah", "debora", "leah", "trufa", "truffle",
    "kinki", "molly", "martina", "amarna", "iris", "tablo", "frigate", "liu mei",
    "dova", "icares", "halphas", "betta", "mihael", "sige", "tosi", "grego",
    "fei", "illiana", "mimirr", "monte", "chamie", "robo dark", "dark robo",
    "robo light", "light robo", "feng yan", "savannah", "oliver", "haegang",
    "moore", "chandra", "sagar", "camilla", "byungchul", "vanessa", "psamathe",
    "zaiross", "teshar", "verad", "rica", "rika", "bellenus", "cheongpung",
    "miles", "racuni", "verdehile", "lushen", "galleon", "bastet", "woosa",
    "velajuel", "pungbaek", "bolverk", "amelia", "jamire", "taranys", "nana",
    "riley", "shizuka", "dominic", "masha", "karnal", "juno", "praha", "laika",
    "chow", "perna", "sekhmet", "ethna", "beth", "raki", "daphnis", "ganymede",
    "okeanos", "poseidon", "triton", "veromos", "jeanne", "eigar", "fran",
    "loren", "kro", "elsharion", "gapsoo",
}
NON_LD5_TOKEN_RE = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(sorted((re.escape(m) for m in NON_LD5_MONSTERS), key=len, reverse=True)) + r")(?![a-z0-9])",
    re.I,
)


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(c))


def normalize_url(url: str | None) -> str:
    raw = (url or "").strip()
    if not raw.lower().startswith("http"):
        return ""
    parts = urlsplit(raw)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def extract_album_url(*texts: str) -> str:
    for text in texts:
        m = ALBUM_RE.search(text or "")
        if m:
            return normalize_url(m.group(0))
    return ""


def to_num(val) -> int | float | None:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return int(num) if num.is_integer() else num


def to_int(val) -> int | None:
    num = to_num(val)
    return int(round(num)) if num is not None else None


def get_connection(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    except Exception:
        pass
    conn.execute("PRAGMA foreign_keys = ON")
    init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS anuncios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fingerprint TEXT UNIQUE NOT NULL,
            album_url TEXT DEFAULT '',
            primeira_vez_visto TEXT,
            ultima_vez_visto TEXT,
            data_post TEXT,
            vezes_visto INTEGER DEFAULT 1,
            origens TEXT DEFAULT '',
            vendedores TEXT DEFAULT '',
            vendedor_principal TEXT DEFAULT '',
            servidor TEXT DEFAULT '',
            qtd_lds INTEGER,
            lds_texto TEXT DEFAULT '',
            lds_canonicos TEXT DEFAULT '[]',
            tier_max TEXT DEFAULT '',
            qtd_tier_s INTEGER DEFAULT 0,
            tem_lucifer INTEGER DEFAULT 0,
            preco_brl REAL,
            preco_inicial_brl REAL,
            mid_incluso INTEGER DEFAULT 0,
            obs_preco TEXT DEFAULT '',
            idioma TEXT DEFAULT 'pt',
            moeda TEXT DEFAULT 'BRL',
            swift_max INTEGER,
            runas_speed TEXT DEFAULT '',
            pvp_extras TEXT DEFAULT '',
            estagio TEXT DEFAULT 'Mid',
            link_post TEXT DEFAULT '',
            status TEXT DEFAULT 'ativo',
            discord_notificado INTEGER DEFAULT 0,
            discord_notificado_preco REAL
        );
        CREATE TABLE IF NOT EXISTS anuncio_lds (
            anuncio_id INTEGER NOT NULL,
            ld_canonico TEXT NOT NULL,
            PRIMARY KEY (anuncio_id, ld_canonico),
            FOREIGN KEY (anuncio_id) REFERENCES anuncios(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS tier_lds (
            ld_canonico TEXT PRIMARY KEY,
            tier TEXT NOT NULL,
            peso INTEGER NOT NULL,
            aliases TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS historico_precos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anuncio_id INTEGER NOT NULL,
            registrado_em TEXT,
            origem TEXT,
            vendedor TEXT,
            preco_brl REAL,
            obs_preco TEXT,
            status TEXT,
            FOREIGN KEY (anuncio_id) REFERENCES anuncios(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS radar_meta (
            chave TEXT PRIMARY KEY,
            valor TEXT DEFAULT '',
            atualizado_em TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS quarentena (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hash TEXT UNIQUE NOT NULL,
            origem TEXT DEFAULT '',
            vendedor TEXT DEFAULT '',
            data_post TEXT DEFAULT '',
            coletado_em TEXT DEFAULT '',
            texto_bruto TEXT DEFAULT '',
            link_post TEXT DEFAULT '',
            motivo TEXT DEFAULT '',
            resolvido INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS meu_estoque (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anuncio_id INTEGER,
            titulo TEXT DEFAULT '',
            servidor TEXT DEFAULT 'Global',
            qtd_lds INTEGER,
            tem_lucifer INTEGER DEFAULT 0,
            lds_texto TEXT DEFAULT '',
            email_dedicado TEXT DEFAULT '',
            imgur_url TEXT DEFAULT '',
            custo_compra_brl REAL DEFAULT 0,
            custo_mid_brl REAL DEFAULT 0,
            data_compra TEXT DEFAULT '',
            preco_pa_usd REAL,
            preco_eldorado_usd REAL,
            preco_g2g_usd REAL,
            status TEXT DEFAULT 'estoque',
            plataforma_venda TEXT DEFAULT '',
            preco_venda_usd REAL,
            taxa_pct REAL,
            liquido_brl REAL,
            data_venda TEXT DEFAULT '',
            notas TEXT DEFAULT '',
            criado_em TEXT DEFAULT '',
            atualizado_em TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS ai_parse_cache (
            text_hash TEXT PRIMARY KEY,
            model TEXT DEFAULT '',
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS watchlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anuncio_id INTEGER UNIQUE,
            titulo TEXT DEFAULT '',
            servidor TEXT DEFAULT 'Global',
            qtd_lds INTEGER,
            tem_lucifer INTEGER DEFAULT 0,
            lds_texto TEXT DEFAULT '',
            lds_canonicos TEXT DEFAULT '[]',
            preco_pedido_brl REAL,
            preco_negociado_brl REAL,
            mid_incluso INTEGER DEFAULT 0,
            rank_arena TEXT DEFAULT '',
            rank_rta TEXT DEFAULT '',
            rank_siege TEXT DEFAULT '',
            swift_max INTEGER,
            vio_max INTEGER,
            despair_max INTEGER,
            tem_leo INTEGER DEFAULT 0,
            devilmons INTEGER,
            cristais INTEGER,
            estagio TEXT DEFAULT 'Mid',
            vendedor TEXT DEFAULT '',
            link TEXT DEFAULT '',
            origem TEXT DEFAULT '',
            status TEXT DEFAULT 'avaliando',
            motivo_descarte TEXT DEFAULT '',
            notas TEXT DEFAULT '',
            deep_scan_json TEXT DEFAULT '',
            deep_scan_at TEXT DEFAULT '',
            criado_em TEXT DEFAULT '',
            atualizado_em TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS market_floors_intl (
            plataforma TEXT NOT NULL,
            servidor TEXT NOT NULL,
            qtd_lds INTEGER NOT NULL,
            amostras INTEGER DEFAULT 0,
            min_real_usd REAL,
            p10_usd REAL,
            p25_usd REAL,
            p50_usd REAL,
            p75_usd REAL,
            top_links_json TEXT DEFAULT '[]',
            fonte TEXT DEFAULT 'api_eldorado',
            atualizado_em TEXT DEFAULT '',
            PRIMARY KEY (plataforma, servidor, qtd_lds)
        );
        CREATE TABLE IF NOT EXISTS ld_market_value (
            ld_canonico TEXT PRIMARY KEY,
            tier_atual TEXT DEFAULT '',
            amostras_eld INTEGER DEFAULT 0,
            preco_eld_med_usd REAL,
            premio_usd REAL,
            rta_win_rate REAL,
            rta_pick_rate REAL,
            rta_role TEXT DEFAULT '',
            rta_fonte TEXT DEFAULT '',
            vendidos_30d INTEGER DEFAULT 0,
            ativos_agora INTEGER DEFAULT 0,
            taxa_giro_pct REAL DEFAULT 0,
            preco_br_p50 REAL,
            valor_score REAL DEFAULT 0,
            tendencia TEXT DEFAULT '⚖️ Estável',
            tier_sugerido TEXT DEFAULT '',
            atualizado_em TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS inventory_price_eval (
            inventory_id INTEGER PRIMARY KEY,
            fast_eld_usd REAL,
            fair_eld_usd REAL,
            ceil_eld_usd REAL,
            fast_pa_usd REAL,
            fair_pa_usd REAL,
            ceil_pa_usd REAL,
            fast_profit_brl REAL,
            fair_profit_brl REAL,
            post_skrill_fair_brl REAL,
            diagnostico TEXT DEFAULT '',
            diff_pct REAL,
            comps_count INTEGER DEFAULT 0,
            comps_json TEXT DEFAULT '[]',
            notas_calculo TEXT DEFAULT '',
            atualizado_em TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS intl_offers_history (
            offer_key TEXT PRIMARY KEY,
            plataforma TEXT NOT NULL,
            offer_id TEXT DEFAULT '',
            servidor TEXT DEFAULT 'Global',
            qtd_lds INTEGER,
            price_usd REAL NOT NULL,
            initial_price_usd REAL NOT NULL,
            min_price_usd REAL NOT NULL,
            title TEXT DEFAULT '',
            url TEXT DEFAULT '',
            seller TEXT DEFAULT '',
            lds_canonicos TEXT DEFAULT '[]',
            tem_lucifer INTEGER DEFAULT 0,
            swift_max INTEGER,
            has_collab_orig INTEGER DEFAULT 0,
            ld_quality_score REAL DEFAULT 0.0,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            missing_since TEXT DEFAULT '',
            days_alive REAL DEFAULT 0.0,
            status TEXT DEFAULT 'ativa',
            seen_runs INTEGER DEFAULT 1
        );
        CREATE INDEX IF NOT EXISTS idx_intl_hist_plat_srv_q
            ON intl_offers_history(plataforma, servidor, qtd_lds, status);
    """)
    for name, tier, aliases in DEFAULT_TIERS:
        conn.execute(
            "INSERT OR IGNORE INTO tier_lds (ld_canonico, tier, peso, aliases) VALUES (?, ?, ?, ?)",
            (name, tier, TIER_WEIGHT[tier], aliases),
        )
    conn.execute(
        "UPDATE tier_lds SET aliases='nephthys,nephtys,nepth,nepht,neph' "
        "WHERE ld_canonico='Nephthys' AND aliases NOT LIKE '%neph,%' AND aliases NOT LIKE '%,neph%'"
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(anuncios)").fetchall()}
    if "discord_notificado" not in cols:
        conn.execute("ALTER TABLE anuncios ADD COLUMN discord_notificado INTEGER DEFAULT 0")
    if "discord_notificado_preco" not in cols:
        conn.execute("ALTER TABLE anuncios ADD COLUMN discord_notificado_preco REAL")
    if "vendido_em" not in cols:
        conn.execute("ALTER TABLE anuncios ADD COLUMN vendido_em TEXT DEFAULT ''")
    if "vendido_motivo" not in cols:
        conn.execute("ALTER TABLE anuncios ADD COLUMN vendido_motivo TEXT DEFAULT ''")
    if "preco_vendido_brl" not in cols:
        conn.execute("ALTER TABLE anuncios ADD COLUMN preco_vendido_brl REAL")
    conn.commit()


def load_tier_dictionary(conn: sqlite3.Connection) -> tuple[dict[str, str], list[tuple[re.Pattern, str]]]:
    rows = conn.execute("SELECT ld_canonico, tier, aliases FROM tier_lds").fetchall()
    tier_map: dict[str, str] = {}
    alias_pairs: list[tuple[str, str]] = []
    for row in rows:
        name = row["ld_canonico"]
        tier_map[name] = row["tier"]
        raw_aliases = [a.strip() for a in (row["aliases"] or "").split(",") if a.strip()]
        if name.lower() not in [a.lower() for a in raw_aliases]:
            raw_aliases.append(name)
        for alias in raw_aliases:
            norm = strip_accents(alias).lower()
            if norm:
                alias_pairs.append((norm, name))
    # Mais longos primeiro evita que aliases curtos capturem pedaços de nomes compostos (ex: Gojo Dark)
    alias_pairs.sort(key=lambda x: len(x[0]), reverse=True)
    patterns = [(re.compile(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])"), canon) for a, canon in alias_pairs]
    return tier_map, patterns


_PONTOS_NOISE_RE = re.compile(
    r"(?:\d[\d.,]*\s*(?:mil|k)?\s*pontos\b|\bmil\s+pontos\b|\bpontos\s+(?:de\s+)?(?:rta|siege|arena|gvg|mundial|guild|rank)\b)",
    re.I,
)


def extract_canonical_lds(lds_texto: str, patterns: list[tuple[re.Pattern, str]]) -> list[str]:
    norm_text = strip_accents(lds_texto).lower()
    found: set[str] = set()
    # Mascara "4 mil pontos rta" / "pontos siege" para não confundir com o monstro Pontos
    masked = _PONTOS_NOISE_RE.sub(" ", norm_text)
    # Mascara nomes de nao-LD5 compostos (ex: "robo dark", "dark robo") antes do matching
    masked = NON_LD5_TOKEN_RE.sub(" ", masked)
    for pat, canon in patterns:
        if pat.search(masked):
            found.add(canon)
            masked = pat.sub(" ", masked)
    return sorted(found)


def evaluate_lds_meta(canon_lds: list[str], lds_texto: str, qtd_lds: int | None, tier_map: dict[str, str]) -> tuple[str, int, bool]:
    best_rank = -1
    tier_max = ""
    qtd_tier_s = 0
    for ld in canon_lds:
        t = tier_map.get(ld, "B")
        if t in ("SSS", "SS", "S+", "S"):
            qtd_tier_s += 1
        if TIER_RANK.get(t, 0) > best_rank:
            best_rank = TIER_RANK[t]
            tier_max = t
    if not tier_max and qtd_lds and qtd_lds > 0:
        tier_max = "B"
    has_luci = ("Lucifer" in canon_lds) or bool(LUCIFER_FALLBACK_RE.search(strip_accents(lds_texto).lower()))
    return tier_max, qtd_tier_s, has_luci


def infer_stage(lds_texto: str, pvp_extras: str, swift_max: int | None) -> str:
    hay = strip_accents(f"{lds_texto} {pvp_extras}").lower()
    if swift_max is not None and swift_max >= 220:
        return "Endgame"
    if any(k in hay for k in ("endgame", "torneio", "arena g1", "arena g2", "arena g3", "rta g")):
        return "Endgame"
    if any(k in hay for k in ("starter", "started", "faimon", "mega sumon", "mega summon")):
        return "Starter"
    return "Mid"


def norm_server(srv: str) -> str:
    s = strip_accents(srv).strip().lower()
    if not s or "nao informado" in s:
        return ""
    if s in ("gb", "global"):
        return "global"
    if "asia" in s:
        return "asia"
    if "eur" in s or s == "eu":
        return "europa"
    return s


def servers_compatible(s1: str, s2: str) -> bool:
    n1, n2 = norm_server(s1), norm_server(s2)
    return (not n1) or (not n2) or (n1 == n2)


def norm_vendor(v: str) -> str:
    return re.sub(r"[^a-z0-9]", "", strip_accents(v).lower())


def same_vendor(vendedores_csv: str, vendedor: str) -> bool:
    nv = norm_vendor(vendedor)
    if not nv:
        return False
    return any(norm_vendor(x) == nv for x in vendedores_csv.split("|") if x.strip())


def merge_csv_field(existing_csv: str, new_val: str) -> str:
    items = [x.strip() for x in existing_csv.split("|") if x.strip()]
    val = (new_val or "").strip()
    if val and val.lower() not in [i.lower() for i in items]:
        items.append(val)
    return " | ".join(items)


def _qtd_lds_compatible(row: sqlite3.Row, qtd_lds: int | None) -> bool:
    """Impede fundir contas cujo total de LDs diverge por >= 2 (trava anti-contaminação)."""
    if qtd_lds is not None and row["qtd_lds"] is not None:
        if abs(int(row["qtd_lds"]) - int(qtd_lds)) >= 2:
            return False
    return True


def find_matching_account(
    conn: sqlite3.Connection,
    album_url: str,
    link_post: str,
    canon_lds: list[str],
    servidor: str,
    vendedor: str,
    swift_max: int | None,
    preco_brl: int | float | None,
    qtd_lds: int | None,
    obs_preco: str,
    lds_texto: str = "",
) -> sqlite3.Row | None:
    if album_url:
        for row in conn.execute("SELECT * FROM anuncios WHERE album_url = ?", (album_url,)).fetchall():
            if _qtd_lds_compatible(row, qtd_lds):
                return row
    if link_post:
        candidates = conn.execute("SELECT * FROM anuncios WHERE link_post = ?", (link_post,)).fetchall()
        c_set = set(canon_lds)
        norm_lt = strip_accents(lds_texto).strip().lower()
        for row in candidates:
            if album_url and row["album_url"] and row["album_url"] != album_url:
                continue
            if not _qtd_lds_compatible(row, qtd_lds):
                continue
            row_lds = _parse_canon_lds(row["lds_canonicos"])
            if c_set and row_lds:
                overlap = len(c_set & set(row_lds))
                if overlap >= max(1, int(min(len(c_set), len(row_lds)) * 0.5)):
                    return row
                continue
            if c_set or row_lds:
                continue
            r_lt = strip_accents(row["lds_texto"] or "").strip().lower()
            if norm_lt and r_lt and norm_lt == r_lt:
                return row
            if preco_brl is not None and row["preco_brl"] is not None:
                if abs(preco_brl - row["preco_brl"]) / max(preco_brl, row["preco_brl"], 1) <= 0.35:
                    return row

    canon_json = json.dumps(canon_lds, ensure_ascii=False)
    if len(canon_lds) >= 3:
        candidates = conn.execute("SELECT * FROM anuncios WHERE lds_canonicos = ?", (canon_json,)).fetchall()
        for row in candidates:
            if album_url and row["album_url"] and row["album_url"] != album_url:
                continue
            if not _qtd_lds_compatible(row, qtd_lds):
                continue
            if servers_compatible(row["servidor"], servidor):
                return row

    if len(canon_lds) == 2:
        candidates = conn.execute("SELECT * FROM anuncios WHERE lds_canonicos = ?", (canon_json,)).fetchall()
        for row in candidates:
            if album_url and row["album_url"] and row["album_url"] != album_url:
                continue
            if not _qtd_lds_compatible(row, qtd_lds):
                continue
            if not servers_compatible(row["servidor"], servidor):
                continue
            if same_vendor(row["vendedores"], vendedor):
                return row
            if swift_max is not None and row["swift_max"] == swift_max:
                return row
            r_price = row["preco_brl"]
            if preco_brl and r_price and abs(preco_brl - r_price) / max(preco_brl, r_price) <= 0.25:
                return row

    # Deduplicação cross-vendedor por texto específico idêntico (revendedores diferentes anunciando a mesma conta)
    norm_lt = re.sub(r"\s+", " ", strip_accents(lds_texto).strip().lower())
    generic_lt = any(g in norm_lt for g in ("ver album", "ver fotos", "nao especificado", "starters"))
    if len(norm_lt) >= 18 and not generic_lt:
        candidates = conn.execute("SELECT * FROM anuncios WHERE lower(lds_texto) = ? OR lds_texto = ?", (norm_lt, lds_texto.strip())).fetchall()
        for row in candidates:
            if album_url and row["album_url"] and row["album_url"] != album_url:
                continue
            if not _qtd_lds_compatible(row, qtd_lds):
                continue
            if not servers_compatible(row["servidor"], servidor):
                continue
            r_price = row["preco_brl"]
            if preco_brl is not None and r_price is not None and max(preco_brl, r_price) > 0:
                if abs(preco_brl - r_price) / max(preco_brl, r_price) <= 0.15:
                    return row
            elif preco_brl is None and r_price is None:
                return row

    # Fallback para posts sem LDs nomeados (ex: "8 LDs (ver album)" vs "8 LDs (4 Dark + 4 Light)")
    if not canon_lds and qtd_lds is not None and qtd_lds >= 4:
        candidates = conn.execute("SELECT * FROM anuncios WHERE qtd_lds = ?", (qtd_lds,)).fetchall()
    else:
        candidates = conn.execute("SELECT * FROM anuncios WHERE lds_canonicos = ?", (canon_json,)).fetchall()
    for row in candidates:
        if album_url and row["album_url"] and row["album_url"] != album_url:
            continue
        if not servers_compatible(row["servidor"], servidor):
            continue
        if not same_vendor(row["vendedores"], vendedor):
            continue
        if (row["qtd_lds"] or 0) != (qtd_lds or 0):
            continue
        max_tol = 0.20 if (not canon_lds and (qtd_lds or 0) >= 4) else 0.35
        if preco_brl is not None and row["preco_brl"] is not None:
            if abs(preco_brl - row["preco_brl"]) / max(preco_brl, row["preco_brl"], 1) <= max_tol:
                return row
        elif (row["obs_preco"] or "").strip().lower() == obs_preco.strip().lower():
            return row
    return None


def make_fingerprint(album_url: str, link_post: str, canon_lds: list[str], vendedor: str, servidor: str, qtd_lds: int | None, preco_brl, obs_preco: str, lds_texto: str = "") -> str:
    if album_url:
        return f"album:{album_url}"
    if link_post:
        ld_part = "|".join(canon_lds) if canon_lds else re.sub(r"[^a-z0-9]", "", strip_accents(lds_texto or obs_preco).lower())[:20]
        return f"link:{link_post}:{qtd_lds or 0}:{ld_part}"
    if len(canon_lds) >= 3:
        return f"lds3:{norm_server(servidor)}:{'|'.join(canon_lds)}"
    p_part = str(preco_brl if preco_brl is not None else obs_preco).strip().lower()
    return f"sig:{norm_vendor(vendedor)}:{norm_server(servidor)}:{qtd_lds or 0}:{'|'.join(canon_lds)}:{p_part}"


def detect_mid_incluso(item: dict, obs_preco: str) -> bool:
    if bool(item.get("mid_incluso")):
        return True
    hay = strip_accents(f"{obs_preco} {item.get('preco_texto') or ''}").lower()
    return any(k in hay for k in ("mid incluso", "com mid incluso", "ja com mid"))


def is_foreign(item: dict, preco_brl, obs_preco: str) -> bool:
    idioma = str(item.get("idioma") or "").strip().lower()
    moeda = str(item.get("moeda") or "").strip().upper()
    if idioma and not idioma.startswith("pt"):
        return True
    if moeda and moeda != "BRL":
        return True
    if moeda == "BRL" and idioma.startswith("pt"):
        return False
    obs_l = obs_preco.lower()
    return preco_brl is None and bool(re.search(r"(?<![a-z])\$|\busd\b|moeda externa|best offer|d[oó]lar", obs_l))


def sync_tiers_from_rows(conn: sqlite3.Connection, tier_rows: list[tuple[str, str, str]]) -> None:
    """Sincroniza edições manuais feitas pelo usuário na aba Tiers_LD do Excel."""
    for ld_name, tier, aliases in tier_rows:
        name = (ld_name or "").strip()
        t = (tier or "B").strip().upper()
        if not name or t not in TIER_WEIGHT:
            continue
        conn.execute(
            """INSERT INTO tier_lds (ld_canonico, tier, peso, aliases) VALUES (?, ?, ?, ?)
               ON CONFLICT(ld_canonico) DO UPDATE SET tier=excluded.tier, peso=excluded.peso, aliases=excluded.aliases""",
            (name, t, TIER_WEIGHT[t], (aliases or name.lower()).strip()),
        )
    conn.commit()
    recompute_all_tiers(conn)


def recompute_all_tiers(conn: sqlite3.Connection) -> None:
    tier_map, patterns = load_tier_dictionary(conn)
    rows = conn.execute("SELECT id, lds_texto, qtd_lds FROM anuncios").fetchall()
    for row in rows:
        canon_lds = extract_canonical_lds(row["lds_texto"] or "", patterns)
        tier_max, qtd_tier_s, has_luci = evaluate_lds_meta(canon_lds, row["lds_texto"] or "", row["qtd_lds"], tier_map)
        conn.execute(
            "UPDATE anuncios SET lds_canonicos = ?, tier_max = ?, qtd_tier_s = ?, tem_lucifer = ? WHERE id = ?",
            (json.dumps(canon_lds, ensure_ascii=False), tier_max, qtd_tier_s, int(has_luci), row["id"]),
        )
        conn.execute("DELETE FROM anuncio_lds WHERE anuncio_id = ?", (row["id"],))
        for ld in canon_lds:
            conn.execute("INSERT OR IGNORE INTO anuncio_lds (anuncio_id, ld_canonico) VALUES (?, ?)", (row["id"], ld))
    conn.commit()


def list_tiers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT ld_canonico, tier, aliases FROM tier_lds ORDER BY peso DESC, ld_canonico ASC").fetchall()


def row_is_latam(row: dict) -> bool:
    moeda = str(row.get("moeda") or "").strip().upper()
    obs = str(row.get("obs_preco") or "").upper()
    orig = str(row.get("origens") or row.get("origem") or "").upper()
    return moeda in ("MXN", "COP", "CLP", "ARS", "PEN") or "[LATAM" in obs or "LATAM" in orig


def row_is_foreign(row: dict) -> bool:
    if row_is_latam(row):
        return False
    moeda = str(row.get("moeda") or "").strip().upper()
    idioma = str(row.get("idioma") or "").strip().lower()
    if moeda and moeda != "BRL":
        return True
    if idioma and not idioma.startswith("pt"):
        return True
    return row.get("preco_brl") is None and "[DÓLAR / GRINGO]" in str(row.get("obs_preco") or "").upper()


DEFAULT_FX_TO_BRL = {
    "BRL": 1.0,
    "USD": 5.60,
    "EUR": 6.10,
    "MXN": 0.28,
    "COP": 0.00135,
    "CLP": 0.0058,
    "ARS": 0.0050,
    "PEN": 1.50,
}
USD_TO_BRL = DEFAULT_FX_TO_BRL["USD"]
G2G_PLATFORM_FACTOR = 0.88  # ~12% taxa média G2G / Eldorado
FX_WITHDRAW_SPREAD = 0.97   # ~3% spread/saque USD -> BRL
G2G_NET_FACTOR = round(G2G_PLATFORM_FACTOR * FX_WITHDRAW_SPREAD, 4)  # 0.8536 líquido efetivo
G2G_FLOOR_USD = {
    3: (30, 52),
    4: (41, 68),
    5: (75, 127),
    6: (185, 259),
    7: (260, 360),
    8: (350, 500),  # base 8 LDs (9+ soma incremento progressivo)
}
G2G_LUCIFER_DUO_USD = (55, 110)
STAGE_USD_WEIGHT = {"starter": 0.10, "mid": 0.35, "endgame": 0.68}
ELDORADO_SKRILL_FEE_PCT = 5.0
ELDORADO_SKRILL_FLAT_USD = 1.0
SKRILL_NUBANK_FX_RETENTION = 0.920


def calc_real_net_brl(gross_usd: float, usd_brl: float, fee_pct: float = 10.0) -> int:
    """Líquido real estimado no Nubank (calibrado na venda real US$ 399 -> R$ 1.773,82)."""
    if not gross_usd or gross_usd <= 0 or not usd_brl or usd_brl <= 0:
        return 0
    after_plat = float(gross_usd) * (1.0 - float(fee_pct) / 100.0)
    after_skrill = max(0.0, after_plat * (1.0 - ELDORADO_SKRILL_FEE_PCT / 100.0) - ELDORADO_SKRILL_FLAT_USD)
    return round(after_skrill * float(usd_brl) * SKRILL_NUBANK_FX_RETENTION)
SERVER_RESALE_FACTOR = {
    "global": 1.00,
    "europa": 0.85,
    "asia": 0.80,
    "": 0.90,
}


def get_fx_rates(conn: sqlite3.Connection | None = None) -> dict[str, float]:
    """Retorna taxas moeda -> BRL do cache diário em radar_meta (ou padrão seguro)."""
    rates = dict(DEFAULT_FX_TO_BRL)
    if conn is not None:
        raw = get_meta(conn, "fx_rates_json")
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    for k, v in parsed.items():
                        fv = to_num(v)
                        if fv and fv > 0:
                            rates[str(k).upper()] = float(fv)
            except Exception:
                pass
    return rates


def refresh_fx_rates(conn: sqlite3.Connection, force: bool = False, max_age_hours: int = 24) -> dict[str, float]:
    """Atualiza taxas de câmbio (1x por dia) via API pública sem chave, com fallback seguro."""
    if not force:
        last_s = get_meta(conn, "fx_rates_ts")
        if last_s:
            try:
                last_dt = datetime.strptime(last_s, "%Y-%m-%d %H:%M:%S")
                if (datetime.now() - last_dt) < timedelta(hours=max_age_hours):
                    return get_fx_rates(conn)
            except ValueError:
                pass
    rates = get_fx_rates(conn)
    try:
        req = urllib.request.Request(
            "https://open.er-api.com/v6/latest/BRL",
            headers={"User-Agent": "RadarContasSW/1.0"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        api_rates = payload.get("rates") if isinstance(payload, dict) else None
        if isinstance(api_rates, dict):
            updated = False
            for cur in ("USD", "EUR", "MXN", "COP", "CLP", "ARS", "PEN"):
                per_brl = to_num(api_rates.get(cur))
                if per_brl and per_brl > 0:
                    rates[cur] = round(1.0 / float(per_brl), 6)
                    updated = True
            if updated:
                set_meta(conn, "fx_rates_json", json.dumps(rates, ensure_ascii=False))
                set_meta(conn, "fx_rates_ts", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    except Exception:
        pass
    return rates


def is_latam_or_foreign(row: dict) -> bool:
    """Identifica contas vindas de grupos LATAM/gringos ou com moeda estrangeira."""
    if row_is_foreign(row):
        return True
    orig = str(row.get("origens") or "").lower()
    obs = str(row.get("obs_preco") or "").lower()
    moeda = str(row.get("moeda") or "BRL").strip().upper()
    return ("latam" in orig) or ("[latam" in obs) or (moeda not in ("", "BRL"))


def is_price_suspect(qtd_lds: int | None, price_brl: float | None, text: str = "") -> bool:
    """Detecta preços irrealmente baixos (ex.: velocidade de runa lida como R$ ou lixo de parser)."""
    if qtd_lds is None or price_brl is None or price_brl <= 0 or qtd_lds < 4:
        return False
    has_desapego = "desapego" in strip_accents(str(text or "")).lower()
    if qtd_lds == 4:
        return price_brl < (80 if has_desapego else 100)
    if qtd_lds == 5:
        return price_brl < (140 if has_desapego else 180)
    if qtd_lds == 6:
        return price_brl < 300
    if qtd_lds == 7:
        return price_brl < 420
    return price_brl < (75 * qtd_lds)


def mark_account_sold(
    conn: sqlite3.Connection, anuncio_id: int, motivo: str = "manual", preco_final: float | None = None
) -> dict | None:
    """Marca conta como vendida preservando o último preço como parâmetro de mercado."""
    row = conn.execute("SELECT * FROM anuncios WHERE id = ?", (anuncio_id,)).fetchone()
    if not row:
        return None
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    p_sold = preco_final if preco_final is not None else to_num(row["preco_brl"])
    conn.execute(
        "UPDATE anuncios SET status='vendido', vendido_em=?, vendido_motivo=?, preco_vendido_brl=?, discord_notificado=1 WHERE id=?",
        (now_s, motivo, p_sold, anuncio_id),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM anuncios WHERE id = ?", (anuncio_id,)).fetchone()
    return dict(updated) if updated else None


def reopen_account(conn: sqlite3.Connection, anuncio_id: int) -> bool:
    """Reabre conta marcada como vendida ou expirada para status ativo."""
    now_s = datetime.now().strftime("%d/%m/%Y %H:%M")
    cur = conn.execute(
        "UPDATE anuncios SET status='ativo', vendido_em='', vendido_motivo='', ultima_vez_visto=? "
        "WHERE id = ? AND status IN ('vendido', 'expirado')",
        (now_s, anuncio_id),
    )
    conn.commit()
    return cur.rowcount > 0


def expire_stale_accounts(conn: sqlite3.Connection, stale_hours: int = 168) -> int:
    """Marca contas ativas que pararam de ser repostadas há >= stale_hours como vendidas (sem_repost_Nd)."""
    cutoff = datetime.now() - timedelta(hours=max(1, int(stale_hours)))
    rows = conn.execute("SELECT id, ultima_vez_visto, primeira_vez_visto FROM anuncios WHERE status='ativo'").fetchall()
    to_mark: list[int] = []
    for r in rows:
        dt = _parse_dt(r["ultima_vez_visto"] or r["primeira_vez_visto"] or "")
        if dt != datetime.min and dt <= cutoff:
            to_mark.append(int(r["id"]))
    if not to_mark:
        return 0
    days = max(1, round(int(stale_hours) / 24))
    motivo = f"sem_repost_{days}d"
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.executemany(
        "UPDATE anuncios SET status='vendido', vendido_em=?, vendido_motivo=?, "
        "preco_vendido_brl=COALESCE(preco_vendido_brl, preco_brl), discord_notificado=1 "
        "WHERE id=? AND status='ativo'",
        [(now_s, motivo, aid) for aid in to_mark],
    )
    conn.commit()
    return len(to_mark)


def migrate_expired_to_sold(conn: sqlite3.Connection, force: bool = False) -> int:
    """Migração one-shot: converte contas legadas status='expirado' em status='vendido' (sem_repost_Nd)."""
    if not force and get_meta(conn, "migrate_expired_to_sold_v1") == "done":
        return 0
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        """UPDATE anuncios
           SET status='vendido',
               vendido_em=COALESCE(NULLIF(vendido_em, ''), ?),
               vendido_motivo=CASE
                   WHEN COALESCE(vendido_motivo, '') LIKE 'expirado_%' THEN REPLACE(vendido_motivo, 'expirado_', 'sem_repost_')
                   WHEN COALESCE(vendido_motivo, '')='' THEN 'sem_repost_7d'
                   ELSE vendido_motivo
               END,
               preco_vendido_brl=COALESCE(preco_vendido_brl, preco_brl),
               discord_notificado=1
           WHERE status='expirado'""",
        (now_s,),
    )
    changed = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    set_meta(conn, "migrate_expired_to_sold_v1", "done")
    conn.commit()
    return changed


def estimate_mid_fee_brl(price_brl: float, mid_incluso: bool) -> int:
    """Estima taxa de middleman na compra em BRL: 10% do valor (mínimo R$ 15) quando não incluso."""
    if mid_incluso or price_brl <= 0:
        return 0
    return max(15, round(price_brl * 0.10))


LUCIFER_SS_PARTNERS = {"Nephthys", "Maximillian", "Asima"}
LUCIFER_SPLUS_PARTNERS = {"Zerath", "Ragdoll", "Giana", "Lora", "Tian Lang", "Han", "Wedjat"}
LUCIFER_S_PARTNERS = {
    "Veronica", "Nicki", "Yeonhong", "Julianne", "Kovarci", "Giselle",
    "Talisman", "Sylvia", "Pontos", "Wolyung", "51LV3R", "Trinity",
    "N1X", "Velaska", "Dark Stark", "Frieren Dark", "Frieren Light",
    "Gandalf Light", "Gandalf Dark", "Kassandra Dark", "Laima", "Kiara",
}
GOD_TIER_LUCIFER_MEGA = LUCIFER_SS_PARTNERS | LUCIFER_SPLUS_PARTNERS
GOD_TIER_LUCIFER_HIGH = LUCIFER_S_PARTNERS
LUCIFER_FLOOR_USD: dict[int, tuple[int, int]] = {
    2: (110, 145),
    3: (165, 215),
    4: (220, 285),
    5: (290, 370),
    6: (365, 460),
    7: (435, 540),
    8: (510, 630),
}
LUCIFER_COMBO_FLOOR_USD: dict[str, dict[int, tuple[int, int]]] = {
    "ss": {2: (255, 325), 3: (325, 405), 4: (375, 470), 5: (430, 540)},
    "splus": {2: (210, 275), 3: (265, 345), 4: (325, 415), 5: (380, 480)},
    "s": {2: (155, 205), 3: (215, 275), 4: (275, 350), 5: (335, 425)},
    "solo": LUCIFER_FLOOR_USD,
    # Compatibilidade com codigo legado
    "mega": {2: (255, 325), 3: (325, 405), 4: (375, 470), 5: (430, 540)},
    "high": {2: (155, 205), 3: (215, 275), 4: (275, 350), 5: (335, 425)},
}
LUCIFER_ADDITIVE_PREMIUM: dict[str, int] = {
    "ss": 160,
    "splus": 135,
    "s": 115,
    "solo": 95,
}
_COMBO_TEXT_ALIASES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bnephth?ys\b|\bneph\b"), "Nephthys"),
    (re.compile(r"\bmaximill?ian\b|\bmaxmillian\b"), "Maximillian"),
    (re.compile(r"\basima\b"), "Asima"),
    (re.compile(r"\bzerath\b"), "Zerath"),
    (re.compile(r"\bragdoll?\b"), "Ragdoll"),
    (re.compile(r"\blora\b"), "Lora"),
    (re.compile(r"\btian\s*lang\b"), "Tian Lang"),
    (re.compile(r"\bgiana\b"), "Giana"),
    (re.compile(r"\bhan\b"), "Han"),
    (re.compile(r"\bwedj[ae]t\b"), "Wedjat"),
    (re.compile(r"\bnick[iy]\b"), "Nicki"),
    (re.compile(r"\bveronica\b"), "Veronica"),
    (re.compile(r"\byeonhong\b"), "Yeonhong"),
    (re.compile(r"\bjuliann?e\b"), "Julianne"),
    (re.compile(r"\bkovarci\b"), "Kovarci"),
    (re.compile(r"\bgiselle\b"), "Giselle"),
    (re.compile(r"\btalism[aã]n?\b"), "Talisman"),
    (re.compile(r"\bsylvia\b"), "Sylvia"),
    (re.compile(r"\bwoll?yung\b"), "Wolyung"),
    (re.compile(r"\b51lv3r\b|\bs1lv3r\b"), "51LV3R"),
    (re.compile(r"\btrinity\b"), "Trinity"),
    (re.compile(r"\bn1x\b"), "N1X"),
    (re.compile(r"\bvelaska\b|\bvaleska\b"), "Velaska"),
    (re.compile(r"\bdark\s*stark\b|\bstark\s*dark\b"), "Dark Stark"),
    (re.compile(r"\bfrieren\s*dark\b|\bdark\s*frieren\b"), "Frieren Dark"),
    (re.compile(r"\bfrieren\s*light\b|\blight\s*frieren\b"), "Frieren Light"),
    (re.compile(r"\bgandalf\s*light\b|\blight\s*gandalf\b"), "Gandalf Light"),
    (re.compile(r"\bgandalf\s*dark\b|\bdark\s*gandalf\b"), "Gandalf Dark"),
    (re.compile(r"\blaima\b"), "Laima"),
    (re.compile(r"\bkiara\b"), "Kiara"),
]


def _extract_lucifer_partners(row: dict) -> tuple[bool, set[str]]:
    canon = set(_parse_canon_lds(row.get("lds_canonicos")))
    txt_norm = strip_accents(str(row.get("lds_texto") or "")).lower()
    has_luci = bool(row.get("tem_lucifer")) or ("Lucifer" in canon) or bool(re.search(r"\bluci(?:fer)?\b|light\s*demon", txt_norm))
    if not has_luci:
        return False, set()
    found = set(canon)
    for pat, cname in _COMBO_TEXT_ALIASES:
        if pat.search(txt_norm):
            found.add(cname)
    found.discard("Lucifer")
    return True, found


def detect_lucifer_combo_v4(row: dict) -> tuple[str, list[str]]:
    """Classifica combo com Lúcifer em 'ss', 'splus', 's', 'solo' (ou '' sem Lúcifer)."""
    has_luci, found = _extract_lucifer_partners(row)
    if not has_luci:
        return "", []
    ss_hits = sorted(found & LUCIFER_SS_PARTNERS)
    if ss_hits:
        return "ss", ss_hits
    splus_hits = sorted(found & LUCIFER_SPLUS_PARTNERS)
    if splus_hits:
        return "splus", splus_hits
    s_hits = sorted(found & LUCIFER_S_PARTNERS)
    if s_hits:
        return "s", s_hits
    return "solo", []


def detect_lucifer_combo(row: dict) -> tuple[str, list[str]]:
    """Identifica combos God-Tier com Lúcifer ('mega', 'high' ou '') mantendo compatibilidade com alertas."""
    c_v4, partners = detect_lucifer_combo_v4(row)
    if c_v4 in ("ss", "splus"):
        return "mega", partners
    if c_v4 == "s":
        return "high", partners
    return "", []


def g2g_floor_for_lds(qtd_lds: int | None, has_lucifer: bool = False) -> tuple[int, int] | None:
    if qtd_lds is None:
        return None
    q = int(qtd_lds)
    if q == 2:
        return G2G_LUCIFER_DUO_USD if has_lucifer else None
    if q < 2:
        return None
    if q <= 8:
        return G2G_FLOOR_USD.get(q)
    extra = min(q - 8, 8)
    return (350 + extra * 38, 500 + extra * 55)


# =====================================================================
# Radar SW Intelligence v3: Matriz Veterana LD, Swift 0.25x, Collab vs SW
# =====================================================================
SWIFT_CARRIER_BASE: dict[str, int] = {
    "kabilla": 120, "lora": 120, "ethna": 119, "woonsa": 118,
    "triton": 116, "yeonhong": 116, "eshir": 115, "sekhmet": 114,
    "bernard": 111, "craig": 106, "moore": 105, "sagar": 105,
    "clara": 103, "chiwu": 103, "bastet": 99, "tiana": 96,
}
_SWIFT_CARRIER_RE = re.compile(
    r"(?:swi?ft|spd|speed)[^\n]{0,30}?\b(" + "|".join(SWIFT_CARRIER_BASE) + r")\b|"
    r"\b(" + "|".join(SWIFT_CARRIER_BASE) + r")\b[^\n]{0,25}?(?:swi?ft|spd|speed|\+\s*\d{3})",
    re.I,
)
_SWIFT_NUM_RE = re.compile(r"(?:swi?ft|sw\b|spd|max\s*spd|top\s*speed)[^\n]{0,18}?\+?(\d{3})", re.I)

# Queridinhos da comunidade: nunca rebaixar por queda temporaria de win-rate na RTA
FAN_FAVORITE_LDS: set[str] = {
    "Lucifer", "Zerath", "Nephthys", "Maximillian", "Ragdoll",
    "Giana", "Lora", "Asima", "Tian Lang", "Han", "Wedjat",
}

TIER_DEFAULT_WEIGHT: dict[str, float] = {
    "SSS": 3.50,
    "SS": 2.80,
    "S+": 2.35,
    "S": 1.85,
    "A": 1.25,
    "B": 0.75,
    "C": 0.45,
}
_JSON_TIER_MAP_CACHE: dict[str, str] | None = None


def _get_json_tier_map() -> dict[str, str]:
    global _JSON_TIER_MAP_CACHE
    if _JSON_TIER_MAP_CACHE is not None:
        return _JSON_TIER_MAP_CACHE
    out: dict[str, str] = {}
    p = Path(__file__).resolve().parent / "tiers_ld.json"
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(data, list):
                for x in data:
                    if isinstance(x, dict) and x.get("ld"):
                        out[str(x["ld"])] = str(x.get("tier") or "B").upper()
        except Exception:
            pass
    for ld_n, tier_n, _ in DEFAULT_TIERS:
        out.setdefault(ld_n, tier_n)
    _JSON_TIER_MAP_CACHE = out
    return out


LD_MARKET_WEIGHT: dict[str, float] = {
    "Lucifer": 3.50,
    "Nephthys": 2.80, "Maximillian": 2.80, "Asima": 2.80,
    "Zerath": 2.35, "Ragdoll": 2.35, "Giana": 2.35, "Lora": 2.35,
    "Tian Lang": 2.35, "Han": 2.35, "Wedjat": 2.35,
    "Veronica": 1.90, "Nicki": 1.90, "Yeonhong": 1.90, "Julianne": 1.90,
    "Kovarci": 1.85, "Giselle": 1.85, "Talisman": 1.85, "Sylvia": 1.85,
    "Pontos": 1.80, "Wolyung": 1.80, "51LV3R": 1.80, "Trinity": 1.80,
    "N1X": 1.80, "Velaska": 1.80, "Dark Stark": 1.80,
    "Frieren Dark": 1.80, "Frieren Light": 1.80, "Gandalf Light": 1.80,
    "Gandalf Dark": 1.70, "Kassandra Dark": 1.70,
    "Artamiel": 1.30, "Beelzebub": 1.30, "Oberon": 1.30, "Pater": 1.30,
    "Berghild": 1.30, "Narsha": 1.30, "Valantis": 1.30, "Kiki": 1.25,
    "Shun": 1.25, "Ongyouki": 1.25, "Akroma": 1.25, "Cadiz": 1.25,
    "Eleanor": 1.25, "Douman": 1.25, "Shan": 1.25, "Seimei": 1.25,
    "Craig": 1.25, "Audrey": 1.20, "Kiara": 1.45, "Herteit": 1.20,
    "Laima": 1.85, "Trix": 0.75,
    "Mi Ying": 1.20, "Woonsa": 1.20, "Zeratu": 1.20, "Nigong": 1.15,
    "Elenoa": 1.15, "Daniel": 1.10, "Vancliffe": 1.05, "Destiny": 1.05,
    "Gojo Light": 1.25, "Gojo Dark": 1.20, "Tanjiro Light": 1.20,
    "Rahul": 0.35, "Hanwul": 0.45, "Valdemar": 0.45, "Rick": 0.45,
    "Maya": 0.45, "Ariana": 0.45, "Ella": 0.45, "Jaara": 0.50,
    "Lydia": 0.50, "Christine": 0.45, "Dorothy": 0.45, "Thebae": 0.45,
    "Shazam": 0.50, "Celia": 0.50, "Gurkha": 0.45, "Salah": 0.45,
    "Ritsu": 0.45, "Son Zhang Lao": 0.45, "Manannan": 0.50,
    "Isis": 0.55, "Fermion": 0.50, "Benedict": 0.45, "Elena": 0.45,
}
LD_SPEED_LEAD_BONUS: dict[str, float] = {
    "51LV3R": 0.45, "Trinity": 0.40, "Nephthys": 0.35, "Wedjat": 0.35,
    "Pontos": 0.30, "Wolyung": 0.30, "Sylvia": 0.30, "Kiara": 0.30, "Han": 0.25,
}
_ORIGINAL_COLLAB_RE = re.compile(r"\(\s*collab\s*\)|\bcollab\b", re.I)
_SW_VERSION_RE = re.compile(r"\(\s*sw\s*\)|\bvers[aã]o\s+sw\b|\bsw\s+version\b", re.I)
_EXPLICIT_COLLAB_CNT_RE = re.compile(r"\b([1-6])\s*(?:de\s+)?(?:vers[õo]es?\s+de\s+)?collabs?\b", re.I)


def extract_swift_from_text(text: str) -> int | None:
    """Extrai maior valor de +SPD Swift entre 180 e 260 de um título ou descrição."""
    hits = [int(x) for x in _SWIFT_NUM_RE.findall(text or "") if 180 <= int(x) <= 260]
    return max(hits) if hits else None


def normalize_swift_base100(swift_max: int | None, text: str = "") -> int | None:
    """Converte +SPD Swift pela formula real do SW: bonus Swift = +25% da base speed."""
    if swift_max is None:
        return None
    val = int(swift_max)
    if val < 150 or val > 280:
        return val
    low = strip_accents(str(text or "")).lower()
    # Ignora se ja informar "base 100" explicitamente
    if "base 100" in low or "b100" in low:
        return val
    m = _SWIFT_CARRIER_RE.search(low)
    if m:
        carrier = (m.group(1) or m.group(2) or "").lower()
        base_spd = SWIFT_CARRIER_BASE.get(carrier)
        if base_spd is not None:
            delta = round(0.25 * (base_spd - 100))
            return val - delta
    return val


def count_original_collabs(text: str) -> int:
    """Conta Collabs originais (ignora versoes (SW) e contrapartes nativas Rick/Valdemar)."""
    raw = str(text or "")
    if not raw:
        return 0
    m_exp = _EXPLICIT_COLLAB_CNT_RE.search(raw)
    explicit_cnt = int(m_exp.group(1)) if m_exp else 0

    paren_orig = len(re.findall(r"\(\s*collab\s*\)", raw, re.I))
    if paren_orig > 0:
        return max(explicit_cnt, paren_orig)

    # Conta segmentos separados que citam collab sem "(SW)" / "versao sw"
    seg_orig = 0
    for seg in re.split(r"[,+/\n;|•]+", raw):
        if _ORIGINAL_COLLAB_RE.search(seg) and not _SW_VERSION_RE.search(seg):
            if re.search(r"\b(?:rick|valdemar|skin\s+collab)\b", seg, re.I):
                continue
            seg_orig += 1
    if seg_orig > 0:
        return max(explicit_cnt, min(seg_orig, 4))
    return explicit_cnt


def compute_ld_quality_score(canon_lds: list[str], qtd_lds: int | None, text: str = "") -> float:
    """Score medio ponderado de TODOS os LDs da conta (tiers SSS->C, speed lead e collab original)."""
    q = max(1, int(qtd_lds)) if qtd_lds and qtd_lds > 0 else max(1, len(canon_lds or []))
    low = strip_accents(str(text or "")).lower()
    if not canon_lds:
        if "lucifer" in low or "light demon" in low:
            return round(3.50 / max(1, q) + 0.55 * max(0, q - 1) / max(1, q), 3)
        return 0.55

    tmap = _get_json_tier_map()
    used_slots = 0
    total = 0.0
    for ld in canon_lds[:q]:
        w = LD_MARKET_WEIGHT.get(ld)
        if w is None:
            w = TIER_DEFAULT_WEIGHT.get(tmap.get(ld, "B"), 0.75)
        total += w + LD_SPEED_LEAD_BONUS.get(ld, 0.0)
        used_slots += 1
    if "kassandra" in low and not _SW_VERSION_RE.search(low) and "dark kassandra" in low:
        total += 0.30
    # Slots nao nomeados ("ver album") recebem peso conservador (0.55)
    rem = max(0, q - used_slots)
    total += rem * 0.55

    collab_orig = count_original_collabs(text)
    total += 0.45 * min(2, collab_orig)
    return round(total / float(q), 3)


def _bucket_intl_offers(intl_offers: list[dict] | None) -> dict[tuple[str, int], list[dict]]:
    buckets: dict[tuple[str, int], list[dict]] = {}
    for off in intl_offers or []:
        srv = norm_server(str(off.get("servidor") or "Global")) or "global"
        q = to_int(off.get("qtd_lds"))
        if q is None or q <= 0:
            continue
        buckets.setdefault((srv, q), []).append(off)
    return buckets


def _weighted_quantile(pairs: list[tuple[float, float]], q: float) -> float:
    """Quantil ponderado em lista de (valor, peso)."""
    valid = sorted(((float(v), max(0.05, float(w))) for v, w in pairs), key=lambda x: x[0])
    if not valid:
        return 0.0
    total_w = sum(w for _, w in valid)
    target = total_w * max(0.0, min(1.0, q))
    acc = 0.0
    for v, w in valid:
        acc += w
        if acc >= target:
            return v
    return valid[-1][0]


_TURNOVER_WEIGHT = {
    "sumiu_rapido": 3.0,
    "sumiu": 1.5,
    "ativa": 1.0,
    "encalhada": 0.25,
}


def compute_ld_quantity_floor(
    intl_offers_or_buckets: list[dict] | dict | None,
    srv: str,
    qtd: int | None,
    has_lucifer: bool = False,
) -> dict:
    """Calcula menor preco real (piso anti-inflacao) por (servidor, qtd_lds, has_lucifer)."""
    empty = {
        "min_real_usd": None,
        "fast_p20_usd": None,
        "patient_p35_usd": None,
        "cheapest_links": [],
        "sample_count": 0,
    }
    if not intl_offers_or_buckets or not qtd or qtd < 2:
        return empty
    ns = norm_server(srv or "")
    srv_target = ns if ns in ("global", "europa", "asia") else "global"
    target_luci = bool(has_lucifer)

    def _gather(deltas: tuple[int, ...]) -> list[tuple[float, float, dict]]:
        if isinstance(intl_offers_or_buckets, dict):
            raw_list: list[dict] = []
            for dq in deltas:
                raw_list.extend(intl_offers_or_buckets.get((srv_target, qtd + dq)) or [])
        else:
            raw_list = [
                o for o in intl_offers_or_buckets
                if (norm_server(str(o.get("servidor") or "Global")) or "global") == srv_target
                and o.get("qtd_lds") is not None
                and (int(o["qtd_lds"]) - qtd) in deltas
            ]
        out: list[tuple[float, float, dict]] = []
        for off in raw_list:
            off_q = to_int(off.get("qtd_lds"))
            off_p = to_num(off.get("price_usd"))
            if not off_q or not off_p or off_p <= 0:
                continue
            if bool(off.get("tem_lucifer")) != target_luci:
                continue
            plat = str(off.get("plataforma") or "Eldorado")
            plat_eq = 0.90 if plat == "PlayerAuctions" else 1.0
            scaled_usd = float(off_p) * ((qtd / float(off_q)) ** 0.85 if off_q != qtd else 1.0) * plat_eq
            st = str(off.get("status") or "ativa")
            w = _TURNOVER_WEIGHT.get(st, 1.0) * (1.2 if off_q == qtd else 0.7)
            out.append((round(scaled_usd, 2), round(w, 3), {
                "plataforma": plat,
                "servidor": off.get("servidor") or "Global",
                "qtd_lds": off_q,
                "price_usd": round(float(off_p), 2),
                "eld_eq_usd": round(scaled_usd, 2),
                "status": st,
                "days_alive": round(float(off.get("days_alive") or 0.0), 1),
                "title": str(off.get("title") or "")[:130],
                "url": str(off.get("url") or ""),
                "seller": str(off.get("seller") or ""),
            }))
        return out

    items = _gather((0,))
    if len(items) < 3:
        items = _gather((-1, 0, 1))
    if not items:
        return empty

    items.sort(key=lambda x: x[0])
    # Descarta outliers extremos de queima/isca (< 50% do 3o menor preco)
    if len(items) >= 4:
        ref_3rd = items[2][0]
        filtered = [x for x in items if x[0] >= 0.50 * ref_3rd]
        if len(filtered) >= 2:
            items = filtered

    # Ignora loja propria (alez-store), clones de mesma conta e lixo ("no email", fusoes gratis)
    junk_re = re.compile(r"\bno\s+email\b|\bveromos\b|\beirgar\b|\bfran\b|\bloren\b", re.I)
    clean_items = [
        x for x in items
        if "alez-store" not in str(x[2].get("seller") or "").lower()
        and not junk_re.search(str(x[2].get("title") or ""))
    ]
    if len(clean_items) >= 2:
        items = clean_items

    dedup_items: list[tuple[float, float, dict]] = []
    for it in items:
        p = it[0]
        if any(abs(p - prev[0]) / max(1.0, prev[0]) < 0.08 and (it[2]["title"][:28].lower() == prev[2]["title"][:28].lower()) for prev in dedup_items):
            continue
        dedup_items.append(it)
    if len(dedup_items) >= 2:
        items = dedup_items

    prices = [x[0] for x in items]
    top_n = prices[:3] if len(prices) >= 3 else prices[:1]
    min_real = round(sum(top_n) / float(len(top_n)), 1)
    w_pairs = [(x[0], x[1]) for x in items]
    fast_p20 = round(_weighted_quantile(w_pairs, 0.20), 1)
    patient_p35 = round(_weighted_quantile(w_pairs, 0.35), 1)
    return {
        "min_real_usd": min_real,
        "fast_p20_usd": fast_p20,
        "patient_p35_usd": patient_p35,
        "cheapest_links": [x[2] for x in items[:3]],
        "sample_count": len(items),
    }


def match_intl_comps(
    row: dict,
    intl_offers_or_buckets: list[dict] | dict | None,
    max_comps: int = 12,
) -> dict:
    """Seleciona concorrentes reais (Eldorado + PA) competitivos e calcula percentis de giro rapido (P15/P20/P35)."""
    empty = {
        "comps": [], "eld_p15": None, "eld_p20": None, "eld_p25": None,
        "eld_p35": None, "eld_p50": None, "eld_p75": None, "raw_count": 0, "effective_n": 0,
    }
    if not intl_offers_or_buckets:
        return empty
    qtd = to_int(row.get("qtd_lds"))
    if not qtd or qtd < 2:
        return empty
    ns = norm_server(row.get("servidor") or "")
    srv_targets = (ns,) if ns in ("global", "europa", "asia") else ("global",)
    canon_set = set(_parse_canon_lds(row.get("lds_canonicos")))
    has_luci = bool(row.get("tem_lucifer")) or ("Lucifer" in canon_set)
    row_ld_q = compute_ld_quality_score(sorted(canon_set), qtd, str(row.get("lds_texto") or ""))

    if isinstance(intl_offers_or_buckets, dict):
        candidates: list[dict] = []
        for s_t in srv_targets:
            for dq in (-1, 0, 1):
                candidates.extend(intl_offers_or_buckets.get((s_t, qtd + dq)) or [])
    else:
        candidates = [
            o for o in intl_offers_or_buckets
            if (norm_server(str(o.get("servidor") or "Global")) or "global") in srv_targets
            and o.get("qtd_lds") is not None
            and abs(int(o["qtd_lds"]) - qtd) <= 1
        ]

    if not candidates:
        return empty

    scored: list[tuple[float, float, float, dict]] = []
    for off in candidates:
        off_q = to_int(off.get("qtd_lds"))
        off_p = to_num(off.get("price_usd"))
        if not off_q or not off_p or off_p <= 0:
            continue
        # Separa estritamente contas COM vs SEM Lucifer em qualquer qtd de LDs
        off_luci = bool(off.get("tem_lucifer"))
        if has_luci != off_luci:
            continue
        off_canons = set(off.get("lds_canon") or _parse_canon_lds(off.get("lds_canonicos")))
        overlap = len((canon_set & off_canons) - {"Lucifer"})
        sim = 62.0 if off_q == qtd else 20.0
        if has_luci and off_luci:
            sim += 30.0
        sim += 18.0 * min(overlap, 3)
        off_ld_q = float(off.get("ld_quality_score") or 0.70)
        q_diff = abs(off_ld_q - row_ld_q)
        sim += max(-18.0, 22.0 - q_diff * 28.0)
        if sim < 28.0:
            continue

        plat = str(off.get("plataforma") or "Eldorado")
        # Converte PA -> equivalente Eldorado para não distorcer venda rápida
        plat_eq = 0.90 if plat == "PlayerAuctions" else 1.0
        scaled_usd = float(off_p) * ((qtd / float(off_q)) ** 0.85 if off_q != qtd else 1.0) * plat_eq
        st = str(off.get("status") or "ativa")
        t_w = _TURNOVER_WEIGHT.get(st, 1.0)
        weight = t_w * (1.3 if off_q == qtd else 0.65) * (1.0 + 0.20 * min(overlap, 2))
        scored.append((sim, round(scaled_usd, 2), round(weight, 3), {
            "plataforma": plat,
            "servidor": off.get("servidor") or "Global",
            "qtd_lds": off_q,
            "price_usd": round(float(off_p), 2),
            "eld_eq_usd": round(scaled_usd, 2),
            "status": st,
            "days_alive": round(float(off.get("days_alive") or 0.0), 1),
            "title": str(off.get("title") or "")[:130],
            "url": str(off.get("url") or ""),
            "seller": str(off.get("seller") or ""),
            "overlap": overlap,
            "weight": round(weight, 2),
        }))

    if not scored:
        return empty

    # Prioriza mesma faixa de qtd, qualidade similar e PREÇO COMPETITIVO (evita viés de vitrine cara encalhada)
    same_q_pool = [x for x in scored if x[3]["qtd_lds"] == qtd]
    pool = same_q_pool if len(same_q_pool) >= max(4, min(8, len(scored))) else scored
    pool.sort(key=lambda x: (-round(x[0] / 12.0), x[1]))
    top = pool[:max_comps]

    # Remove outliers extremos de queima (<0.60x) e encalhe (>1.85x) quando ha amostra >= 4
    w_pairs = [(x[1], x[2]) for x in top]
    if len(top) >= 4:
        med0 = _weighted_quantile(w_pairs, 0.50)
        filtered = [x for x in top if (0.60 * med0) <= x[1] <= (1.85 * med0)]
        if len(filtered) >= 2:
            top = filtered
            w_pairs = [(x[1], x[2]) for x in top]

    top_sorted_price = sorted(top, key=lambda x: x[1])
    eld_p15 = round(_weighted_quantile(w_pairs, 0.15), 1)
    eld_p20 = round(_weighted_quantile(w_pairs, 0.20), 1)
    eld_p25 = round(_weighted_quantile(w_pairs, 0.25), 1)
    eld_p35 = round(_weighted_quantile(w_pairs, 0.35), 1)
    eld_p50 = round(_weighted_quantile(w_pairs, 0.50), 1)
    eld_p75 = round(_weighted_quantile(w_pairs, 0.75), 1)
    top_comps = [x[3] for x in top_sorted_price[:5]]
    return {
        "comps": top_comps,
        "eld_p15": eld_p15,
        "eld_p20": eld_p20,
        "eld_p25": eld_p25,
        "eld_p35": eld_p35,
        "eld_p50": eld_p50,
        "eld_p75": eld_p75,
        "raw_count": len(scored),
        "effective_n": len(top),
    }


def estimate_resale_margin(
    row: dict,
    fx_rates: dict[str, float] | None = None,
    floor_overrides: dict[int, tuple[int, int]] | None = None,
    intl_offers: list[dict] | dict | None = None,
) -> dict | None:
    """Estima giro realista Eldorado (líquido real Nubank): v4 anti-inflação + motor dedicado Lúcifer + tiers SSS->C."""
    qtd = to_int(row.get("qtd_lds"))
    canon_lds_list = _parse_canon_lds(row.get("lds_canonicos"))
    lds_raw_txt = str(row.get("lds_texto") or "")
    pvp_raw_txt = str(row.get("pvp_extras") or "")
    runas_raw_txt = str(row.get("runas_speed") or "")
    full_txt = f"{lds_raw_txt} {runas_raw_txt} {pvp_raw_txt}".strip()
    full_low = strip_accents(full_txt).lower()
    luci = bool(row.get("tem_lucifer")) or ("Lucifer" in canon_lds_list) or bool(re.search(r"\bluci(?:fer)?\b|light\s*demon", full_low))
    pair = g2g_floor_for_lds(qtd, has_lucifer=luci)
    if not pair or qtd is None:
        return None
    if not luci and floor_overrides and qtd in floor_overrides:
        pair = floor_overrides[qtd]

    usd_brl = float((fx_rates or DEFAULT_FX_TO_BRL).get("USD", USD_TO_BRL))
    ns = norm_server(row.get("servidor") or "")
    srv_factor = SERVER_RESALE_FACTOR.get(ns, 0.90)
    srv_lbl = "Global" if ns == "global" else "Europa" if ns == "europa" else "Ásia" if ns == "asia" else "N/I"

    sw_raw = to_int(row.get("swift_max")) or extract_swift_from_text(full_txt)
    sw_b100 = normalize_swift_base100(sw_raw, full_txt)
    collab_orig = count_original_collabs(full_txt)

    estagio_raw = (
        row.get("estagio")
        or infer_stage(lds_raw_txt, pvp_raw_txt, sw_b100)
    ).strip()
    estagio_key = estagio_raw.lower() if estagio_raw.lower() in STAGE_USD_WEIGHT else "mid"
    estagio_lbl = "Starter" if estagio_key == "starter" else "Endgame" if estagio_key == "endgame" else "Mid"

    lds_txt_low = strip_accents(lds_raw_txt).lower()
    is_anon = (not canon_lds_list and not luci) or ("ver album" in lds_txt_low and not canon_lds_list and not luci)

    ld_quality = compute_ld_quality_score(canon_lds_list, qtd, full_txt)
    tmap = _get_json_tier_map()
    tier_breakdown = [
        {"ld": ld, "tier": tmap.get(ld, "B")}
        for ld in sorted(canon_lds_list, key=lambda n: (-TIER_RANK.get(tmap.get(n, "B"), 1), n))
    ]

    # Bônus moderado de runas (Swift base 100 corrigido 0.25x!)
    rune_bonus = 1.0
    bonus_tags: list[str] = []
    if sw_b100 is not None and sw_b100 >= 225:
        rune_bonus += 0.08 if ld_quality >= 0.95 else 0.04
        bonus_tags.append(f"Swift {sw_b100}b100")
    elif sw_b100 is not None and sw_b100 >= 215:
        rune_bonus += 0.04 if ld_quality >= 0.95 else 0.02
        bonus_tags.append(f"Swift {sw_b100}b100")
    rune_bonus = min(rune_bonus, 1.10)
    if collab_orig >= 1:
        bonus_tags.append(f"{collab_orig}×Collab")

    stage_adj = -0.06 if estagio_key == "starter" else (0.06 if estagio_key == "endgame" else 0.0)

    combo_tier, combo_partners = detect_lucifer_combo(row)
    combo_v4, combo_v4_partners = detect_lucifer_combo_v4(row)

    row_for_match = dict(row)
    row_for_match["tem_lucifer"] = int(luci)
    q_floor = compute_ld_quantity_floor(intl_offers, ns or "global", qtd, has_lucifer=luci) if intl_offers else {
        "min_real_usd": None, "fast_p20_usd": None, "patient_p35_usd": None, "cheapest_links": [], "sample_count": 0,
    }
    match_res = match_intl_comps(row_for_match, intl_offers) if intl_offers else {
        "comps": [], "eld_p15": None, "eld_p20": None, "eld_p25": None, "eld_p35": None, "eld_p50": None, "eld_p75": None, "raw_count": 0, "effective_n": 0,
    }
    eff_n = int(match_res["effective_n"] or 0)

    if luci:
        # ====== CAMINHO B: MOTOR DEDICADO DE LÚCIFER (CATEGORIA PRÓPRIA EQUILIBRADA) ======
        luci_srv = 1.00 if ns == "global" else (0.85 if ns == "europa" else (0.78 if ns == "asia" else 0.90))
        q_key = min(qtd, 5) if combo_v4 in ("ss", "splus", "s") else min(max(qtd, 2), 8)
        lpair = LUCIFER_COMBO_FLOOR_USD.get(combo_v4, LUCIFER_FLOOR_USD).get(q_key)
        if not lpair:
            extra_q = max(0, qtd - 8)
            lpair = (510 + extra_q * 48, 630 + extra_q * 60)

        m_floor = lpair[0] * luci_srv
        m_ceil = lpair[1] * luci_srv
        # Para 5+ LDs com Lúcifer: garante prêmio aditivo sobre o piso comum com trava anti-clone
        if qtd >= 5:
            q_floor_common = compute_ld_quantity_floor(intl_offers, ns or "global", qtd, has_lucifer=False) if intl_offers else {"min_real_usd": None, "sample_count": 0}
            static_common = float(pair[0]) * luci_srv
            if q_floor_common.get("sample_count", 0) >= 3 and q_floor_common.get("min_real_usd"):
                raw_common = float(q_floor_common["min_real_usd"])
                common_anchor = max(static_common * 0.72, min(static_common * 1.28, raw_common))
                if ns == "europa" and intl_offers:
                    gf = compute_ld_quantity_floor(intl_offers, "global", qtd, has_lucifer=False)
                    if gf.get("sample_count", 0) >= 5 and gf.get("min_real_usd"):
                        common_anchor = min(common_anchor, float(gf["min_real_usd"]) * 0.95)
            else:
                common_anchor = static_common
            add_prem = LUCIFER_ADDITIVE_PREMIUM.get(combo_v4, 95) * luci_srv
            add_floor = common_anchor + add_prem
            m_floor = max(m_floor, add_floor)
            m_ceil = max(m_ceil, add_floor * 1.22)

        m_mid = m_floor + (m_ceil - m_floor) * 0.55
        if rune_bonus > 1.0 or stage_adj != 0.0:
            mult_r = max(0.92, min(1.12, rune_bonus + stage_adj * 0.8))
            m_floor *= mult_r
            m_mid *= mult_r
            m_ceil *= mult_r

        # Bônus discreto de liquidez para sinergia Lúcifer + Leo (+5% cap +US$ 20)
        if re.search(r"\bleo\b", full_low):
            leo_add = min(20.0, m_mid * 0.05)
            m_floor += leo_add * 0.7
            m_mid += leo_add
            m_ceil += leo_add
            bonus_tags.append("Leo")

        if combo_v4 == "ss" and combo_v4_partners:
            bonus_tags.insert(0, f"Lúcifer+{combo_v4_partners[0]} (SS)")
        elif combo_v4 == "splus" and combo_v4_partners:
            bonus_tags.insert(0, f"Lúcifer+{combo_v4_partners[0]} (S+)")
        elif combo_v4 == "s" and combo_v4_partners:
            bonus_tags.insert(0, f"Lúcifer+{combo_v4_partners[0]} (S)")
        else:
            bonus_tags.insert(0, "Lúcifer")

        base_floor_usd = round(m_floor)
        base_mid_usd = round(m_mid)
        base_ceil_usd = round(max(m_ceil, m_mid + 20))

        # Evita superestimar Lúcifer quando há poucos clones caros encalhados (ex.: US$ 700)
        if eff_n >= 3 and match_res.get("eld_p20"):
            floor_usd = round(0.35 * match_res["eld_p15"] + 0.65 * base_floor_usd)
            realistic_usd = round(0.35 * match_res["eld_p20"] + 0.65 * base_mid_usd)
            ceil_usd = round(0.35 * match_res["eld_p35"] + 0.65 * base_ceil_usd)
            cap_luci = round(min(float(match_res["eld_p25"]) * 1.15, float(base_ceil_usd) * 1.15))
            if combo_v4 == "ss":
                min_ss = round(base_floor_usd * 0.90)
                realistic_usd = max(min_ss, min(realistic_usd, round(base_ceil_usd * 1.05)))
            else:
                realistic_usd = min(realistic_usd, max(cap_luci, base_floor_usd))
            ceil_usd = min(ceil_usd, round(max(realistic_usd + 25, base_ceil_usd * 1.18)))
        else:
            floor_usd, realistic_usd, ceil_usd = base_floor_usd, base_mid_usd, base_ceil_usd

        if q_floor["sample_count"] >= 3 and q_floor["min_real_usd"]:
            lo_q = round(base_floor_usd * 0.65)
            hi_q = round(base_ceil_usd * 1.25)
            qty_floor_anchor = max(lo_q, min(hi_q, round(float(q_floor["min_real_usd"]))))
        else:
            qty_floor_anchor = base_floor_usd
    else:
        # ====== CAMINHO A: CONTAS SEM LÚCIFER (GIRO REALISTA + TRAVA ANTI-INFLAÇÃO) ======
        static_anchor = float(pair[0]) * srv_factor
        if q_floor["sample_count"] >= 3 and q_floor["min_real_usd"]:
            raw_anchor = float(q_floor["min_real_usd"])
            # Protege contra clones caros (ex.: Europa 7LD US$ 809) e starters lixo sem email (ex.: 3LD US$ 34)
            floor_anchor_usd = max(static_anchor * 0.72, min(static_anchor * 1.28, raw_anchor))
            if ns == "europa" and intl_offers:
                gf = compute_ld_quantity_floor(intl_offers, "global", qtd, has_lucifer=False)
                if gf["sample_count"] >= 5 and gf["min_real_usd"]:
                    floor_anchor_usd = min(floor_anchor_usd, float(gf["min_real_usd"]) * 0.95)
        else:
            floor_anchor_usd = static_anchor
        if is_anon or ld_quality < 0.70:
            floor_mult, mid_mult, cap_mult = 0.92, 0.98, 1.05
        elif ld_quality < 1.05:
            floor_mult, mid_mult, cap_mult = 0.98, 1.08, 1.22
        elif ld_quality < 1.40:
            floor_mult, mid_mult, cap_mult = 1.05, 1.18, 1.35
        elif ld_quality < 1.75:
            floor_mult, mid_mult, cap_mult = 1.12, 1.28, 1.48
        else:
            floor_mult, mid_mult, cap_mult = 1.20, 1.38, 1.60

        stage_mult = max(0.92, min(1.08, 1.0 + stage_adj))
        base_floor_usd = round(floor_anchor_usd * floor_mult * rune_bonus)
        base_mid_usd = round(floor_anchor_usd * mid_mult * rune_bonus * stage_mult)
        base_ceil_usd = round(floor_anchor_usd * cap_mult * rune_bonus * stage_mult)

        if eff_n >= 4 and match_res.get("eld_p20"):
            w_comp = 0.55
            floor_usd = round(w_comp * match_res["eld_p15"] + (1.0 - w_comp) * base_floor_usd)
            realistic_usd = round(w_comp * match_res["eld_p20"] + (1.0 - w_comp) * base_mid_usd)
            ceil_usd = round(w_comp * match_res["eld_p35"] + (1.0 - w_comp) * base_ceil_usd)
        elif eff_n >= 2 and match_res.get("eld_p20"):
            w_comp = 0.35
            floor_usd = round(w_comp * match_res["eld_p15"] + (1.0 - w_comp) * base_floor_usd)
            realistic_usd = round(w_comp * match_res["eld_p20"] + (1.0 - w_comp) * base_mid_usd)
            ceil_usd = round(w_comp * match_res["eld_p35"] + (1.0 - w_comp) * base_ceil_usd)
        else:
            floor_usd, realistic_usd, ceil_usd = base_floor_usd, base_mid_usd, base_ceil_usd

        # TRAVA TETO ANTI-INFLAÇÃO OBRIGATÓRIA
        max_allowed = round(floor_anchor_usd * cap_mult * rune_bonus)
        realistic_usd = min(realistic_usd, max_allowed)
        ceil_usd = min(ceil_usd, round(max_allowed * 1.12))
        qty_floor_anchor = round(floor_anchor_usd)

    floor_usd = max(15, floor_usd)
    realistic_usd = max(floor_usd + 5, realistic_usd)
    floor_usd = min(floor_usd, max(15, realistic_usd - 5))
    ceil_usd = max(realistic_usd + 10, ceil_usd)

    net_min = calc_real_net_brl(floor_usd, usd_brl, fee_pct=PLATFORM_FEES["Eldorado"])
    net_mid = calc_real_net_brl(realistic_usd, usd_brl, fee_pct=PLATFORM_FEES["Eldorado"])
    net_max = calc_real_net_brl(ceil_usd, usd_brl, fee_pct=PLATFORM_FEES["Eldorado"])
    p_now = to_num(row.get("preco_brl"))
    fmt_r = lambda v: f"R$ {int(round(v)):,}".replace(",", ".")
    adj_note = f"{srv_lbl}" + (f" + {', '.join(bonus_tags)}" if bonus_tags else "")

    # Selo de confianca (0-100)
    conf_srv = 25 if ns in ("global", "europa") else (10 if ns == "asia" else 0)
    conf_ld = 0 if is_anon else round(min(1.0, len(canon_lds_list) / max(1.0, float(qtd))) * 30)
    price_suspect = is_price_suspect(qtd, p_now, f"{lds_raw_txt} {row.get('obs_preco') or ''}") if (p_now and p_now > 0) else False
    conf_price = 15 if (p_now and p_now > 0 and not price_suspect) else 0
    conf_comps = 25 if eff_n >= 5 else (18 if eff_n >= 3 else (10 if eff_n >= 1 else 0))
    conf_runes = 5 if (sw_b100 is not None or bool(runas_raw_txt) or estagio_key != "mid") else 0
    confidence_score = max(0, min(100, conf_srv + conf_ld + conf_price + conf_comps + conf_runes))
    confidence_level = "alta" if confidence_score >= 80 else ("media" if confidence_score >= 55 else "baixa")

    extra_v3 = {
        "ld_quality_score": ld_quality,
        "swift_base100": sw_b100,
        "collab_orig_count": collab_orig,
        "confidence_score": confidence_score,
        "confidence_level": confidence_level,
        "comps_count": eff_n,
        "matched_comps": match_res["comps"],
        "qty_floor_usd": qty_floor_anchor,
        "qty_floor_samples": int(q_floor["sample_count"] or 0),
        "cheapest_links": q_floor["cheapest_links"],
        "ld_tier_breakdown": tier_breakdown,
    }

    if p_now is not None and p_now > 0:
        mid_fee = estimate_mid_fee_brl(p_now, bool(row.get("mid_incluso")))
        cost_total = round(p_now + mid_fee)
        profit_min = round(net_min - cost_total)
        profit_mid = round(net_mid - cost_total)
        profit_max = round(net_max - cost_total)
        roi_min = round((profit_min / cost_total) * 100)
        roi_mid = round((profit_mid / cost_total) * 100)

        if price_suspect:
            score = "⚠️ Conferir preço"
            short = "⚠️ Conferir preço"
            roi_rank_score = None
        else:
            roi_rank_score = (
                round(profit_mid * (1.0 + min(max(roi_mid, 0), 200) / 100.0), 1)
                if profit_mid > 0
                else float(profit_mid)
            )
            if profit_min >= 250 or (profit_mid >= 300 and roi_mid >= 45):
                score = "🔥 Margem Alta"
                short = f"🔥 +{fmt_r(profit_mid)} (+{roi_mid}%)"
            elif profit_mid >= 120 and roi_mid >= 20:
                score = "💰 Boa Margem"
                short = f"💰 +{fmt_r(profit_mid)} (+{roi_mid}%)"
            elif profit_max >= 120:
                score = "⚖️ Margem Apertada"
                short = f"⚖️ Até +{fmt_r(profit_max)}"
            else:
                score = "Sem margem"
                short = f"Eld ~US$ {floor_usd}–{ceil_usd}"

        mid_note = "mid incluso" if mid_fee == 0 else f"+ {fmt_r(mid_fee)} mid"
        discord_txt = (
            f"{score} ({adj_note}, {estagio_lbl}) • Realista **US$ {realistic_usd}** "
            f"(faixa US$ {floor_usd}–{ceil_usd} | ~{fmt_r(net_mid)} Nubank @ US$ {usd_brl:.2f})\n"
            f"Custo est.: {fmt_r(cost_total)} ({mid_note}) • Lucro Nubank: **{('+' if profit_mid >= 0 else '')}{fmt_r(profit_mid)}** "
            f"(**{('+' if roi_mid >= 0 else '')}{roi_mid}% ROI** | Piso: {('+' if profit_min >= 0 else '')}{fmt_r(profit_min)})"
        )
        return {
            "floor_usd": floor_usd,
            "realistic_usd": realistic_usd,
            "ceil_usd": ceil_usd,
            "net_brl_min": net_min,
            "net_brl_mid": net_mid,
            "net_brl_max": net_max,
            "mid_fee_brl": mid_fee,
            "cost_total_brl": cost_total,
            "estagio": estagio_lbl,
            "profit_min": profit_min,
            "profit_mid": profit_mid,
            "profit_max": profit_max,
            "roi_min": roi_min,
            "roi_mid": roi_mid,
            "roi_rank_score": roi_rank_score,
            "price_suspect": price_suspect,
            "score": score,
            "short": short,
            "combo_tier": combo_tier,
            "discord_txt": discord_txt,
            **extra_v3,
        }
    return {
        "floor_usd": floor_usd,
        "realistic_usd": realistic_usd,
        "ceil_usd": ceil_usd,
        "net_brl_min": net_min,
        "net_brl_mid": net_mid,
        "net_brl_max": net_max,
        "mid_fee_brl": None,
        "cost_total_brl": None,
        "estagio": estagio_lbl,
        "profit_min": None,
        "profit_mid": None,
        "profit_max": None,
        "roi_min": None,
        "roi_mid": None,
        "roi_rank_score": None,
        "price_suspect": False,
        "score": "A combinar",
        "short": f"Eld ~US$ {floor_usd}–{ceil_usd}",
        "combo_tier": combo_tier,
        "discord_txt": (
            f"Ref. ({adj_note}, {estagio_lbl}): **US$ {realistic_usd}** realista "
            f"(faixa US$ {floor_usd}–{ceil_usd} | ~{fmt_r(net_mid)} Nubank @ US$ {usd_brl:.2f})"
        ),
        **extra_v3,
    }


def _parse_canon_lds(raw_canon) -> list[str]:
    if isinstance(raw_canon, list):
        return [str(x) for x in raw_canon if x]
    if isinstance(raw_canon, str) and raw_canon.strip():
        try:
            parsed = json.loads(raw_canon)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if x]
        except Exception:
            pass
    return []


OPEN_PLUS_RE = re.compile(
    r"(?:\+\s*friends?|\band\s+friends?|\be\s+companhia|\be\s+amigos|\+\s*etc\b|\+\s*(?:\d+\s+)?l&?n?ds?\b)",
    re.I,
)

# Parâmetro principal de caça: contas de 5, 6, 7, 8+ LDs (tetos de alerta @everyone em R$)
FOCUS_5_8_MAX_BRL = {
    5: 550,
    6: 950,
    7: 1300,
    8: 1800,  # vale para 8+ LDs
}


def is_eligible_account(
    qtd_lds: int | None,
    has_lucifer: bool,
    canon_lds: list[str] | None = None,
    lds_texto: str = "",
) -> bool:
    """Regra de elegibilidade: ignora 0 LD, 1 LD e 2 LDs sem Lúcifer."""
    if qtd_lds is not None:
        if qtd_lds <= 1:
            return False
        if qtd_lds == 2:
            return bool(has_lucifer)
        return True
    # Quando qtd_lds não foi informado explicitamente:
    if has_lucifer:
        return True
    if OPEN_PLUS_RE.search(lds_texto or ""):
        return True
    n_canon = len(canon_lds or [])
    if n_canon in (1, 2):
        return False
    return True


def archive_ineligible_accounts(conn: sqlite3.Connection) -> int:
    """Marca como 'ignorado' contas antigas fora da regra (0/1 LD ou 2 LDs sem Lúcifer)."""
    rows = conn.execute("SELECT id, qtd_lds, tem_lucifer, lds_canonicos, lds_texto FROM anuncios WHERE status='ativo'").fetchall()
    ignored = 0
    for r in rows:
        canon = _parse_canon_lds(r["lds_canonicos"])
        if not is_eligible_account(to_int(r["qtd_lds"]), bool(r["tem_lucifer"]), canon, r["lds_texto"] or ""):
            conn.execute("UPDATE anuncios SET status='ignorado', discord_notificado=1 WHERE id=?", (r["id"],))
            ignored += 1
    if ignored:
        conn.commit()
    return ignored


def evaluate_alert(row: dict, is_bargain: bool = False) -> dict:
    """Classifica prioridade e alerta (@everyone ou silencioso) com teto rígido de R$ 1.000 e qualidade dos LDs."""
    foreign = row_is_foreign(row)
    latam_or_foreign = is_latam_or_foreign(row)
    p_now = to_num(row.get("preco_brl"))
    p_ini = to_num(row.get("preco_inicial_brl"))
    is_drop = (p_ini is not None and p_now is not None and p_now < p_ini)
    drop_pct = ((p_ini - p_now) / p_ini) if (is_drop and p_ini and p_ini > 0) else 0.0

    canon_lds = _parse_canon_lds(row.get("lds_canonicos"))
    qtd_lds = to_int(row.get("qtd_lds"))
    eff_lds = qtd_lds if qtd_lds is not None else len(canon_lds)
    luci = bool(row.get("tem_lucifer"))
    qtd_tier_s = to_int(row.get("qtd_tier_s")) or 0
    swift_max = to_int(row.get("swift_max"))

    if foreign:
        return {
            "urgent": False,
            "mention": "",
            "tier": "lucifer_usd" if luci else "foreign",
            "rank": 7 if luci else 8,
        }

    if latam_or_foreign:
        return {
            "urgent": False,
            "mention": "",
            "tier": "latam",
            "rank": 6,
        }

    # Contas fora do filtro (<= 1 LD ou 2 LDs sem Lúcifer) nunca disparam alerta urgente
    if not is_eligible_account(qtd_lds, luci, canon_lds, str(row.get("lds_texto") or "")):
        return {"urgent": False, "mention": "", "tier": "normal", "rank": 6}

    # Preços irreais (ex.: velocidade lida como preço) ficam silenciosos
    if is_price_suspect(eff_lds, p_now, str(row.get("lds_texto") or "") + " " + str(row.get("obs_preco") or "")):
        return {"urgent": False, "mention": "", "tier": "suspect", "rank": 7}

    # Sem preço definido ou acima do orçamento rígido (R$ 1.000): cataloga silenciosamente
    if p_now is None or p_now <= 0 or p_now > 1000:
        if is_drop:
            return {"urgent": False, "mention": "", "tier": "drop_silent", "rank": 5}
        if swift_max is not None and swift_max >= 225:
            return {"urgent": False, "mention": "", "tier": "swift", "rank": 5}
        return {"urgent": False, "mention": "", "tier": "normal", "rank": 6}

    has_two_s = qtd_tier_s >= 2
    has_three_s = qtd_tier_s >= 3

    # Com Lúcifer (teto R$ 1.000)
    if luci:
        combo_tier, combo_partners = detect_lucifer_combo(row)
        if combo_tier == "mega" and combo_partners:
            p_tag = combo_partners[0].upper()
            if (eff_lds == 2 and p_now <= 600) or (eff_lds == 3 and p_now <= 850) or (eff_lds >= 4 and p_now <= 1000):
                return {
                    "urgent": True,
                    "mention": f"@everyone 👑🔥 COMBO GOD-TIER: LÚCIFER + {p_tag}!",
                    "tier": "jackpot",
                    "rank": 1,
                }
        elif combo_tier == "high":
            if eff_lds == 2 and p_now <= 250:
                return {
                    "urgent": True,
                    "mention": "@everyone 🔥 DUO LÚCIFER NO RANGE!",
                    "tier": "duo_premium",
                    "rank": 3,
                }
            if eff_lds == 3 and p_now <= 500:
                mention = "@everyone 👑🔥 JACKPOT LÚCIFER + 2 LDs BAIXOU!" if is_drop else "@everyone 👑🔥 JACKPOT: LÚCIFER + 2 LDs!"
                return {"urgent": True, "mention": mention, "tier": "jackpot", "rank": 1}

        if eff_lds == 2 and (p_now <= 150 or (has_two_s and p_now <= 250)):
            return {
                "urgent": True,
                "mention": "@everyone 🔥 DUO LÚCIFER NO RANGE!",
                "tier": "duo_premium",
                "rank": 3,
            }
        if eff_lds == 3 and (p_now <= 300 or (has_two_s and p_now <= 450)):
            mention = "@everyone 👑🔥 JACKPOT LÚCIFER + 2 LDs BAIXOU!" if is_drop else "@everyone 👑🔥 JACKPOT: LÚCIFER + 2 LDs!"
            return {"urgent": True, "mention": mention, "tier": "jackpot", "rank": 1}
        if eff_lds == 4 and (p_now <= 700 or (has_three_s and p_now <= 900)):
            mention = "@everyone 👑🔥 JACKPOT LÚCIFER + 3 LDs BAIXOU!" if is_drop else "@everyone 👑🔥 JACKPOT: LÚCIFER + 3 LDs!"
            return {"urgent": True, "mention": mention, "tier": "jackpot", "rank": 1}
        if eff_lds >= 5 and p_now <= 1000:
            mention = "@everyone 👑🔥 JACKPOT LÚCIFER + 4+ LDs BAIXOU!" if is_drop else "@everyone 👑🔥 JACKPOT: LÚCIFER + 4+ LDs!"
            return {"urgent": True, "mention": mention, "tier": "jackpot", "rank": 1}

    # Sem Lúcifer (teto R$ 1.000)
    else:
        if eff_lds == 4 and (p_now <= 200 or (has_two_s and p_now <= 320)):
            return {"urgent": True, "mention": "@everyone 💎 ALVO 4 LDs NO RANGE!", "tier": "target", "rank": 4}
        if eff_lds == 5 and (p_now <= 400 or (has_two_s and p_now <= 550)):
            mention = "@everyone 🎯🔥 FOCO 5 LDs BAIXOU DE PREÇO!" if is_drop else "@everyone 🎯 FOCO 5 LDs NO RANGE!"
            return {"urgent": True, "mention": mention, "tier": "focus_5_8", "rank": 2}
        if eff_lds == 6 and (p_now <= 600 or (has_two_s and p_now <= 800)):
            mention = "@everyone 🎯🔥 FOCO 6 LDs BAIXOU DE PREÇO!" if is_drop else "@everyone 🎯 FOCO 6 LDs NO RANGE!"
            return {"urgent": True, "mention": mention, "tier": "focus_5_8", "rank": 2}
        if eff_lds == 7 and (p_now <= 900 or (has_two_s and p_now <= 1000)):
            mention = "@everyone 🎯🔥 FOCO 7 LDs BAIXOU DE PREÇO!" if is_drop else "@everyone 🎯 FOCO 7 LDs NO RANGE!"
            return {"urgent": True, "mention": mention, "tier": "focus_5_8", "rank": 2}
        if eff_lds >= 8 and p_now <= 1000:
            mention = f"@everyone 🎯🔥 FOCO {eff_lds} LDs BAIXOU DE PREÇO!" if is_drop else f"@everyone 🎯 FOCO {eff_lds} LDs NO RANGE!"
            return {"urgent": True, "mention": mention, "tier": "focus_5_8", "rank": 2}

    # Pechincha estatística ou queda >=15% dentro de R$ 1.000
    eligible_bargain = eff_lds >= 4 or (eff_lds == 3 and luci and p_now <= 450)
    if is_bargain and eligible_bargain:
        return {
            "urgent": True,
            "mention": "@everyone 💎 PECHINCHA ABAIXO DO MERCADO!",
            "tier": "bargain",
            "rank": 4,
        }
    if is_drop and drop_pct >= 0.15 and eligible_bargain:
        return {
            "urgent": True,
            "mention": "@everyone 📉 QUEDA DE PREÇO NO RANGE!",
            "tier": "drop",
            "rank": 4,
        }

    if is_drop:
        return {"urgent": False, "mention": "", "tier": "drop_silent", "rank": 5}
    if swift_max is not None and swift_max >= 225:
        return {"urgent": False, "mention": "", "tier": "swift", "rank": 5}
    return {"urgent": False, "mention": "", "tier": "normal", "rank": 6}


def _bucket_keys(servidor: str, qtd_lds: int | None, swift_max: int | None) -> tuple[str, str, str]:
    ns = norm_server(servidor)
    srv_b = "Global" if ns == "global" else "Europa" if ns == "europa" else "Ásia" if ns == "asia" else "Outros/N/I"
    q = qtd_lds if qtd_lds is not None else -1
    ld_b = "N/I" if q < 0 else "0" if q == 0 else "1" if q == 1 else "2" if q == 2 else "3" if q == 3 else "4" if q == 4 else "5-6" if q <= 6 else "7+"
    sw_b = "Swift 225+" if (swift_max is not None and swift_max >= 225) else "Normal"
    return srv_b, ld_b, sw_b


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * pct
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _clean_mean(sorted_vals: list[float]) -> tuple[int, int]:
    """Calcula média removendo extremos via cerca de Tukey (1,5x IQR) ou apara de 10% quando IQR=0."""
    if not sorted_vals:
        return 0, 0
    if len(sorted_vals) < 4:
        return round(statistics.mean(sorted_vals)), 0
    q1 = _percentile(sorted_vals, 0.25)
    q3 = _percentile(sorted_vals, 0.75)
    iqr = q3 - q1
    if iqr > 0:
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        trimmed = [v for v in sorted_vals if lo <= v <= hi]
    else:
        cut = max(1, len(sorted_vals) // 10) if len(sorted_vals) >= 10 else 0
        trimmed = sorted_vals[cut : len(sorted_vals) - cut] if cut else sorted_vals
    if not trimmed:
        trimmed = sorted_vals
    return round(statistics.mean(trimmed)), len(sorted_vals) - len(trimmed)


def compute_market_detailed(conn: sqlite3.Connection) -> dict:
    """Calcula faixas BR, tabela separada LATAM/Gringo, estatísticas de vendidas e avaliação por anúncio."""
    rows = conn.execute("SELECT * FROM anuncios").fetchall()
    fx_rates = get_fx_rates(conn)
    usd_brl = float(fx_rates.get("USD", USD_TO_BRL))

    buckets: dict[tuple[str, str, str], list[float]] = {}
    ld_groups: dict[tuple[str, str], list[tuple[float, int]]] = {}
    sold_groups: dict[tuple[str, str], list[float]] = {}
    latam_groups: dict[str, list[tuple[float, int]]] = {}
    latam_sold_groups: dict[str, list[float]] = {}

    for row in rows:
        d = dict(row)
        status = str(d.get("status") or "").lower()
        if status not in ("ativo", "vendido", "expirado"):
            continue
        q = to_int(d.get("qtd_lds"))
        latam = is_latam_or_foreign(d)
        price = to_num(d.get("preco_vendido_brl") if status == "vendido" else d.get("preco_brl"))
        if price is None and status == "vendido":
            price = to_num(d.get("preco_brl"))

        # Para contas gringas só com US$ em obs_preco, converte para estudo na aba LATAM/Gringo
        if price is None and latam:
            m_usd = re.search(r"US\$\s*([\d.,]+)", str(d.get("obs_preco") or ""), re.I)
            if m_usd:
                raw_usd = to_num(m_usd.group(1).replace(",", ""))
                if raw_usd and raw_usd > 0:
                    price = round(raw_usd * usd_brl)

        if price is None or price <= 0:
            continue
        if is_price_suspect(q, price, str(d.get("lds_texto") or "") + " " + str(d.get("obs_preco") or "")):
            continue

        bkey = _bucket_keys(d.get("servidor") or "", q, to_int(d.get("swift_max")))
        if latam:
            if q is not None and q >= 0:
                ld_label = "10+" if q >= 10 else str(q)
                if status in ("ativo", "expirado"):
                    latam_groups.setdefault(ld_label, []).append((float(price), q))
                else:
                    latam_sold_groups.setdefault(ld_label, []).append(float(price))
            continue

        # Base BR pura (separa ativas de vendidas sem apagar as vendidas!)
        if status == "vendido":
            if q is not None and q >= 0:
                ld_label = "10+" if q >= 10 else str(q)
                for srv_key in (bkey[0], "Todos"):
                    sold_groups.setdefault((srv_key, ld_label), []).append(float(price))
            continue

        if str(d.get("moeda") or "BRL").upper() != "BRL":
            continue
        buckets.setdefault(bkey, []).append(float(price))
        if q is not None and q >= 0:
            ld_label = "10+" if q >= 10 else str(q)
            for srv_key in (bkey[0], "Todos"):
                ld_groups.setdefault((srv_key, ld_label), []).append((float(price), q))

    bucket_stats: dict[tuple[str, str, str], dict] = {}
    summary_rows: list[dict] = []
    for bkey, vals in sorted(buckets.items()):
        svals = sorted(vals)
        media_limpa, outliers_rem = _clean_mean(svals)
        st = {
            "servidor": bkey[0],
            "faixa_lds": bkey[1],
            "faixa_swift": bkey[2],
            "amostras": len(svals),
            "min": round(svals[0]),
            "p25": round(_percentile(svals, 0.25)),
            "p50": round(statistics.median(svals)),
            "media": media_limpa,
            "outliers_removidos": outliers_rem,
            "max": round(svals[-1]),
            "status": "Ativo" if len(svals) >= 10 else f"Coletando ({len(svals)}/10)",
        }
        bucket_stats[bkey] = st
        summary_rows.append(st)

    effective_floors = get_effective_floor_overrides(conn, server="Global")
    floor_sources = get_effective_floor_sources(conn, server="Global")
    eu_floors = {
        int(r["qtd_lds"]): r
        for r in list_market_floors(conn)
        if r.get("servidor") == "Europa" and r.get("plataforma") == "Eldorado" and (r.get("amostras") or 0) >= 3
    }

    def _build_ld_row(srv_key: str, ld_label: str, pairs: list[tuple[float, int]], s_vals_sold: list[float]) -> dict:
        svals = sorted(p for p, _ in pairs)
        p50_val = round(statistics.median(svals)) if svals else None
        media_limpa, outliers_rem = _clean_mean(svals) if svals else (None, 0)
        r_ld_vals = [p / q for p, q in pairs if q >= 1]
        r_por_ld_p50 = round(statistics.median(r_ld_vals)) if r_ld_vals else None
        ld_sort = 10 if ld_label == "10+" else int(ld_label)
        g2g = effective_floors.get(ld_sort) or g2g_floor_for_lds(ld_sort)
        sf = SERVER_RESALE_FACTOR.get(norm_server(srv_key), 1.0 if srv_key in ("Todos", "LATAM / Gringo") else 0.90)
        floor_src = floor_sources.get(ld_sort, "Tabela base")
        if srv_key == "Europa" and ld_sort in eu_floors and ld_sort not in get_calibrated_floor_overrides(conn):
            erow = eu_floors[ld_sort]
            elo = round(erow.get("p10_usd") or (float(erow.get("p25_usd")) * 0.85 if erow.get("p25_usd") else 0) or erow.get("min_real_usd") or 0)
            raw_ehi = (float(erow.get("p25_usd")) * 1.05) if erow.get("p25_usd") else ((float(erow.get("p50_usd")) * 0.72) if erow.get("p50_usd") else round(elo * 1.25))
            ehi = round(max(elo + 25, raw_ehi))
            if elo > 0:
                g2g_lo, g2g_hi = elo, ehi
                floor_src = "Eldorado Europa"
            else:
                g2g_lo = round(g2g[0] * sf) if g2g else None
                g2g_hi = round(g2g[1] * sf) if g2g else None
        else:
            g2g_lo = round(g2g[0] * sf) if g2g else None
            g2g_hi = round(g2g[1] * sf) if g2g else None
        return {
            "servidor": srv_key,
            "ld_label": ld_label,
            "ld_sort": ld_sort,
            "amostras": len(svals),
            "min": round(svals[0]) if svals else None,
            "p25": round(_percentile(svals, 0.25)) if svals else None,
            "p50": p50_val,
            "media": media_limpa,
            "outliers_removidos": outliers_rem,
            "max": round(svals[-1]) if svals else None,
            "r_por_ld_p50": r_por_ld_p50,
            "g2g_usd": f"US$ {g2g_lo}–{g2g_hi}" if g2g_lo is not None else "—",
            "g2g_net_brl": calc_real_net_brl(g2g_lo, usd_brl, fee_pct=PLATFORM_FEES["Eldorado"]) if g2g_lo else None,
            "floor_source": floor_src,
            "vendidas_n": len(s_vals_sold),
            "vendidas_p50": round(statistics.median(s_vals_sold)) if s_vals_sold else None,
        }

    all_ld_keys = sorted(
        set(ld_groups) | set(sold_groups),
        key=lambda k: (k[0], 10 if k[1] == "10+" else int(k[1])),
    )
    ld_table: list[dict] = [
        _build_ld_row(srv_key, ld_label, ld_groups.get((srv_key, ld_label), []), sold_groups.get((srv_key, ld_label), []))
        for srv_key, ld_label in all_ld_keys
    ]

    all_latam_keys = sorted(
        set(latam_groups) | set(latam_sold_groups),
        key=lambda k: 10 if k == "10+" else int(k),
    )
    ld_table_latam: list[dict] = [
        _build_ld_row("LATAM / Gringo", ld_label, latam_groups.get(ld_label, []), latam_sold_groups.get(ld_label, []))
        for ld_label in all_latam_keys
    ]

    evals: dict[int, tuple[str, bool]] = {}
    eval_details: dict[int, dict] = {}
    for row in rows:
        d = dict(row)
        aid = d["id"]
        if d.get("moeda") != "BRL" or d.get("preco_brl") is None or d.get("preco_brl") <= 0:
            evals[aid] = ("", False)
            eval_details[aid] = {"vs_mercado": "", "is_bargain": False, "pct_vs_p50": None, "p50_ref": None, "bucket_samples": 0}
            continue
        if is_price_suspect(to_int(d.get("qtd_lds")), to_num(d.get("preco_brl"))):
            evals[aid] = ("⚠️ Preço suspeito", False)
            eval_details[aid] = {"vs_mercado": "⚠️ Preço suspeito", "is_bargain": False, "pct_vs_p50": None, "p50_ref": None, "bucket_samples": 0}
            continue
        bkey = _bucket_keys(d.get("servidor") or "", d.get("qtd_lds"), d.get("swift_max"))
        st = bucket_stats.get(bkey)
        if not st or st["amostras"] < 10:
            cnt = st["amostras"] if st else 0
            msg = f"Coletando base ({cnt}/10)"
            evals[aid] = (msg, False)
            eval_details[aid] = {"vs_mercado": msg, "is_bargain": False, "pct_vs_p50": None, "p50_ref": None, "bucket_samples": cnt}
            continue
        p50 = st["p50"]
        pct_exact = (float(d["preco_brl"]) - p50) / p50 * 100
        pct = round(pct_exact)
        p50_txt = f"R$ {p50:,}".replace(",", ".")
        if pct <= -30:
            msg, is_b = f"🔥 {pct}% vs Mediana ({p50_txt})", True
        elif pct <= -15:
            msg, is_b = f"💎 {pct}% abaixo (P50: {p50_txt})", False
        elif pct <= 15:
            msg, is_b = f"✅ Na faixa (P50: {p50_txt})", False
        else:
            msg, is_b = f"🔺 +{pct}% acima (P50: {p50_txt})", False
        evals[aid] = (msg, is_b)
        eval_details[aid] = {
            "vs_mercado": msg,
            "is_bargain": is_b,
            "pct_vs_p50": round(pct_exact, 1),
            "p50_ref": p50,
            "bucket_samples": st["amostras"],
        }

    return {
        "summary_buckets": summary_rows,
        "ld_table": ld_table,
        "ld_table_latam": ld_table_latam,
        "evals": evals,
        "eval_details": eval_details,
    }


def compute_market_stats(conn: sqlite3.Connection) -> tuple[list[dict], dict[int, tuple[str, bool]]]:
    """Calcula estatísticas não-lineares por faixa (Mediana P50 / P25) e avalia cada anúncio."""
    res = compute_market_detailed(conn)
    return res["summary_buckets"], res["evals"]


def upsert_posts(conn: sqlite3.Connection, posts: list[dict], default_origem: str = "Facebook") -> dict:
    """Insere ou funde anúncios cross-platform e retorna contadores e alertas."""
    tier_map, patterns = load_tier_dictionary(conn)
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    added = merged = price_drops = 0
    touched_ids: set[int] = set()
    alert_lucifer_ids: set[int] = set()

    for item in posts:
        origem = str(item.get("origem") or default_origem).strip() or default_origem
        vendedor = str(item.get("vendedor") or "").strip()
        servidor = str(item.get("servidor") or "Não informado").strip() or "Não informado"
        lds_texto = str(item.get("lds") or "").strip()
        qtd_lds = to_int(item.get("qtd_lds"))
        preco_brl = to_num(item.get("preco_brl"))
        swift_max = to_int(item.get("swift_max"))
        runas_speed = str(item.get("runas_speed") or "").strip()
        pvp_extras = str(item.get("pvp_extras") or item.get("extras") or "").strip()
        raw_data_post = str(item.get("data_post") or "").strip()
        coletado_em = str(item.get("coletado_em") or now_str).strip()
        ref_col_dt = _parse_dt(coletado_em)
        data_post = normalize_post_date_str(raw_data_post, ref_dt=ref_col_dt if ref_col_dt != datetime.min else datetime.now())
        obs_raw = str(item.get("obs_preco") or item.get("preco_texto") or "").strip()
        mid_incluso = detect_mid_incluso(item, obs_raw)
        foreign = is_foreign(item, preco_brl, obs_raw)
        idioma = str(item.get("idioma") or ("en" if foreign else "pt")).strip().lower()
        moeda = str(item.get("moeda") or ("USD" if foreign else "BRL")).strip().upper()
        link_post = normalize_url(item.get("link_post"))
        album_url = extract_album_url(pvp_extras, link_post, lds_texto)
        status = str(item.get("status") or "ativo").strip().lower()
        estagio = str(item.get("estagio") or infer_stage(lds_texto, pvp_extras, swift_max)).strip()

        if mid_incluso and "mid incluso" not in strip_accents(obs_raw).lower():
            obs_preco = f"MID INCLUSO | {obs_raw}" if obs_raw else "MID INCLUSO"
        elif not mid_incluso and not foreign and preco_brl is not None:
            obs_preco = str(item.get("obs_preco") or "").strip()
        else:
            obs_preco = obs_raw

        canon_lds = extract_canonical_lds(lds_texto, patterns)
        tier_max, qtd_tier_s, has_luci = evaluate_lds_meta(canon_lds, lds_texto, qtd_lds, tier_map)
        if not is_eligible_account(qtd_lds, has_luci, canon_lds, lds_texto):
            continue
        if has_luci and foreign and "[DÓLAR / GRINGO]" not in obs_preco.upper():
            obs_preco = f"[DÓLAR / GRINGO] {obs_preco}".strip()

        existing = find_matching_account(
            conn, album_url, link_post, canon_lds, servidor, vendedor, swift_max, preco_brl, qtd_lds, obs_preco, lds_texto=lds_texto
        )
        if existing:
            merged += 1
            aid = existing["id"]
            new_origens = merge_csv_field(existing["origens"], origem)
            new_vendedores = merge_csv_field(existing["vendedores"], vendedor)
            new_srv = existing["servidor"] if norm_server(existing["servidor"]) else servidor
            new_swift = max(x for x in (existing["swift_max"], swift_max) if x is not None) if (existing["swift_max"] is not None or swift_max is not None) else None
            new_runas = runas_speed if len(runas_speed) > len(existing["runas_speed"] or "") else existing["runas_speed"]
            new_pvp = pvp_extras if len(pvp_extras) > len(existing["pvp_extras"] or "") else existing["pvp_extras"]
            new_album = existing["album_url"] or album_url
            new_link = existing["link_post"] or link_post

            old_p = to_num(existing["preco_brl"])
            p_ini = to_num(existing["preco_inicial_brl"]) or old_p
            final_p = old_p
            final_obs = existing["obs_preco"] or obs_preco
            reset_discord = 0
            if preco_brl is not None and old_p is None:
                final_p = preco_brl
                p_ini = p_ini or preco_brl
                conn.execute(
                    "INSERT INTO historico_precos (anuncio_id, registrado_em, origem, vendedor, preco_brl, obs_preco, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (aid, coletado_em, origem, vendedor, preco_brl, obs_preco, status),
                )
            elif preco_brl is not None and old_p is not None and preco_brl != old_p:
                eff_ex = to_int(existing["qtd_lds"]) or len(_parse_canon_lds(existing["lds_canonicos"]))
                disc_hay = strip_accents(f"{obs_preco} {lds_texto}").lower()
                has_explicit_disc = any(k in disc_hay for k in ("desapego", "baixou", "promo", "urgente", "por apenas", "liquidacao", "queima"))
                cross_drop_suspect = (old_p >= 1000 and preco_brl < old_p * 0.45 and not has_explicit_disc)
                if (is_price_suspect(eff_ex, preco_brl, f"{lds_texto} {obs_preco}") and not is_price_suspect(eff_ex, old_p, str(existing["lds_texto"] or ""))) or cross_drop_suspect:
                    final_p = old_p
                else:
                    final_p = preco_brl
                    conn.execute(
                        "INSERT INTO historico_precos (anuncio_id, registrado_em, origem, vendedor, preco_brl, obs_preco, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (aid, coletado_em, origem, vendedor, preco_brl, obs_preco, status),
                    )
                    if preco_brl < old_p:
                        price_drops += 1
                        reset_discord = 1
                        touched_ids.add(aid)
                        if has_luci:
                            alert_lucifer_ids.add(aid)
                        if p_ini and preco_brl < p_ini:
                            ini_txt = f"R$ {int(p_ini):,}".replace(",", ".")
                            drop_tag = f"📉 Baixou de {ini_txt}"
                            cleaned_obs = re.sub(r'📉 Baixou de [^|]+\|?\s*', '', final_obs).strip()
                            final_obs = f"{drop_tag} | {cleaned_obs}" if cleaned_obs else drop_tag

            # Re-alerta inteligente para repost de conta quente (Foco 5-8+ / Jackpot) após >=20h ou novo vendedor
            existing_status = str(existing["status"] or "ativo").strip().lower()
            existing_motivo = str(existing["vendido_motivo"] or "").strip().lower()
            auto_sold = existing_status == "vendido" and (
                existing_motivo.startswith("sem_repost_") or existing_motivo.startswith("expirado_")
            )
            if existing_status == "vendido" and not auto_sold:
                target_status = "vendido"
                target_motivo = existing["vendido_motivo"] or ""
                target_vendido_em = existing["vendido_em"] or ""
            else:
                target_status = status
                target_motivo = ""
                target_vendido_em = ""

            if target_status != "vendido" and not reset_discord and int(existing["discord_notificado"] or 0) == 1:
                prev_seen_dt = _parse_dt(existing["ultima_vez_visto"] or "")
                cur_seen_dt = _parse_dt(coletado_em)
                hours_since = ((cur_seen_dt - prev_seen_dt).total_seconds() / 3600.0) if (prev_seen_dt != datetime.min and cur_seen_dt != datetime.min) else 0.0
                new_vendor_appeared = bool(vendedor and new_vendedores != (existing["vendedores"] or ""))
                if hours_since >= 20.0 or new_vendor_appeared or existing_status == "expirado" or auto_sold:
                    probe_row = dict(existing)
                    probe_row["preco_brl"] = final_p
                    probe_row["obs_preco"] = final_obs
                    al = evaluate_alert(probe_row, is_bargain=False)
                    if al["urgent"] and al["tier"] in ("jackpot", "focus_5_8", "duo_premium"):
                        reset_discord = 1
                        touched_ids.add(aid)
                        if "♻️ Repost" not in final_obs:
                            final_obs = f"♻️ Repost | {final_obs}".strip(" |")

            ex_dp_norm = normalize_post_date_str(
                str(existing["data_post"] or ""),
                ref_dt=_parse_dt(str(existing["primeira_vez_visto"] or existing["ultima_vez_visto"] or "")),
            )
            new_dp_dt = _parse_dt(data_post)
            ex_dp_dt = _parse_dt(ex_dp_norm)
            if new_dp_dt != datetime.min and (ex_dp_dt == datetime.min or new_dp_dt >= ex_dp_dt):
                final_data_post = data_post
            else:
                final_data_post = ex_dp_norm or data_post

            conn.execute(
                """UPDATE anuncios SET ultima_vez_visto=?, data_post=?, vezes_visto=vezes_visto+1, origens=?,
                   vendedores=?, servidor=?, swift_max=?, runas_speed=?, pvp_extras=?, album_url=?, link_post=?,
                   preco_brl=?, preco_inicial_brl=?, obs_preco=?, mid_incluso=MAX(mid_incluso, ?), status=?,
                   vendido_em=?, vendido_motivo=?, discord_notificado=CASE WHEN ? THEN 0 ELSE discord_notificado END WHERE id=?""",
                (
                    coletado_em, final_data_post, new_origens, new_vendedores, new_srv,
                    new_swift, new_runas, new_pvp, new_album, new_link, final_p, p_ini, final_obs, int(mid_incluso),
                    target_status, target_vendido_em, target_motivo, reset_discord, aid,
                ),
            )
        else:
            fp = make_fingerprint(album_url, link_post, canon_lds, vendedor, servidor, qtd_lds, preco_brl, obs_preco, lds_texto=lds_texto)
            # Evita colisão de fingerprint sintético caso já exista por outro fallback
            if conn.execute("SELECT 1 FROM anuncios WHERE fingerprint = ?", (fp,)).fetchone():
                fp = f"{fp}:{datetime.now().timestamp()}"
            cur = conn.execute(
                """INSERT INTO anuncios (
                    fingerprint, album_url, primeira_vez_visto, ultima_vez_visto, data_post, vezes_visto,
                    origens, vendedores, vendedor_principal, servidor, qtd_lds, lds_texto, lds_canonicos,
                    tier_max, qtd_tier_s, tem_lucifer, preco_brl, preco_inicial_brl, mid_incluso, obs_preco,
                    idioma, moeda, swift_max, runas_speed, pvp_extras, estagio, link_post, status
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    fp, album_url, coletado_em, coletado_em, data_post, origem, vendedor, vendedor, servidor,
                    qtd_lds, lds_texto, json.dumps(canon_lds, ensure_ascii=False), tier_max, qtd_tier_s,
                    int(has_luci), preco_brl, preco_brl, int(mid_incluso), obs_preco, idioma, moeda,
                    swift_max, runas_speed, pvp_extras, estagio, link_post, status,
                ),
            )
            aid = cur.lastrowid
            for ld in canon_lds:
                conn.execute("INSERT OR IGNORE INTO anuncio_lds (anuncio_id, ld_canonico) VALUES (?, ?)", (aid, ld))
            conn.execute(
                "INSERT INTO historico_precos (anuncio_id, registrado_em, origem, vendedor, preco_brl, obs_preco, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (aid, coletado_em, origem, vendedor, preco_brl, obs_preco, status),
            )
            added += 1
            touched_ids.add(aid)
            if has_luci:
                alert_lucifer_ids.add(aid)

    conn.commit()
    _, evals = compute_market_stats(conn)
    new_alerts: list[dict] = []
    new_lucifers: list[dict] = []
    new_bargains: list[dict] = []
    for aid in sorted(touched_ids):
        msg, is_bargain = evals.get(aid, ("", False))
        rec = dict(conn.execute("SELECT * FROM anuncios WHERE id = ?", (aid,)).fetchone())
        alert = evaluate_alert(rec, is_bargain=is_bargain)
        if alert["urgent"]:
            rec["vs_mercado"] = msg
            rec["alert_tier"] = alert["tier"]
            new_alerts.append(rec)
            if rec["tem_lucifer"]:
                new_lucifers.append(rec)
            else:
                new_bargains.append(rec)

    total = conn.execute("SELECT COUNT(*) FROM anuncios WHERE status='ativo'").fetchone()[0]
    return {
        "added": added,
        "merged": merged,
        "price_drops": price_drops,
        "total": total,
        "new_alerts": new_alerts,
        "new_lucifers": new_lucifers,
        "new_bargains": new_bargains,
    }


def _parse_dt(s: str) -> datetime:
    txt = (s or "").strip()
    if not txt:
        return datetime.min
    for fmt in ("%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(txt, fmt)
        except ValueError:
            continue
    # Formato americano MM/DD/YYYY HH:MM (ex.: WhatsApp "12/18/2026 20:50")
    m_us = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?$", txt)
    if m_us:
        p1, p2, yr = int(m_us.group(1)), int(m_us.group(2)), int(m_us.group(3))
        hh = int(m_us.group(4) or 0)
        mm = int(m_us.group(5) or 0)
        try:
            if p1 <= 12 and p2 > 12:
                return datetime(yr, p1, p2, hh, mm)
            if p2 <= 12 and p1 > 12:
                return datetime(yr, p2, p1, hh, mm)
        except ValueError:
            pass
    return datetime.min


def normalize_post_date_str(data_post: str, ref_dt: datetime | None = None) -> str:
    """Converte timestamps relativos/ruidosos (FB/WPP) em data absoluta real 'dd/mm/YYYY HH:MM'."""
    raw = str(data_post or "").strip()
    if not raw:
        return ""
    clean = re.sub(r",\s*(?:h[aá]\s+[^,]+|ver\s+post).*$", "", raw, flags=re.I).strip()
    # Já está em formato absoluto BR ou US com data/hora
    dt_abs = _parse_dt(clean)
    if dt_abs != datetime.min:
        return dt_abs.strftime("%d/%m/%Y %H:%M") if (":" in clean) else dt_abs.strftime("%d/%m/%Y")
    # Relativo ("8h", "11h", "3 d", "ontem", "agora") ou absoluto textual ("19 de setembro")
    base = ref_dt if (ref_dt and ref_dt != datetime.min) else datetime.now()
    age_h = estimate_fb_post_age_hours(clean, now_dt=base)
    if age_h is not None:
        resolved = base - timedelta(hours=max(0.0, float(age_h)))
        return resolved.strftime("%d/%m/%Y %H:%M")
    return clean[:30]


def _parse_age_min(data_post: str) -> int:
    s = strip_accents(data_post).lower()
    if "agora" in s or "just" in s:
        return 0
    m = re.search(r"(\d+)\s*(min|m|h|d)\b", s)
    if not m:
        return 99999
    val, unit = int(m.group(1)), m.group(2)
    return val * (60 if unit == "h" else 1440 if unit == "d" else 1)


def dump_recent(conn: sqlite3.Connection, limit: int) -> list[dict]:
    rows = conn.execute("SELECT id, ultima_vez_visto, data_post, vendedor_principal, lds_texto, preco_brl FROM anuncios").fetchall()
    ordered = sorted(rows, key=lambda r: (_parse_dt(r["ultima_vez_visto"]), -_parse_age_min(r["data_post"]), r["id"]), reverse=True)
    return [{"vendedor": r["vendedor_principal"], "lds": r["lds_texto"], "preco_brl": to_num(r["preco_brl"])} for r in ordered[:limit]]


def export_tiers_json(conn: sqlite3.Connection, json_path: Path) -> None:
    """Exporta tiers para JSON editável no Bloco de Notas."""
    rows = list_tiers(conn)
    data = [{"ld": r["ld_canonico"], "tier": r["tier"], "aliases": r["aliases"]} for r in rows]
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sync_tiers_from_json(conn: sqlite3.Connection, json_path: Path) -> None:
    """Sincroniza edições manuais de tiers_ld.json com o banco SQLite."""
    if not json_path.exists():
        return
    data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        return
    rows = [(str(x.get("ld") or ""), str(x.get("tier") or "B"), str(x.get("aliases") or "")) for x in data if isinstance(x, dict)]
    if rows:
        sync_tiers_from_rows(conn, rows)


def get_pending_discord_accounts(conn: sqlite3.Connection, limit: int | None = None) -> list[dict]:
    """Retorna contas ativas ainda não enviadas ao Discord (ou com queda de preço)."""
    _, evals = compute_market_stats(conn)
    rows = conn.execute("SELECT * FROM anuncios WHERE status='ativo' AND COALESCE(discord_notificado, 0)=0 ORDER BY id ASC").fetchall()
    out = []
    for row in rows:
        d = dict(row)
        msg, is_bargain = evals.get(row["id"], ("", False))
        d["vs_mercado"] = msg
        d["is_bargain"] = is_bargain
        out.append(d)
    return out[:limit] if limit is not None else out


def mark_discord_sent(conn: sqlite3.Connection, items: list[tuple[int, float | None]]) -> None:
    for aid, preco in items:
        conn.execute("UPDATE anuncios SET discord_notificado=1, discord_notificado_preco=? WHERE id=?", (preco, aid))
    conn.commit()


def mark_all_discord_sent(conn: sqlite3.Connection) -> int:
    cur = conn.execute("UPDATE anuncios SET discord_notificado=1, discord_notificado_preco=preco_brl WHERE COALESCE(discord_notificado, 0)=0")
    conn.commit()
    return cur.rowcount


def get_meta(conn: sqlite3.Connection, chave: str, default: str = "") -> str:
    """Lê valor salvo em radar_meta ou retorna default."""
    row = conn.execute("SELECT valor FROM radar_meta WHERE chave=?", (chave,)).fetchone()
    return row["valor"] if row and row["valor"] is not None else default


def set_meta(conn: sqlite3.Connection, chave: str, valor: str) -> None:
    """Atualiza chave em radar_meta com timestamp atual."""
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO radar_meta (chave, valor, atualizado_em) VALUES (?, ?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor, atualizado_em=excluded.atualizado_em",
        (chave, valor, now_s),
    )
    conn.commit()


def get_known_fb_links(conn: sqlite3.Connection, limit: int = 300) -> set[str]:
    """Retorna URLs normalizadas de posts recentes do Facebook para parada antecipada."""
    rows = conn.execute(
        "SELECT link_post, album_url FROM anuncios WHERE origens LIKE '%Facebook%' ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    out: set[str] = set()
    for r in rows:
        for u in (r["link_post"], r["album_url"]):
            nu = normalize_url(u)
            if nu:
                out.add(nu)
    return out


def get_known_fb_signatures(conn: sqlite3.Connection, limit: int = 250) -> set[str]:
    """Retorna assinaturas (vendedor|prefixo_lds) de posts recentes do Facebook para parada incremental sem permalink."""
    rows = conn.execute(
        "SELECT vendedor_principal, lds_texto FROM anuncios WHERE origens LIKE '%Facebook%' ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    sigs: set[str] = set()
    for r in rows:
        v = strip_accents(r["vendedor_principal"] or "").lower().strip()
        t = re.sub(r"\s+", " ", strip_accents(r["lds_texto"] or "").lower()).strip()[:48]
        if v and v != "facebook" and len(t) >= 12:
            sigs.add(f"{v}|{t}")
    return sigs


def upsert_quarentena(conn: sqlite3.Connection, items: list[dict]) -> int:
    """Insere itens não estruturados na tabela quarentena evitando duplicados por hash."""
    inserted = 0
    for it in items:
        origem = (it.get("origem") or "").strip()
        vendedor = (it.get("vendedor") or "").strip()
        texto = (it.get("texto_bruto") or it.get("texto") or "").strip()
        if not texto:
            continue
        raw_key = f"{origem}|{vendedor}|{texto[:180]}".encode("utf-8", errors="ignore")
        h = hashlib.sha1(raw_key).hexdigest()
        cur = conn.execute(
            "INSERT OR IGNORE INTO quarentena (hash, origem, vendedor, data_post, coletado_em, texto_bruto, link_post, motivo) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                h,
                origem,
                vendedor,
                (it.get("data_post") or "").strip(),
                (it.get("coletado_em") or "").strip(),
                texto[:900],
                normalize_url(it.get("link_post")),
                (it.get("motivo") or "sem_preco_e_qtd_ld").strip(),
            ),
        )
        if cur.rowcount > 0:
            inserted += 1
    conn.commit()
    return inserted


def list_quarentena(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    """Lista itens pendentes da quarentena (mais recentes primeiro)."""
    rows = conn.execute(
        "SELECT id, origem, vendedor, data_post, coletado_em, texto_bruto, link_post, motivo "
        "FROM quarentena WHERE COALESCE(resolvido, 0)=0 ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


_FB_MONTHS = {
    "jan": 1, "janeiro": 1, "january": 1, "enero": 1, "ene": 1,
    "fev": 2, "fevereiro": 2, "feb": 2, "february": 2, "febrero": 2,
    "mar": 3, "marco": 3, "march": 3, "marzo": 3,
    "abr": 4, "abril": 4, "apr": 4, "april": 4,
    "mai": 5, "maio": 5, "may": 5, "mayo": 5,
    "jun": 6, "junho": 6, "june": 6, "junio": 6,
    "jul": 7, "julho": 7, "july": 7, "julio": 7,
    "ago": 8, "agosto": 8, "aug": 8, "august": 8,
    "set": 9, "setembro": 9, "sep": 9, "sept": 9, "september": 9, "septiembre": 9,
    "out": 10, "outubro": 10, "oct": 10, "october": 10, "octubre": 10,
    "nov": 11, "novembro": 11, "november": 11, "noviembre": 11,
    "dez": 12, "dezembro": 12, "dec": 12, "december": 12, "diciembre": 12,
}


def estimate_fb_post_age_hours(data_post: str, now_dt: datetime | None = None) -> float | None:
    """Estima idade (horas) de timestamps relativos ou absolutos (PT/EN/ES) do Facebook."""
    s = strip_accents(data_post or "").strip().lower()
    if not s:
        return None
    if any(k in s for k in ("agora", "just now", "poucos segundos", "a few seconds")):
        return 0.0
    if "ontem" in s or "yesterday" in s or "ayer" in s:
        return 24.0
    if "uma hora" in s or "1 hora" in s or "an hour" in s:
        return 1.0

    # Relativas: min, h, d, sem/w, mes/mo, ano/yr
    m_rel = re.search(
        r"(?:^|\b)(\d+)\s*(min|m|h|hr|hrs|d|sem|w|mes(?:es)?|mo|mos|anos?|yrs?|y)\b",
        s,
    )
    if m_rel and not re.search(r"\b(?:de|del|of)\s+[a-z]{3,}", s):
        val = int(m_rel.group(1))
        unit = m_rel.group(2)
        if unit in ("min", "m"):
            return val / 60.0
        if unit in ("h", "hr", "hrs"):
            return float(val)
        if unit == "d":
            return float(val * 24)
        if unit in ("sem", "w"):
            return float(val * 168)
        if unit.startswith("mes") or unit in ("mo", "mos"):
            return float(val * 720)
        if unit.startswith("ano") or unit in ("yr", "yrs", "y"):
            return float(val * 8760)

    ref = now_dt or datetime.now()
    # DD/MM/YYYY ou DD/MM
    m_slash = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", s)
    if m_slash:
        d, mo = int(m_slash.group(1)), int(m_slash.group(2))
        y_raw = m_slash.group(3)
        y = int(y_raw) + (2000 if y_raw and len(y_raw) == 2 else 0) if y_raw else ref.year
        try:
            dt = datetime(y, mo, d, 12, 0)
            if not y_raw and dt > ref + timedelta(days=2):
                dt = datetime(y - 1, mo, d, 12, 0)
            return max(0.0, (ref - dt).total_seconds() / 3600.0)
        except ValueError:
            pass

    # DD de mes [de YYYY] ou "19 sep [2025]"
    m_dmy = re.search(r"\b(\d{1,2})\s*(?:de\s+|del\s+)?([a-z]{3,12})\.?(?:\s+(?:de\s+)?(\d{4}))?", s)
    if m_dmy and m_dmy.group(2) in _FB_MONTHS:
        d = int(m_dmy.group(1))
        mo = _FB_MONTHS[m_dmy.group(2)]
        y_raw = m_dmy.group(3)
        y = int(y_raw) if y_raw else ref.year
        try:
            dt = datetime(y, mo, d, 12, 0)
            if not y_raw and dt > ref + timedelta(days=2):
                dt = datetime(y - 1, mo, d, 12, 0)
            return max(0.0, (ref - dt).total_seconds() / 3600.0)
        except ValueError:
            pass

    # "September 19[, 2025]" / "Sep 19"
    m_mdy = re.search(r"\b([a-z]{3,12})\.?\s+(\d{1,2})(?:\s*,?\s*(\d{4}))?", s)
    if m_mdy and m_mdy.group(1) in _FB_MONTHS:
        mo = _FB_MONTHS[m_mdy.group(1)]
        d = int(m_mdy.group(2))
        y_raw = m_mdy.group(3)
        y = int(y_raw) if y_raw else ref.year
        try:
            dt = datetime(y, mo, d, 12, 0)
            if not y_raw and dt > ref + timedelta(days=2):
                dt = datetime(y - 1, mo, d, 12, 0)
            return max(0.0, (ref - dt).total_seconds() / 3600.0)
        except ValueError:
            pass

    return None


def cleanup_old_fb_search_zombies(conn: sqlite3.Connection, force: bool = False, max_age_hours: float = 168.0) -> int:
    """Arquiva como vendido ('post_antigo_fb') anúncios antigos do FB puxados por busca antes do filtro de data."""
    if not force and get_meta(conn, "cleanup_fb_old_search_v1") == "done":
        return 0
    rows = conn.execute(
        "SELECT id, data_post, primeira_vez_visto, origens FROM anuncios WHERE status='ativo' AND origens LIKE 'Facebook%'"
    ).fetchall()
    now_dt = datetime.now()
    now_s = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    to_archive: list[int] = []
    batch_start = datetime(2026, 12, 17, 3, 0)
    batch_end = datetime(2026, 12, 17, 14, 30)
    for r in rows:
        dp = str(r["data_post"] or "").strip()
        age_h = estimate_fb_post_age_hours(dp, now_dt=now_dt) if dp else None
        if age_h is not None and age_h > max_age_hours:
            to_archive.append(int(r["id"]))
            continue
        if not dp:
            fv_dt = _parse_dt(str(r["primeira_vez_visto"] or ""))
            if fv_dt != datetime.min and batch_start <= fv_dt <= batch_end:
                to_archive.append(int(r["id"]))
    if to_archive:
        conn.executemany(
            "UPDATE anuncios SET status='vendido', vendido_em=?, vendido_motivo='post_antigo_fb', "
            "preco_vendido_brl=COALESCE(preco_vendido_brl, preco_brl), discord_notificado=1 "
            "WHERE id=? AND status='ativo'",
            [(now_s, aid) for aid in to_archive],
        )
    set_meta(conn, "cleanup_fb_old_search_v1", "done")
    conn.commit()
    return len(to_archive)


def backfill_real_post_dates_and_fixes(conn: sqlite3.Connection, force: bool = False) -> int:
    """Migração one-shot: normaliza data_post relativos/US para dd/mm/YYYY HH:MM e limpa 'NAT 5 LD' falso."""
    if not force and get_meta(conn, "backfill_post_dates_v1") == "done":
        return 0
    rows = conn.execute(
        "SELECT id, status, data_post, primeira_vez_visto, ultima_vez_visto, qtd_lds, lds_texto, lds_canonicos, preco_brl "
        "FROM anuncios WHERE status IN ('ativo', 'vendido', 'expirado')"
    ).fetchall()
    changed = 0
    for r in rows:
        aid = int(r["id"])
        raw_dp = str(r["data_post"] or "").strip()
        if raw_dp:
            ref_dt = _parse_dt(str(r["primeira_vez_visto"] or r["ultima_vez_visto"] or ""))
            norm_dp = normalize_post_date_str(raw_dp, ref_dt=ref_dt if ref_dt != datetime.min else None)
            if norm_dp and norm_dp != raw_dp:
                conn.execute("UPDATE anuncios SET data_post=? WHERE id=?", (norm_dp, aid))
                changed += 1
        # Corrige casos como "NAT 5 LD LAIMA" (1 LD) salvos como 5 LDs
        if str(r["status"] or "") == "ativo" and to_int(r["qtd_lds"]) == 5:
            txt = str(r["lds_texto"] or "")
            canons = _parse_canon_lds(r["lds_canonicos"])
            p = to_num(r["preco_brl"])
            if re.search(r"\bnat\s*5\s*ld\b", txt, re.I) and len(canons) <= 1 and (p is None or p <= 180):
                conn.execute("UPDATE anuncios SET status='ignorado', discord_notificado=1 WHERE id=?", (aid,))
                changed += 1
    set_meta(conn, "backfill_post_dates_v1", "done")
    conn.commit()
    return changed


def sync_tiers_v4_once(conn: sqlite3.Connection, force: bool = False) -> int:
    """Sincronização one-shot da hierarquia v4 (SSS/SS/S+/S/A/B/C) em tier_lds, anuncios e ld_market_value."""
    global _JSON_TIER_MAP_CACHE
    if not force and get_meta(conn, "tiers_v4_synced") == "done":
        return 0
    _JSON_TIER_MAP_CACHE = None
    tiers_json = Path(__file__).resolve().parent / "tiers_ld.json"
    if tiers_json.exists():
        sync_tiers_from_json(conn, tiers_json)
    rows = conn.execute("SELECT ld_canonico, tier FROM tier_lds").fetchall()
    for r in rows:
        conn.execute(
            "UPDATE ld_market_value SET tier_atual=?, tier_sugerido=CASE WHEN ? IN ('SSS','SS','S+') THEN '' ELSE tier_sugerido END WHERE ld_canonico=?",
            (r["tier"], r["tier"], r["ld_canonico"]),
        )
    set_meta(conn, "tiers_v4_synced", "done")
    conn.commit()
    return len(rows)


def clean_ld_market_value_v4_once(conn: sqlite3.Connection, force: bool = False) -> int:
    """Remove registros antigos não-canônicos de ld_market_value (mantém apenas os LD5 de tier_lds)."""
    if not force and get_meta(conn, "tiers_v4_clean_lmv") == "done":
        return 0
    cur = conn.execute("DELETE FROM ld_market_value WHERE ld_canonico NOT IN (SELECT ld_canonico FROM tier_lds)")
    removed = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    set_meta(conn, "tiers_v4_clean_lmv", "done")
    conn.commit()
    return removed


def sync_tiers_v5_once(conn: sqlite3.Connection, force: bool = False) -> int:
    """Sincronização one-shot v5 (Laima S, 51LV3R S, Trix/Yennefer Dark B, Kiara Speed Lead)."""
    global _JSON_TIER_MAP_CACHE
    if not force and get_meta(conn, "tiers_v5_synced") == "done":
        return 0
    _JSON_TIER_MAP_CACHE = None
    tiers_json = Path(__file__).resolve().parent / "tiers_ld.json"
    if tiers_json.exists():
        sync_tiers_from_json(conn, tiers_json)
    conn.execute("DELETE FROM ld_market_value WHERE ld_canonico NOT IN (SELECT ld_canonico FROM tier_lds)")
    rows = conn.execute("SELECT ld_canonico, tier FROM tier_lds").fetchall()
    for r in rows:
        conn.execute(
            "INSERT OR IGNORE INTO ld_market_value (ld_canonico, tier_atual) VALUES (?, ?)",
            (r["ld_canonico"], r["tier"]),
        )
        conn.execute(
            "UPDATE ld_market_value SET tier_atual=?, tier_sugerido=CASE WHEN ? IN ('SSS','SS','S+') THEN '' ELSE tier_sugerido END WHERE ld_canonico=?",
            (r["tier"], r["tier"], r["ld_canonico"]),
        )
    set_meta(conn, "tiers_v5_synced", "done")
    conn.commit()
    return len(rows)


def cleanup_legacy_bad_rows(conn: sqlite3.Connection, force: bool = False) -> dict:
    """Limpeza one-shot de linhas legadas corrompidas e migração de expiradas para vendidas (sem repost)."""
    migrated_sold = migrate_expired_to_sold(conn, force=force)
    archived_fb_old = cleanup_old_fb_search_zombies(conn, force=force)
    backfilled_dates = backfill_real_post_dates_and_fixes(conn, force=force)
    tiers_v4_n = sync_tiers_v4_once(conn, force=force)
    lmv_removed = clean_ld_market_value_v4_once(conn, force=force)
    tiers_v5_n = sync_tiers_v5_once(conn, force=force)
    if not force and get_meta(conn, "cleanup_legacy_v2") == "done":
        tot = migrated_sold + archived_fb_old + backfilled_dates + (1 if tiers_v4_n > 0 else 0) + (1 if lmv_removed > 0 else 0) + (1 if tiers_v5_n > 0 else 0)
        return {
            "skipped": tot == 0,
            "ignored_ineligible": 0,
            "ignored_scrolls": 0,
            "fixed_speed_price": 0,
            "fixed_latam_suspect": 0,
            "migrated_sold": migrated_sold,
            "archived_fb_old": archived_fb_old,
            "backfilled_dates": backfilled_dates,
            "tiers_v4_synced": tiers_v4_n,
            "lmv_removed": lmv_removed,
            "tiers_v5_synced": tiers_v5_n,
            "total_changed": tot,
        }

    _, patterns = load_tier_dictionary(conn)
    rows = conn.execute("SELECT * FROM anuncios WHERE status='ativo'").fetchall()

    ignored_ineligible = 0
    ignored_scrolls = 0
    fixed_speed_price = 0
    fixed_latam_suspect = 0

    for r in rows:
        row = dict(r)
        aid = int(row["id"])
        qtd = to_int(row.get("qtd_lds"))
        luci = bool(row.get("tem_lucifer"))

        # 0) Contas legadas inelegíveis (0 LD, 1 LD ou 2 LDs sem Lúcifer)
        if qtd is not None and (qtd < 2 or (qtd == 2 and not luci)):
            conn.execute("UPDATE anuncios SET status='ignorado' WHERE id=?", (aid,))
            ignored_ineligible += 1
            continue

        price = to_num(row.get("preco_brl"))
        if price is None:
            continue

        # 1) 20+ LDs com preço irreal e poucos monstros nomeados (ex.: "20 LDs" pergaminhos de invocação)
        if qtd is not None and qtd >= 15 and price < (qtd * 150):
            canon = extract_canonical_lds(str(row.get("lds_texto") or ""), patterns)
            if len(canon) < 5:
                conn.execute("UPDATE anuncios SET status='ignorado' WHERE id=?", (aid,))
                ignored_scrolls += 1
                continue

        # 2) Velocidade de runa capturada como preço (ex.: Vio +202 -> R$ 202 em conta de 8 LDs)
        speed_nums = set(re.findall(r"\b\d{3}\b", str(row.get("runas_speed") or "")))
        price_str = str(int(round(price)))
        if is_price_suspect(qtd, price) and price_str in speed_nums:
            conn.execute(
                "UPDATE anuncios SET preco_brl=NULL, preco_inicial_brl=NULL, obs_preco='A combinar' WHERE id=?",
                (aid,),
            )
            fixed_speed_price += 1
            continue

        # 3) Anúncio LATAM/gringo com preço suspeito (ex.: USD/CLP/MXN lido em R$ baixo demais)
        if is_latam_or_foreign(row) and is_price_suspect(qtd, price):
            conn.execute(
                "UPDATE anuncios SET preco_brl=NULL, preco_inicial_brl=NULL, obs_preco='[LATAM] A combinar' WHERE id=?",
                (aid,),
            )
            fixed_latam_suspect += 1

    set_meta(conn, "cleanup_legacy_v2", "done")
    conn.commit()
    total_changed = ignored_ineligible + ignored_scrolls + fixed_speed_price + fixed_latam_suspect + migrated_sold + archived_fb_old + backfilled_dates
    return {
        "skipped": False,
        "ignored_ineligible": ignored_ineligible,
        "ignored_scrolls": ignored_scrolls,
        "fixed_speed_price": fixed_speed_price,
        "fixed_latam_suspect": fixed_latam_suspect,
        "migrated_sold": migrated_sold,
        "archived_fb_old": archived_fb_old,
        "backfilled_dates": backfilled_dates,
        "total_changed": total_changed,
    }


def _parse_date_only(s: str):
    txt = str(s or "").strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(txt[:19], fmt).date()
        except ValueError:
            continue
    return None


def _detect_lucifer_text(lds_texto: str, titulo: str = "") -> int:
    low = strip_accents(f"{lds_texto} {titulo}").lower()
    return 1 if re.search(r"\bluci(?:fer)?\b", low) else 0


def _enrich_inventory_row(row: dict, usd_brl: float) -> dict:
    c_comp = float(to_num(row.get("custo_compra_brl")) or 0.0)
    c_mid = float(to_num(row.get("custo_mid_brl")) or 0.0)
    custo_total = round(c_comp + c_mid, 2)
    row["custo_compra_brl"] = round(c_comp, 2)
    row["custo_mid_brl"] = round(c_mid, 2)
    row["custo_total_brl"] = custo_total

    st = str(row.get("status") or "estoque").lower()
    d_start = _parse_date_only(row.get("data_compra") or "") or _parse_date_only(row.get("criado_em") or "")
    d_end = (_parse_date_only(row.get("data_venda") or "") or _parse_date_only(row.get("atualizado_em") or "")) if st == "vendida" else datetime.now().date()
    row["dias_giro"] = max(0, (d_end - d_start).days) if (d_start and d_end) else None

    for key, field, fee_pct in (
        ("pa", "preco_pa_usd", PLATFORM_FEES["PlayerAuctions"]),
        ("eld", "preco_eldorado_usd", PLATFORM_FEES["Eldorado"]),
        ("g2g", "preco_g2g_usd", PLATFORM_FEES["G2G"]),
    ):
        p_usd = to_num(row.get(field))
        if p_usd is not None and p_usd > 0:
            net_brl = calc_real_net_brl(float(p_usd), usd_brl, fee_pct=fee_pct)
            profit_brl = round(net_brl - custo_total)
            roi_pct = round((profit_brl / custo_total) * 100) if custo_total > 0 else None
        else:
            net_brl = profit_brl = roi_pct = None
        row[f"est_{key}_net_brl"] = net_brl
        row[f"est_{key}_profit_brl"] = profit_brl
        row[f"est_{key}_roi_pct"] = roi_pct

    liq = to_num(row.get("liquido_brl"))
    if st == "vendida" and liq is not None:
        lucro_real = round(float(liq) - custo_total, 2)
        roi_real = round((lucro_real / custo_total) * 100, 1) if custo_total > 0 else None
    else:
        lucro_real = None
        roi_real = None
    row["lucro_real_brl"] = lucro_real
    row["roi_real_pct"] = roi_real
    return row


def list_inventory(conn: sqlite3.Connection, fx_rates: dict[str, float] | None = None) -> list[dict]:
    """Lista todas as contas do Meu Estoque enriquecidas com lucro/ROI estimado e real."""
    rates = fx_rates or get_fx_rates(conn)
    usd_brl = float(rates.get("USD", USD_TO_BRL))
    rows = conn.execute(
        "SELECT * FROM meu_estoque ORDER BY CASE WHEN status='estoque' THEN 0 ELSE 1 END, id DESC"
    ).fetchall()
    return [_enrich_inventory_row(dict(r), usd_brl) for r in rows]


def upsert_inventory_item(
    conn: sqlite3.Connection,
    item: dict,
    fx_rates: dict[str, float] | None = None,
) -> dict:
    """Insere ou atualiza uma conta em meu_estoque (sem armazenar senhas)."""
    rates = fx_rates or get_fx_rates(conn)
    usd_brl = float(rates.get("USD", USD_TO_BRL))
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    iid = to_int(item.get("id"))
    existing = None
    if iid:
        existing = conn.execute("SELECT * FROM meu_estoque WHERE id=?", (iid,)).fetchone()
        existing = dict(existing) if existing else None

    lds_texto = str(item.get("lds_texto") if "lds_texto" in item else (existing or {}).get("lds_texto") or "").strip()
    titulo = str(item.get("titulo") if "titulo" in item else (existing or {}).get("titulo") or lds_texto[:80]).strip()
    if not titulo and lds_texto:
        titulo = lds_texto[:80]
    servidor = str(item.get("servidor") if "servidor" in item else (existing or {}).get("servidor") or "Global").strip() or "Global"
    qtd_lds = to_int(item.get("qtd_lds")) if "qtd_lds" in item else (existing or {}).get("qtd_lds")
    tem_lucifer = (
        int(bool(item.get("tem_lucifer")))
        if "tem_lucifer" in item
        else _detect_lucifer_text(lds_texto, titulo)
    )
    anuncio_id = to_int(item.get("anuncio_id")) if "anuncio_id" in item else (existing or {}).get("anuncio_id")
    email_dedicado = str(item.get("email_dedicado") if "email_dedicado" in item else (existing or {}).get("email_dedicado") or "").strip()[:120]
    imgur_url = str(item.get("imgur_url") if "imgur_url" in item else (existing or {}).get("imgur_url") or "").strip()[:240]
    custo_compra = float(to_num(item.get("custo_compra_brl")) or 0.0) if "custo_compra_brl" in item else float((existing or {}).get("custo_compra_brl") or 0.0)
    custo_mid = float(to_num(item.get("custo_mid_brl")) or 0.0) if "custo_mid_brl" in item else float((existing or {}).get("custo_mid_brl") or 0.0)
    data_compra = str(item.get("data_compra") if "data_compra" in item else (existing or {}).get("data_compra") or datetime.now().strftime("%Y-%m-%d")).strip()[:20]

    preco_pa = to_num(item.get("preco_pa_usd")) if "preco_pa_usd" in item else (existing or {}).get("preco_pa_usd")
    preco_eld = to_num(item.get("preco_eldorado_usd")) if "preco_eldorado_usd" in item else (existing or {}).get("preco_eldorado_usd")
    preco_g2g = to_num(item.get("preco_g2g_usd")) if "preco_g2g_usd" in item else (existing or {}).get("preco_g2g_usd")

    status = str(item.get("status") if "status" in item else (existing or {}).get("status") or "estoque").strip().lower()
    if status not in ("estoque", "vendida"):
        status = "estoque"

    plat = str(item.get("plataforma_venda") if "plataforma_venda" in item else (existing or {}).get("plataforma_venda") or "").strip()[:40]
    p_venda = to_num(item.get("preco_venda_usd")) if "preco_venda_usd" in item else (existing or {}).get("preco_venda_usd")
    taxa_pct = to_num(item.get("taxa_pct")) if "taxa_pct" in item else (existing or {}).get("taxa_pct")
    if taxa_pct is None and plat:
        taxa_pct = PLATFORM_FEES.get(plat, 10.0)
    liq = to_num(item.get("liquido_brl")) if "liquido_brl" in item else (existing or {}).get("liquido_brl")
    if status == "vendida" and liq is None and p_venda is not None and p_venda > 0:
        fee = float(taxa_pct if taxa_pct is not None else PLATFORM_FEES.get(plat, 10.0))
        liq = float(calc_real_net_brl(float(p_venda), usd_brl, fee_pct=fee))
    data_venda = str(item.get("data_venda") if "data_venda" in item else (existing or {}).get("data_venda") or "").strip()[:20]
    notas = str(item.get("notas") if "notas" in item else (existing or {}).get("notas") or "").strip()[:500]

    params = (
        anuncio_id, titulo, servidor, qtd_lds, tem_lucifer, lds_texto, email_dedicado, imgur_url,
        custo_compra, custo_mid, data_compra, preco_pa, preco_eld, preco_g2g,
        status, plat, p_venda, taxa_pct, liq, data_venda, notas, now_s,
    )
    if existing:
        conn.execute(
            "UPDATE meu_estoque SET anuncio_id=?, titulo=?, servidor=?, qtd_lds=?, tem_lucifer=?, lds_texto=?, "
            "email_dedicado=?, imgur_url=?, custo_compra_brl=?, custo_mid_brl=?, data_compra=?, preco_pa_usd=?, "
            "preco_eldorado_usd=?, preco_g2g_usd=?, status=?, plataforma_venda=?, preco_venda_usd=?, taxa_pct=?, "
            "liquido_brl=?, data_venda=?, notas=?, atualizado_em=? WHERE id=?",
            (*params, existing["id"]),
        )
        saved_id = existing["id"]
    else:
        cur = conn.execute(
            "INSERT INTO meu_estoque (anuncio_id, titulo, servidor, qtd_lds, tem_lucifer, lds_texto, "
            "email_dedicado, imgur_url, custo_compra_brl, custo_mid_brl, data_compra, preco_pa_usd, "
            "preco_eldorado_usd, preco_g2g_usd, status, plataforma_venda, preco_venda_usd, taxa_pct, "
            "liquido_brl, data_venda, notas, atualizado_em, criado_em) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*params, now_s),
        )
        saved_id = int(cur.lastrowid)
    conn.commit()
    row = conn.execute("SELECT * FROM meu_estoque WHERE id=?", (saved_id,)).fetchone()
    return _enrich_inventory_row(dict(row), usd_brl)


def mark_inventory_sold(
    conn: sqlite3.Connection,
    item_id: int,
    plataforma: str,
    preco_venda_usd: float,
    taxa_pct: float | None = None,
    liquido_brl: float | None = None,
    data_venda: str = "",
    fx_rates: dict[str, float] | None = None,
) -> dict | None:
    """Registra venda realizada de uma conta do Meu Estoque."""
    row = conn.execute("SELECT * FROM meu_estoque WHERE id=?", (int(item_id),)).fetchone()
    if not row:
        return None
    plat = (plataforma or "Eldorado").strip()
    fee = float(taxa_pct) if taxa_pct is not None else PLATFORM_FEES.get(plat, 10.0)
    return upsert_inventory_item(
        conn,
        {
            "id": int(item_id),
            "status": "vendida",
            "plataforma_venda": plat,
            "preco_venda_usd": float(preco_venda_usd),
            "taxa_pct": fee,
            "liquido_brl": liquido_brl,
            "data_venda": (data_venda or datetime.now().strftime("%Y-%m-%d")).strip(),
        },
        fx_rates=fx_rates,
    )


def delete_inventory_item(conn: sqlite3.Connection, item_id: int) -> bool:
    cur = conn.execute("DELETE FROM meu_estoque WHERE id=?", (int(item_id),))
    conn.commit()
    return cur.rowcount > 0


def get_calibrated_floor_overrides(conn: sqlite3.Connection) -> dict[int, tuple[int, int]]:
    """Retorna faixas (piso, teto) em USD calibradas por qtd_lds quando houver >= 2 vendas reais na faixa."""
    rows = conn.execute(
        "SELECT qtd_lds, preco_venda_usd, servidor FROM meu_estoque "
        "WHERE status='vendida' AND preco_venda_usd IS NOT NULL AND preco_venda_usd > 0 AND qtd_lds IS NOT NULL"
    ).fetchall()
    by_qtd: dict[int, list[float]] = {}
    for r in rows:
        q = to_int(r["qtd_lds"])
        p = to_num(r["preco_venda_usd"])
        if q is None or p is None or p <= 0:
            continue
        srv_f = SERVER_RESALE_FACTOR.get(norm_server(r["servidor"] or "Global"), 1.0)
        by_qtd.setdefault(q, []).append(float(p) / (srv_f if srv_f > 0 else 1.0))
    overrides: dict[int, tuple[int, int]] = {}
    for q, vals in by_qtd.items():
        if len(vals) >= 2:
            avg_usd = sum(vals) / len(vals)
            overrides[q] = (max(10, round(avg_usd * 0.85)), max(15, round(avg_usd * 1.15)))
    return overrides


def upsert_market_floor(
    conn: sqlite3.Connection,
    plataforma: str,
    servidor: str,
    qtd_lds: int,
    amostras: int = 0,
    min_real_usd: float | None = None,
    p10_usd: float | None = None,
    p25_usd: float | None = None,
    p50_usd: float | None = None,
    p75_usd: float | None = None,
    top_links: list[dict] | None = None,
    fonte: str = "api_eldorado",
    atualizado_em: str | None = None,
) -> dict:
    """Grava ou atualiza piso internacional (Eldorado/PlayerAuctions) por servidor e qtd_lds."""
    now_s = atualizado_em or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    links_json = json.dumps(list(top_links or [])[:5], ensure_ascii=False)
    conn.execute(
        """INSERT INTO market_floors_intl (
               plataforma, servidor, qtd_lds, amostras, min_real_usd, p10_usd,
               p25_usd, p50_usd, p75_usd, top_links_json, fonte, atualizado_em
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(plataforma, servidor, qtd_lds) DO UPDATE SET
               amostras=excluded.amostras,
               min_real_usd=excluded.min_real_usd,
               p10_usd=excluded.p10_usd,
               p25_usd=excluded.p25_usd,
               p50_usd=excluded.p50_usd,
               p75_usd=excluded.p75_usd,
               top_links_json=excluded.top_links_json,
               fonte=excluded.fonte,
               atualizado_em=excluded.atualizado_em""",
        (
            str(plataforma),
            str(servidor),
            int(qtd_lds),
            int(amostras or 0),
            to_num(min_real_usd),
            to_num(p10_usd),
            to_num(p25_usd),
            to_num(p50_usd),
            to_num(p75_usd),
            links_json,
            str(fonte or "api_eldorado"),
            now_s,
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM market_floors_intl WHERE plataforma=? AND servidor=? AND qtd_lds=?",
        (str(plataforma), str(servidor), int(qtd_lds)),
    ).fetchone()
    d = dict(row) if row else {}
    try:
        d["top_links"] = json.loads(d.get("top_links_json") or "[]")
    except Exception:
        d["top_links"] = []
    return d


def list_market_floors(conn: sqlite3.Connection) -> list[dict]:
    """Lista pisos internacionais ordenados por servidor, qtd_lds e plataforma."""
    rows = conn.execute(
        "SELECT * FROM market_floors_intl ORDER BY servidor ASC, qtd_lds ASC, plataforma ASC"
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        d = dict(r)
        try:
            d["top_links"] = json.loads(d.get("top_links_json") or "[]")
        except Exception:
            d["top_links"] = []
        out.append(d)
    return out


def _select_effective_intl_floors(
    conn: sqlite3.Connection, server: str = "Global", max_age_days: int = 30
) -> tuple[dict[int, tuple[int, int]], dict[int, str]]:
    """Resolve hierarquia de pisos: 1) Vendas reais >=2 -> 2) Eldorado/PA ao vivo -> 3) Tabela base."""
    own = get_calibrated_floor_overrides(conn)
    overrides: dict[int, tuple[int, int]] = dict(own)
    sources: dict[int, str] = {q: "Vendas reais" for q in own}

    cutoff = datetime.now() - timedelta(days=max(1, int(max_age_days)))
    rows = conn.execute(
        "SELECT * FROM market_floors_intl WHERE servidor = ? ORDER BY qtd_lds ASC",
        (server,),
    ).fetchall()
    by_q: dict[int, dict[str, dict]] = {}
    for r in rows:
        d = dict(r)
        dt = _parse_dt(d.get("atualizado_em") or "")
        if dt == datetime.min or dt < cutoff:
            continue
        q = to_int(d.get("qtd_lds"))
        if q is None:
            continue
        by_q.setdefault(q, {})[str(d.get("plataforma") or "")] = d

    source_labels = {
        "api_eldorado": "Eldorado ao vivo",
        "assistido_pa": "PA assistido",
        "manual": "Manual UI",
        "projecao_eldorado": "Proj. Eldorado",
    }

    for q, plats in by_q.items():
        if q in overrides:
            continue
        eld = plats.get("Eldorado")
        pa = plats.get("PlayerAuctions")
        chosen = None
        if pa and str(pa.get("fonte") or "") == "manual":
            chosen = pa
        elif eld and ((to_int(eld.get("amostras")) or 0) >= 3 or str(eld.get("fonte") or "") == "manual"):
            chosen = eld
        elif pa and str(pa.get("fonte") or "") in ("assistido_pa", "manual"):
            chosen = pa

        if not chosen:
            continue
        base_floor = (
            to_num(chosen.get("p10_usd"))
            or (float(chosen.get("p25_usd")) * 0.85 if to_num(chosen.get("p25_usd")) else None)
            or to_num(chosen.get("min_real_usd"))
        )
        if base_floor is None or base_floor <= 0:
            continue
        static_pair = g2g_floor_for_lds(q)
        if static_pair:
            lo_bound = static_pair[0] * 0.50
            hi_bound = static_pair[0] * 3.00
            if base_floor < lo_bound or base_floor > hi_bound:
                base_floor = max(lo_bound, min(hi_bound, base_floor))
        floor_usd = max(10, round(float(base_floor)))
        raw_ceil = (
            float(chosen.get("p25_usd")) * 1.05
            if to_num(chosen.get("p25_usd"))
            else (
                float(chosen.get("p50_usd")) * 0.72
                if to_num(chosen.get("p50_usd"))
                else round(floor_usd * 1.25)
            )
        )
        ceil_usd = max(floor_usd + 25, round(float(raw_ceil)))
        overrides[q] = (floor_usd, ceil_usd)
        sources[q] = source_labels.get(str(chosen.get("fonte") or ""), "Eldorado ao vivo")

    return overrides, sources


def get_effective_floor_overrides(
    conn: sqlite3.Connection, server: str = "Global", max_age_days: int = 30
) -> dict[int, tuple[int, int]]:
    """Retorna pisos USD efetivos (Vendas reais >=2 -> Eldorado/PA ao vivo -> fallback estático)."""
    overrides, _ = _select_effective_intl_floors(conn, server=server, max_age_days=max_age_days)
    return overrides


def get_effective_floor_sources(
    conn: sqlite3.Connection, server: str = "Global", max_age_days: int = 30
) -> dict[int, str]:
    """Retorna o rótulo da fonte ativa para cada qtd_lds calibrada."""
    _, sources = _select_effective_intl_floors(conn, server=server, max_age_days=max_age_days)
    return sources


def compute_br_ld_liquidity(conn: sqlite3.Connection, days: int = 30) -> dict[str, dict]:
    """Calcula liquidez e mediana de preço real BR por LD canônico nos últimos N dias."""
    cutoff = datetime.now() - timedelta(days=max(1, int(days)))
    rows = conn.execute(
        "SELECT id, status, qtd_lds, preco_brl, preco_vendido_brl, vendido_em, ultima_vez_visto, primeira_vez_visto, "
        "lds_canonicos, moeda, idioma, obs_preco, origens FROM anuncios WHERE status IN ('ativo', 'vendido')"
    ).fetchall()
    agg: dict[str, dict] = {}
    for r in rows:
        d = dict(r)
        if is_latam_or_foreign(d):
            continue
        canons = _parse_canon_lds(d.get("lds_canonicos"))
        if not canons:
            continue
        st = str(d.get("status") or "ativo").lower()
        q = to_int(d.get("qtd_lds"))
        p_raw = to_num(d.get("preco_vendido_brl") if st == "vendido" else d.get("preco_brl"))
        if p_raw is None and st == "vendido":
            p_raw = to_num(d.get("preco_brl"))
        valid_price = float(p_raw) if (p_raw and p_raw > 0 and not is_price_suspect(q, p_raw)) else None

        is_recent_sold = False
        if st == "vendido":
            dt_sold = _parse_dt(d.get("vendido_em") or d.get("ultima_vez_visto") or d.get("primeira_vez_visto") or "")
            is_recent_sold = (dt_sold == datetime.min) or (dt_sold >= cutoff)

        for ld in set(canons):
            cur = agg.setdefault(ld, {"vendidos_30d": 0, "ativos_agora": 0, "_prices": []})
            if st == "ativo":
                cur["ativos_agora"] += 1
            elif is_recent_sold:
                cur["vendidos_30d"] += 1
            if valid_price is not None:
                cur["_prices"].append(valid_price)

    out: dict[str, dict] = {}
    for ld, cur in agg.items():
        v = cur["vendidos_30d"]
        a = cur["ativos_agora"]
        prices = sorted(cur["_prices"])
        out[ld] = {
            "vendidos_30d": v,
            "ativos_agora": a,
            "taxa_giro_pct": round((v / max(1, v + a)) * 100.0, 1),
            "preco_br_p50": round(statistics.median(prices)) if prices else None,
            "amostras_br": len(prices),
        }
    return out


def upsert_ld_market_values(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Persiste métricas combinadas de mercado (USD + RTA + liquidez BR) por LD canônico."""
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    count = 0
    for item in rows:
        ld = str(item.get("ld_canonico") or "").strip()
        if not ld:
            continue
        conn.execute(
            """INSERT INTO ld_market_value (
                   ld_canonico, tier_atual, amostras_eld, preco_eld_med_usd, premio_usd,
                   rta_win_rate, rta_pick_rate, rta_role, rta_fonte,
                   vendidos_30d, ativos_agora, taxa_giro_pct, preco_br_p50,
                   valor_score, tendencia, tier_sugerido, atualizado_em
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(ld_canonico) DO UPDATE SET
                   tier_atual=excluded.tier_atual,
                   amostras_eld=excluded.amostras_eld,
                   preco_eld_med_usd=excluded.preco_eld_med_usd,
                   premio_usd=excluded.premio_usd,
                   rta_win_rate=excluded.rta_win_rate,
                   rta_pick_rate=excluded.rta_pick_rate,
                   rta_role=excluded.rta_role,
                   rta_fonte=excluded.rta_fonte,
                   vendidos_30d=excluded.vendidos_30d,
                   ativos_agora=excluded.ativos_agora,
                   taxa_giro_pct=excluded.taxa_giro_pct,
                   preco_br_p50=excluded.preco_br_p50,
                   valor_score=excluded.valor_score,
                   tendencia=excluded.tendencia,
                   tier_sugerido=excluded.tier_sugerido,
                   atualizado_em=excluded.atualizado_em""",
            (
                ld,
                str(item.get("tier_atual") or ""),
                int(item.get("amostras_eld") or 0),
                to_num(item.get("preco_eld_med_usd")),
                to_num(item.get("premio_usd")),
                to_num(item.get("rta_win_rate")),
                to_num(item.get("rta_pick_rate")),
                str(item.get("rta_role") or ""),
                str(item.get("rta_fonte") or ""),
                int(item.get("vendidos_30d") or 0),
                int(item.get("ativos_agora") or 0),
                float(item.get("taxa_giro_pct") or 0.0),
                to_num(item.get("preco_br_p50")),
                float(item.get("valor_score") or 0.0),
                str(item.get("tendencia") or "⚖️ Estável"),
                str(item.get("tier_sugerido") or ""),
                str(item.get("atualizado_em") or now_s),
            ),
        )
        count += 1
    conn.commit()
    return count


def list_ld_market_values(conn: sqlite3.Connection) -> list[dict]:
    """Lista ranking de LDs por valor de mercado e meta RTA."""
    rows = conn.execute(
        "SELECT * FROM ld_market_value ORDER BY valor_score DESC, COALESCE(premio_usd, -9999) DESC, ld_canonico ASC"
    ).fetchall()
    return [dict(r) for r in rows]


def apply_tier_suggestion(
    conn: sqlite3.Connection, ld_canonico: str, new_tier: str, tiers_json_path: Path | None = None
) -> dict | None:
    """Aplica mudança de tier aprovada em tier_lds, ld_market_value, anuncios e tiers_ld.json."""
    global _JSON_TIER_MAP_CACHE
    ld = str(ld_canonico or "").strip()
    tier = str(new_tier or "").strip().upper()
    if not ld or tier not in ("SSS", "SS", "S+", "S", "A", "B", "C"):
        return None
    peso = TIER_WEIGHT.get(tier, 5)
    cur = conn.execute(
        "UPDATE tier_lds SET tier=?, peso=? WHERE ld_canonico=?",
        (tier, peso, ld),
    )
    if cur.rowcount == 0:
        conn.execute(
            "INSERT OR IGNORE INTO tier_lds (ld_canonico, tier, peso, aliases) VALUES (?, ?, ?, ?)",
            (ld, tier, peso, ld.lower()),
        )
    conn.execute(
        "UPDATE ld_market_value SET tier_atual=?, tier_sugerido='' WHERE ld_canonico=?",
        (tier, ld),
    )
    conn.commit()
    _JSON_TIER_MAP_CACHE = None

    if tiers_json_path is None:
        tiers_json_path = Path(__file__).resolve().parent / "tiers_ld.json"
    if tiers_json_path.exists():
        try:
            data = json.loads(tiers_json_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                found_entry = False
                for entry in data:
                    if isinstance(entry, dict) and str(entry.get("ld") or "").strip().lower() == ld.lower():
                        entry["tier"] = tier
                        found_entry = True
                        break
                if not found_entry:
                    data.append({"ld": ld, "tier": tier, "aliases": ld.lower()})
                tiers_json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass

    recompute_all_tiers(conn)
    row = conn.execute("SELECT * FROM ld_market_value WHERE ld_canonico=?", (ld,)).fetchone()
    return dict(row) if row else {"ld_canonico": ld, "tier_atual": tier, "tier_sugerido": ""}


def upsert_inventory_eval(conn: sqlite3.Connection, ev: dict) -> dict:
    """Grava previsão real de mercado para uma conta específica do Meu Estoque."""
    iid = int(ev.get("inventory_id") or 0)
    if iid <= 0:
        raise ValueError("inventory_id inválido")
    now_s = ev.get("atualizado_em") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    comps = ev.get("comps") if isinstance(ev.get("comps"), list) else []
    comps_json = ev.get("comps_json") or json.dumps(comps[:4], ensure_ascii=False)
    conn.execute(
        """INSERT INTO inventory_price_eval (
               inventory_id, fast_eld_usd, fair_eld_usd, ceil_eld_usd,
               fast_pa_usd, fair_pa_usd, ceil_pa_usd,
               fast_profit_brl, fair_profit_brl, post_skrill_fair_brl,
               diagnostico, diff_pct, comps_count, comps_json, notas_calculo, atualizado_em
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(inventory_id) DO UPDATE SET
               fast_eld_usd=excluded.fast_eld_usd,
               fair_eld_usd=excluded.fair_eld_usd,
               ceil_eld_usd=excluded.ceil_eld_usd,
               fast_pa_usd=excluded.fast_pa_usd,
               fair_pa_usd=excluded.fair_pa_usd,
               ceil_pa_usd=excluded.ceil_pa_usd,
               fast_profit_brl=excluded.fast_profit_brl,
               fair_profit_brl=excluded.fair_profit_brl,
               post_skrill_fair_brl=excluded.post_skrill_fair_brl,
               diagnostico=excluded.diagnostico,
               diff_pct=excluded.diff_pct,
               comps_count=excluded.comps_count,
               comps_json=excluded.comps_json,
               notas_calculo=excluded.notas_calculo,
               atualizado_em=excluded.atualizado_em""",
        (
            iid,
            to_num(ev.get("fast_eld_usd")),
            to_num(ev.get("fair_eld_usd")),
            to_num(ev.get("ceil_eld_usd")),
            to_num(ev.get("fast_pa_usd")),
            to_num(ev.get("fair_pa_usd")),
            to_num(ev.get("ceil_pa_usd")),
            to_num(ev.get("fast_profit_brl")),
            to_num(ev.get("fair_profit_brl")),
            to_num(ev.get("post_skrill_fair_brl")),
            str(ev.get("diagnostico") or ""),
            to_num(ev.get("diff_pct")),
            int(ev.get("comps_count") or len(comps)),
            comps_json,
            str(ev.get("notas_calculo") or ""),
            now_s,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM inventory_price_eval WHERE inventory_id=?", (iid,)).fetchone()
    d = dict(row) if row else {}
    try:
        d["comps"] = json.loads(d.get("comps_json") or "[]")
    except Exception:
        d["comps"] = []
    return d


def list_inventory_evals(conn: sqlite3.Connection) -> dict[str, dict]:
    """Retorna avaliações de preço do estoque indexadas por str(inventory_id)."""
    rows = conn.execute("SELECT * FROM inventory_price_eval ORDER BY inventory_id ASC").fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        d = dict(r)
        try:
            d["comps"] = json.loads(d.get("comps_json") or "[]")
        except Exception:
            d["comps"] = []
        out[str(d["inventory_id"])] = d
    return out


def compute_inventory_summary(conn: sqlite3.Connection, fx_rates: dict[str, float] | None = None) -> dict:
    """Calcula KPIs financeiros do Meu Estoque e faixas calibradas por vendas reais."""
    rates = fx_rates or get_fx_rates(conn)
    usd_brl = float(rates.get("USD", USD_TO_BRL))
    items = list_inventory(conn, fx_rates=rates)
    ativos = [it for it in items if it.get("status") == "estoque"]
    vendidas = [it for it in items if it.get("status") == "vendida"]

    investido_estoque = round(sum(it["custo_total_brl"] for it in ativos), 2)
    investido_total = round(sum(it["custo_total_brl"] for it in items), 2)
    listado_pa_usd = round(sum(float(it.get("preco_pa_usd") or 0) for it in ativos), 2)
    listado_eld_usd = round(sum(float(it.get("preco_eldorado_usd") or 0) for it in ativos), 2)
    est_liq_pa = round(sum(float(it.get("est_pa_net_brl") or 0) for it in ativos), 2)
    est_liq_eld = round(sum(float(it.get("est_eld_net_brl") or 0) for it in ativos), 2)

    receita_liq = round(sum(float(it.get("liquido_brl") or 0) for it in vendidas), 2)
    custo_vendidas = round(sum(it["custo_total_brl"] for it in vendidas), 2)
    lucro_realizado = round(sum(float(it.get("lucro_real_brl") or 0) for it in vendidas if it.get("lucro_real_brl") is not None), 2)
    roi_real_medio = round((lucro_realizado / custo_vendidas) * 100, 1) if custo_vendidas > 0 and vendidas else None
    giros = [it["dias_giro"] for it in vendidas if it.get("dias_giro") is not None]
    giro_medio = round(sum(giros) / len(giros), 1) if giros else None

    overrides = get_effective_floor_overrides(conn)
    floor_sources = get_effective_floor_sources(conn)
    calibracao = [
        {"qtd_lds": q, "floor_usd": pair[0], "ceil_usd": pair[1], "fonte": floor_sources.get(q, "Tabela base")}
        for q, pair in sorted(overrides.items())
    ]

    sim_sell_all: dict[str, dict] = {}
    for plat_key, plat_label, field, fee_pct in (
        ("eldorado", "Eldorado", "preco_eldorado_usd", PLATFORM_FEES["Eldorado"]),
        ("g2g", "G2G", "preco_g2g_usd", PLATFORM_FEES["G2G"]),
        ("pa", "PlayerAuctions", "preco_pa_usd", PLATFORM_FEES["PlayerAuctions"]),
    ):
        gross_usd = 0.0
        net_brl = 0
        priced_count = 0
        fallback_count = 0
        for it in ativos:
            own_p = to_num(it.get(field))
            if own_p is not None and own_p > 0:
                p_use = float(own_p)
                priced_count += 1
            else:
                fb = to_num(it.get("preco_pa_usd")) or to_num(it.get("preco_eldorado_usd")) or to_num(it.get("preco_g2g_usd"))
                if fb is not None and fb > 0:
                    p_use = float(fb)
                    priced_count += 1
                    fallback_count += 1
                else:
                    p_use = 0.0
            gross_usd += p_use
            if p_use > 0:
                net_brl += calc_real_net_brl(p_use, usd_brl, fee_pct=fee_pct)
        net_usd = round(gross_usd * (1.0 - fee_pct / 100.0), 2)
        profit_brl = round(net_brl - investido_estoque)
        roi_pct = round((profit_brl / investido_estoque) * 100) if investido_estoque > 0 else None
        sim_sell_all[plat_key] = {
            "platform": plat_label,
            "fee_pct": fee_pct,
            "gross_usd": round(gross_usd, 2),
            "net_usd": net_usd,
            "net_brl": net_brl,
            "profit_brl": profit_brl,
            "roi_pct": roi_pct,
            "priced_count": priced_count,
            "fallback_count": fallback_count,
            "total_cycle_profit_brl": round(profit_brl + lucro_realizado),
        }

    now_d = datetime.now().date()
    deadline_d = datetime(2027, 12, 31).date()
    months_left = max(1.0, round((deadline_d - now_d).days / 30.4375, 1))
    stock_prof_eld = int((sim_sell_all.get("eldorado") or {}).get("profit_brl") or 0)
    remaining_brl = round(max(0.0, 100000.0 - lucro_realizado), 2)
    projected_brl = round(lucro_realizado + max(0, stock_prof_eld), 2)
    goal_2027 = {
        "target_brl": 100000,
        "deadline": "2027-12-31",
        "current_brl": round(lucro_realizado, 2),
        "pct": round(min(100.0, max(0.0, (lucro_realizado / 100000.0) * 100.0)), 2),
        "remaining_brl": remaining_brl,
        "months_left": months_left,
        "needed_per_month_brl": round(remaining_brl / months_left, 2),
        "stock_profit_est_brl": stock_prof_eld,
        "projected_brl": projected_brl,
        "projected_pct": round(min(100.0, max(0.0, (projected_brl / 100000.0) * 100.0)), 2),
    }

    return {
        "total_itens": len(items),
        "em_estoque": len(ativos),
        "vendidas": len(vendidas),
        "investido_estoque_brl": investido_estoque,
        "investido_total_brl": investido_total,
        "listado_pa_usd": listado_pa_usd,
        "listado_eld_usd": listado_eld_usd,
        "est_liquido_pa_brl": est_liq_pa,
        "est_liquido_eld_brl": est_liq_eld,
        "receita_liquida_brl": receita_liq,
        "lucro_realizado_brl": lucro_realizado,
        "roi_real_medio_pct": roi_real_medio,
        "giro_medio_dias": giro_medio,
        "fx_usd": round(usd_brl, 2),
        "sim_sell_all": sim_sell_all,
        "goal_2027": goal_2027,
        "calibracao_por_ld": calibracao,
    }


def compute_top_sellers(conn: sqlite3.Connection, eval_details: dict | None = None, limit: int = 30) -> list[dict]:
    """Agrega os melhores vendedores BR (desconto vs P50, Lúcifer e 5+ LDs) para CRM de originação direta."""
    if eval_details is None:
        eval_details = compute_market_detailed(conn)["eval_details"]
    rows = conn.execute(
        "SELECT * FROM anuncios WHERE status IN ('ativo', 'vendido', 'expirado') ORDER BY id DESC"
    ).fetchall()
    ignored_names = {"", "facebook", "whatsapp", "não informado", "nao informado", "desconhecido"}
    agg: dict[str, dict] = {}
    for r in rows:
        d = dict(r)
        if is_latam_or_foreign(d):
            continue
        raw_vp = str(d.get("vendedor_principal") or "").strip()
        if not raw_vp and d.get("vendedores"):
            raw_vp = str(d["vendedores"]).split(",")[0].strip()
        key = strip_accents(raw_vp).lower()
        if key in ignored_names or len(key) < 2:
            continue

        cur = agg.setdefault(key, {
            "vendedor": raw_vp,
            "total_contas": 0,
            "ativas": 0,
            "com_preco": 0,
            "qtd_lucifer": 0,
            "qtd_5plus": 0,
            "min_preco_brl": None,
            "_pcts": [],
            "abaixo_p50": 0,
            "origens": str(d.get("origens") or ""),
            "ultima_vez": str(d.get("ultima_vez_visto") or d.get("primeira_vez_visto") or ""),
            "tem_whatsapp": bool(re.search(r"(?:\+?55)?\s*\(?\d{2}\)?\s*9?\d{4}[-\s]?\d{4}", raw_vp)),
        })
        cur["total_contas"] += 1
        if (d.get("status") or "ativo") == "ativo":
            cur["ativas"] += 1
        if d.get("tem_lucifer"):
            cur["qtd_lucifer"] += 1
        if (to_int(d.get("qtd_lds")) or 0) >= 5:
            cur["qtd_5plus"] += 1
        p = to_num(d.get("preco_brl"))
        if p is not None and p > 0:
            cur["com_preco"] += 1
            if cur["min_preco_brl"] is None or p < cur["min_preco_brl"]:
                cur["min_preco_brl"] = round(p)
        ev = eval_details.get(int(d["id"]))
        if ev and ev.get("pct_vs_p50") is not None:
            pct = float(ev["pct_vs_p50"])
            cur["_pcts"].append(pct)
            if pct < 0:
                cur["abaixo_p50"] += 1

    out: list[dict] = []
    for item in agg.values():
        if not (item["total_contas"] >= 2 or item["qtd_lucifer"] >= 1 or item["abaixo_p50"] >= 1):
            continue
        pcts = item.pop("_pcts")
        item["avg_pct_vs_p50"] = round(sum(pcts) / len(pcts), 1) if pcts else None
        out.append(item)

    out.sort(key=lambda x: (
        -x["abaixo_p50"],
        x["avg_pct_vs_p50"] if x["avg_pct_vs_p50"] is not None else 9999.0,
        -(x["qtd_lucifer"] * 2 + x["qtd_5plus"]),
        -x["total_contas"],
        x["vendedor"].lower(),
    ))
    return out[:max(1, int(limit))]


def get_account_detail(conn: sqlite3.Connection, anuncio_id: int) -> dict | None:
    """Retorna dossiê completo de um anúncio para a Gaveta Lateral (histórico, vendedor e simulador)."""
    row = conn.execute("SELECT * FROM anuncios WHERE id = ?", (int(anuncio_id),)).fetchone()
    if not row:
        return None
    d = dict(row)
    aid = int(d["id"])
    fx_rates = get_fx_rates(conn)
    usd_brl = float(fx_rates.get("USD", USD_TO_BRL))
    market = compute_market_detailed(conn)
    ev_info = market["eval_details"].get(aid, {})
    floor_overrides = get_effective_floor_overrides(conn)
    intl_offers = list_intl_offers_history(conn)
    g2g = estimate_resale_margin(d, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_offers)
    alert = evaluate_alert(d, is_bargain=bool(ev_info.get("is_bargain")))

    hist_rows = conn.execute(
        "SELECT registrado_em, origem, vendedor, preco_brl, obs_preco, status "
        "FROM historico_precos WHERE anuncio_id = ? ORDER BY id DESC LIMIT 20",
        (aid,),
    ).fetchall()
    price_history = [dict(r) for r in hist_rows]

    vp = str(d.get("vendedor_principal") or "").strip()
    seller_accounts: list[dict] = []
    if vp and vp.lower() not in ("facebook", "whatsapp", "não informado"):
        s_rows = conn.execute(
            "SELECT id, status, servidor, qtd_lds, lds_texto, preco_brl, ultima_vez_visto, data_post "
            "FROM anuncios WHERE vendedor_principal = ? AND id != ? AND status IN ('ativo', 'vendido', 'expirado') "
            "ORDER BY id DESC LIMIT 10",
            (vp, aid),
        ).fetchall()
        seller_accounts = [dict(r) for r in s_rows]

    p_now = to_num(d.get("preco_brl"))
    mid_fee = estimate_mid_fee_brl(p_now, bool(d.get("mid_incluso"))) if (p_now and p_now > 0) else None
    cost_total = round(p_now + mid_fee) if (p_now and p_now > 0 and mid_fee is not None) else None

    resale_sim: list[dict] = []
    realistic_usd = g2g.get("realistic_usd") if g2g else None
    if realistic_usd and realistic_usd > 0:
        for plat in ("PlayerAuctions", "Eldorado", "G2G"):
            fee_pct = PLATFORM_FEES[plat]
            net_brl = calc_real_net_brl(float(realistic_usd), usd_brl, fee_pct=fee_pct)
            profit_brl = round(net_brl - cost_total) if cost_total is not None else None
            roi_pct = round((profit_brl / cost_total) * 100) if (profit_brl is not None and cost_total and cost_total > 0) else None
            resale_sim.append({
                "platform": plat,
                "fee_pct": fee_pct,
                "gross_usd": realistic_usd,
                "net_brl": net_brl,
                "profit_brl": profit_brl,
                "roi_pct": roi_pct,
            })

    return {
        "id": aid,
        "status": d.get("status") or "ativo",
        "vendido_motivo": d.get("vendido_motivo") or "",
        "servidor": d.get("servidor") or "Não informado",
        "qtd_lds": d.get("qtd_lds"),
        "tier_max": d.get("tier_max") or "",
        "lds_texto": d.get("lds_texto") or "",
        "lds_canon": _parse_canon_lds(d.get("lds_canonicos")),
        "tem_lucifer": bool(d.get("tem_lucifer")),
        "preco_brl": p_now,
        "preco_inicial_brl": to_num(d.get("preco_inicial_brl")),
        "mid_incluso": bool(d.get("mid_incluso")),
        "mid_fee_brl": mid_fee,
        "cost_total_brl": cost_total,
        "obs_preco": d.get("obs_preco") or "",
        "swift_max": d.get("swift_max"),
        "runas_speed": d.get("runas_speed") or "",
        "pvp_extras": d.get("pvp_extras") or "",
        "estagio": (g2g.get("estagio") if g2g else d.get("estagio")) or "Mid",
        "vendedores": d.get("vendedores") or vp,
        "vendedor_principal": vp,
        "origens": d.get("origens") or "",
        "data_post": d.get("data_post") or "",
        "primeira_vez_visto": d.get("primeira_vez_visto") or "",
        "ultima_vez_visto": d.get("ultima_vez_visto") or "",
        "vezes_visto": int(d.get("vezes_visto") or 1),
        "link": d.get("link_post") or d.get("album_url") or "",
        "album_url": d.get("album_url") or "",
        "vs_mercado": ev_info.get("vs_mercado") or "",
        "p50_ref": ev_info.get("p50_ref"),
        "pct_vs_p50": ev_info.get("pct_vs_p50"),
        "alert": alert,
        "g2g": g2g,
        "fx_usd": round(usd_brl, 2),
        "resale_sim": resale_sim,
        "price_history": price_history,
        "seller_accounts": seller_accounts,
    }


def get_ai_cache(conn: sqlite3.Connection, text_hash: str) -> list[dict] | None:
    """Retorna ofertas pré-validadas do cache da IA para evitar chamadas repetidas."""
    row = conn.execute(
        "SELECT result_json FROM ai_parse_cache WHERE text_hash = ? LIMIT 1",
        (str(text_hash or ""),),
    ).fetchone()
    if not row:
        return None
    try:
        data = json.loads(row["result_json"])
        return data if isinstance(data, list) else None
    except Exception:
        return None


def set_ai_cache(conn: sqlite3.Connection, text_hash: str, model: str, result_list: list[dict]) -> None:
    """Grava ofertas validadas no cache SQLite da IA."""
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT OR REPLACE INTO ai_parse_cache (text_hash, model, result_json, created_at) VALUES (?, ?, ?, ?)",
        (str(text_hash), str(model or ""), json.dumps(result_list, ensure_ascii=False), now_s),
    )
    conn.commit()


def repair_ld_counts_and_prices_v1(conn: sqlite3.Connection, force: bool = False) -> dict:
    """Migração one-shot: limpa lds_canonicos, corrige qtd_lds contaminada por nat5/LD4 e travas de queda falsa."""
    if not force and get_meta(conn, "repair_ld5_roi_v1") == "done":
        return {"skipped": True, "tiers_recomputed": 0, "qtd_fixed": 0, "archived": 0, "prices_restored": 0}

    tiers_json = Path(__file__).resolve().parent / "tiers_ld.json"
    if tiers_json.exists():
        sync_tiers_from_json(conn, tiers_json)
    tier_map, patterns = load_tier_dictionary(conn)

    rows = conn.execute("SELECT * FROM anuncios").fetchall()
    qtd_fixed = 0
    archived = 0
    prices_restored = 0
    explicit_count_re = re.compile(
        r"\b\d{1,2}\s*(?:naturais\s+l&?n?ds?|l&?n?d'?s?5?|lnds?|dls?)\b|\b(?:quad|quadra|triple|triplo|dual|double)\s+l&?n?d\b",
        re.I,
    )
    bad_nat_ld_re = re.compile(r"\bnat\s*[345]\s*\*?\s*l&?n?d'?s?\b|\b[345]\s*[*★☆]\s*l&?n?d", re.I)

    for r in rows:
        d = dict(r)
        aid = int(d["id"])
        lds_txt = str(d.get("lds_texto") or "")
        lds_low = strip_accents(lds_txt).lower()
        obs = str(d.get("obs_preco") or "")
        obs_low = strip_accents(obs).lower()

        canon_lds = extract_canonical_lds(lds_txt, patterns)
        tier_max, qtd_tier_s, has_luci = evaluate_lds_meta(canon_lds, lds_txt, to_int(d.get("qtd_lds")), tier_map)
        new_qtd = to_int(d.get("qtd_lds"))

        # Corrige contagem inflada por "NAT 4 LD'S" / "NAT 5 LD" ou por não-LD5 listados sem contagem explícita
        has_bad_nat_tag = bool(bad_nat_ld_re.search(lds_txt))
        clean_for_explicit = bad_nat_ld_re.sub(" ", lds_txt)
        has_explicit = bool(explicit_count_re.search(clean_for_explicit))
        has_non_ld5 = bool(NON_LD5_TOKEN_RE.search(lds_low))
        has_open_plus = bool(OPEN_PLUS_RE.search(lds_low))

        if not has_open_plus and ((has_bad_nat_tag and not has_explicit) or (not has_explicit and has_non_ld5)):
            if len(canon_lds) >= 1:
                if new_qtd != len(canon_lds):
                    new_qtd = len(canon_lds)
                    qtd_fixed += 1
            elif has_bad_nat_tag and new_qtd in (3, 4, 5):
                new_qtd = None
                qtd_fixed += 1

        # Reavalia tier_max com new_qtd
        tier_max, qtd_tier_s, has_luci = evaluate_lds_meta(canon_lds, lds_txt, new_qtd, tier_map)
        new_status = str(d.get("status") or "ativo")
        if new_status == "ativo" and not is_eligible_account(new_qtd, has_luci, canon_lds, lds_txt):
            new_status = "ignorado"
            archived += 1

        # Restaura quedas absurdas cruzadas (ex.: preco_inicial >= 1500 -> preco < 40% sem "desapego")
        new_preco = to_num(d.get("preco_brl"))
        p_ini = to_num(d.get("preco_inicial_brl"))
        new_obs = obs
        has_disc_cue = any(k in f"{obs_low} {lds_low}" for k in ("desapego", "promo", "urgente", "liquidacao", "queima"))
        if (
            new_status == "ativo"
            and p_ini is not None
            and p_ini >= 1500
            and new_preco is not None
            and new_preco < p_ini * 0.40
            and not has_disc_cue
        ):
            new_preco = p_ini
            new_obs = re.sub(r"📉 Baixou de [^|]+\|?\s*", "", new_obs).strip()
            prices_restored += 1

        conn.execute(
            "UPDATE anuncios SET qtd_lds=?, lds_canonicos=?, tier_max=?, qtd_tier_s=?, tem_lucifer=?, "
            "status=?, preco_brl=?, obs_preco=?, discord_notificado=CASE WHEN ?='ignorado' THEN 1 ELSE discord_notificado END "
            "WHERE id=?",
            (
                new_qtd,
                json.dumps(canon_lds, ensure_ascii=False),
                tier_max,
                qtd_tier_s,
                int(has_luci),
                new_status,
                new_preco,
                new_obs,
                new_status,
                aid,
            ),
        )
        conn.execute("DELETE FROM anuncio_lds WHERE anuncio_id=?", (aid,))
        for ld in canon_lds:
            conn.execute("INSERT OR IGNORE INTO anuncio_lds (anuncio_id, ld_canonico) VALUES (?, ?)", (aid, ld))

    set_meta(conn, "repair_ld5_roi_v1", "done")
    conn.commit()
    return {
        "skipped": False,
        "tiers_recomputed": len(rows),
        "qtd_fixed": qtd_fixed,
        "archived": archived,
        "prices_restored": prices_restored,
    }


def record_intl_offers_snapshot(
    conn: sqlite3.Connection,
    offers: list[dict],
    plataforma: str = "Eldorado",
    now_s: str | None = None,
) -> dict:
    """Registra foto das ofertas internacionais e rastreia giro real (sumiu_rapido <=7d / encalhada >=14d)."""
    ts = now_s or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    now_dt = _parse_dt(ts)
    if now_dt == datetime.min:
        now_dt = datetime.now()
    _, patterns = load_tier_dictionary(conn)

    seen_keys: set[str] = set()
    inserted = updated = 0
    for off in offers or []:
        title = " ".join(str(off.get("title") or "").split())
        p_usd = to_num(off.get("price_usd"))
        q = to_int(off.get("qtd_lds"))
        if not title or not p_usd or p_usd <= 0 or not q or q < 2:
            continue
        oid = str(off.get("offer_id") or "").strip()
        url = str(off.get("url") or "").strip()
        seller = str(off.get("seller") or "").strip()[:80]
        srv = str(off.get("servidor") or "Global").strip() or "Global"
        key_raw = oid or hashlib.md5((url or f"{srv}:{q}:{title[:80]}").encode("utf-8", errors="ignore")).hexdigest()[:16]
        offer_key = f"{plataforma}:{key_raw}"
        seen_keys.add(offer_key)

        canon_lds = extract_canonical_lds(title, patterns)
        t_low = strip_accents(title).lower()
        has_luci = 1 if (("Lucifer" in canon_lds) or re.search(r"\bluci(?:fer)?\b|light\s*demon", t_low)) else 0
        sw_raw = extract_swift_from_text(title)
        sw_b100 = normalize_swift_base100(sw_raw, title)
        has_collab = 1 if count_original_collabs(title) > 0 else 0
        ld_q = compute_ld_quality_score(canon_lds, q, title)

        ex = conn.execute(
            "SELECT first_seen, initial_price_usd, min_price_usd, seen_runs FROM intl_offers_history WHERE offer_key=?",
            (offer_key,),
        ).fetchone()
        if ex:
            first_dt = _parse_dt(ex["first_seen"] or ts)
            days_alive = round(max(0.0, (now_dt - first_dt).total_seconds() / 86400.0), 2) if first_dt != datetime.min else 0.0
            new_status = "encalhada" if days_alive >= 14.0 else "ativa"
            min_p = min(float(ex["min_price_usd"] or p_usd), float(p_usd))
            conn.execute(
                "UPDATE intl_offers_history SET servidor=?, qtd_lds=?, price_usd=?, min_price_usd=?, title=?, url=?, "
                "seller=?, lds_canonicos=?, tem_lucifer=?, swift_max=?, has_collab_orig=?, ld_quality_score=?, "
                "last_seen=?, missing_since='', days_alive=?, status=?, seen_runs=? WHERE offer_key=?",
                (
                    srv, q, float(p_usd), min_p, title[:200], url[:300], seller,
                    json.dumps(canon_lds, ensure_ascii=False), has_luci, sw_b100, has_collab, ld_q,
                    ts, days_alive, new_status, int(ex["seen_runs"] or 1) + 1, offer_key,
                ),
            )
            updated += 1
        else:
            conn.execute(
                "INSERT INTO intl_offers_history (offer_key, plataforma, offer_id, servidor, qtd_lds, price_usd, "
                "initial_price_usd, min_price_usd, title, url, seller, lds_canonicos, tem_lucifer, swift_max, "
                "has_collab_orig, ld_quality_score, first_seen, last_seen, missing_since, days_alive, status, seen_runs) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 0.0, 'ativa', 1)",
                (
                    offer_key, plataforma, oid, srv, q, float(p_usd), float(p_usd), float(p_usd),
                    title[:200], url[:300], seller, json.dumps(canon_lds, ensure_ascii=False),
                    has_luci, sw_b100, has_collab, ld_q, ts, ts,
                ),
            )
            inserted += 1

    # Deteccao de giro real (somente em varredura saudavel para nao marcar falso-vendido em falha)
    min_healthy = 25 if plataforma == "Eldorado" else 15
    marked_fast = marked_gone = 0
    if len(seen_keys) >= min_healthy:
        active_rows = conn.execute(
            "SELECT offer_key, first_seen FROM intl_offers_history WHERE plataforma=? AND status IN ('ativa', 'encalhada')",
            (plataforma,),
        ).fetchall()
        for r in active_rows:
            ok = r["offer_key"]
            if ok in seen_keys:
                continue
            first_dt = _parse_dt(r["first_seen"] or ts)
            days_alive = round(max(0.0, (now_dt - first_dt).total_seconds() / 86400.0), 2) if first_dt != datetime.min else 0.0
            new_st = "sumiu_rapido" if days_alive <= 7.0 else "sumiu"
            conn.execute(
                "UPDATE intl_offers_history SET status=?, missing_since=?, days_alive=? WHERE offer_key=?",
                (new_st, ts, days_alive, ok),
            )
            if new_st == "sumiu_rapido":
                marked_fast += 1
            else:
                marked_gone += 1

    conn.commit()
    return {
        "plataforma": plataforma,
        "seen": len(seen_keys),
        "inserted": inserted,
        "updated": updated,
        "marked_fast": marked_fast,
        "marked_gone": marked_gone,
    }


def list_intl_offers_history(conn: sqlite3.Connection, max_age_days: int = 45) -> list[dict]:
    """Retorna ofertas internacionais recentes (ativas, encalhadas e sumidas) com lds_canon parseado."""
    cutoff_s = (datetime.now() - timedelta(days=max(1, int(max_age_days)))).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute(
        "SELECT * FROM intl_offers_history WHERE last_seen >= ? ORDER BY last_seen DESC",
        (cutoff_s,),
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        d = dict(r)
        d["lds_canon"] = _parse_canon_lds(d.get("lds_canonicos"))
        out.append(d)
    return out


def compute_v3_intelligence_stats(conn: sqlite3.Connection) -> dict:
    """Estatisticas do motor Intelligence v3: cobertura Eldorado/PA, giro real, spread PA e backtest."""
    rows = conn.execute("SELECT plataforma, servidor, qtd_lds, price_usd, status FROM intl_offers_history").fetchall()
    eld_cnt = pa_cnt = fast_cnt = stale_cnt = 0
    med_by: dict[tuple[str, str, int], list[float]] = {}
    for r in rows:
        plat = str(r["plataforma"] or "")
        st = str(r["status"] or "")
        if plat == "Eldorado":
            eld_cnt += 1
        elif plat == "PlayerAuctions":
            pa_cnt += 1
        if st == "sumiu_rapido":
            fast_cnt += 1
        elif st == "encalhada":
            stale_cnt += 1
        if st in ("ativa", "sumiu_rapido", "sumiu") and r["qtd_lds"] and r["price_usd"]:
            med_by.setdefault((plat, str(r["servidor"] or "Global"), int(r["qtd_lds"])), []).append(float(r["price_usd"]))

    spreads: list[float] = []
    for (plat, srv, q), vals in med_by.items():
        if plat != "PlayerAuctions" or len(vals) < 2:
            continue
        eld_vals = med_by.get(("Eldorado", srv, q)) or []
        if len(eld_vals) < 2:
            continue
        m_pa = statistics.median(vals)
        m_eld = statistics.median(eld_vals)
        if m_eld > 0:
            spreads.append(((m_pa - m_eld) / m_eld) * 100.0)
    pa_spread_pct = round(statistics.median(spreads), 1) if spreads else None

    # Backtest ao vivo nas vendas reais do Meu Estoque usando o motor v4 atual
    sold_rows = conn.execute(
        "SELECT id, servidor, qtd_lds, tem_lucifer, lds_texto, notas, preco_venda_usd "
        "FROM meu_estoque "
        "WHERE status='vendida' AND preco_venda_usd IS NOT NULL AND preco_venda_usd > 0"
    ).fetchall()
    errs = []
    if sold_rows:
        _, patterns = load_tier_dictionary(conn)
        fx_rates = get_fx_rates(conn)
        floor_overrides = get_effective_floor_overrides(conn)
        intl_offers = list_intl_offers_history(conn)
        for sr in sold_rows:
            s_lds = str(sr["lds_texto"] or "")
            s_notas = str(sr["notas"] or "")
            s_canon = extract_canonical_lds(s_lds, patterns)
            s_sw = extract_swift_from_text(f"{s_lds} {s_notas}")
            s_est = "Endgame" if ("late" in s_notas.lower() or "end" in s_notas.lower() or (s_sw is not None and s_sw >= 220)) else ("Starter" if "starter" in s_notas.lower() else "Mid")
            s_row = {
                "servidor": sr["servidor"] or "Global",
                "qtd_lds": sr["qtd_lds"],
                "tem_lucifer": sr["tem_lucifer"],
                "lds_texto": s_lds,
                "lds_canonicos": json.dumps(s_canon, ensure_ascii=False),
                "estagio": s_est,
                "swift_max": s_sw,
                "pvp_extras": s_notas,
            }
            est = estimate_resale_margin(s_row, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_offers)
            if est and est.get("realistic_usd") and float(est["realistic_usd"]) > 0:
                errs.append(abs(float(est["realistic_usd"]) - float(sr["preco_venda_usd"])) / float(sr["preco_venda_usd"]) * 100.0)
    avg_err_pct = round(sum(errs) / len(errs), 1) if errs else None

    return {
        "total_tracked": len(rows),
        "eldorado_count": eld_cnt,
        "pa_count": pa_cnt,
        "fast_sold_count": fast_cnt,
        "stale_count": stale_cnt,
        "pa_spread_pct": pa_spread_pct,
        "sold_backtest_n": len(errs),
        "avg_error_pct": avg_err_pct,
    }
