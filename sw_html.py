"""Gerador de painel HTML minimalista offline (radar_sw.html) a partir do banco SQLite."""

import argparse
import json
from datetime import datetime
from pathlib import Path

import sw_db

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB = BASE_DIR / "dados" / "sw_mercado.db"
DEFAULT_HTML = BASE_DIR / "radar_sw.html"

TIER_BADGE = {
    "jackpot": "Jackpot",
    "duo_premium": "Duo S+",
    "target": "No Range",
    "bargain": "Pechincha",
    "drop": "Queda",
    "drop_silent": "Queda",
    "swift": "Swift 225+",
    "normal": "Normal",
    "lucifer_usd": "Lúcifer USD",
    "foreign": "Gringa USD",
}

HTML_TEMPLATE = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Radar de Contas SW</title>
<style>
  :root {
    --mb-0: #0A0A1F;
    --mb-25: #2A1A50;
    --mb-50: #7B2CBF;
    --mb-75: #E05297;
    --mb-100: #FFC2E0;
    --surface: rgba(13, 11, 32, 0.90);
    --surface-2: rgba(27, 19, 58, 0.92);
    --surface-head: #151030;
    --border: rgba(199, 146, 234, 0.22);
    --border-strong: rgba(224, 82, 151, 0.48);
    --text: #F5F1FF;
    --muted: #BFB2E0;
    --green: #34D399;
    --green-soft: #6EE7B7;
    --gold: #FCD34D;
    --rose: #FB7185;
    --blue: #7DD3FC;
  }
  * { box-sizing: border-box; }
  html { color-scheme: dark; }
  body {
    margin: 0;
    font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
    background: linear-gradient(180deg, var(--mb-0) 0%, #171033 38%, var(--mb-25) 76%, #451B6B 100%) fixed;
    color: var(--text);
    font-size: 13px;
    line-height: 1.35;
  }
  ::selection { background: var(--mb-75); color: #fff; }
  ::-webkit-scrollbar { width: 9px; height: 9px; }
  ::-webkit-scrollbar-track { background: var(--mb-0); }
  ::-webkit-scrollbar-thumb { background: var(--mb-25); border-radius: 999px; border: 2px solid var(--mb-0); }
  ::-webkit-scrollbar-thumb:hover { background: var(--mb-50); }
  :focus-visible { outline: 2px solid var(--mb-100); outline-offset: 2px; }

  .accent-bar { height: 3px; background: linear-gradient(90deg, var(--mb-25), var(--mb-50), var(--mb-75), var(--mb-100)); }
  .wrap { max-width: 1500px; margin: 0 auto; padding: 12px 16px 28px; }

  header {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 10px; margin-bottom: 10px; padding: 10px 14px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  }
  h1 { margin: 0; font-size: 17px; font-weight: 700; letter-spacing: -0.02em; }
  .sub { color: var(--muted); font-size: 11.5px; margin-top: 2px; }
  .kpis { display: flex; flex-wrap: wrap; gap: 6px; }
  .kpi {
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px;
    padding: 4px 10px; font-size: 11.5px; color: var(--muted); white-space: nowrap;
  }
  .kpi strong { color: var(--text); font-size: 13px; margin-right: 3px; font-variant-numeric: tabular-nums; }

  section {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 10px 12px; margin-bottom: 10px;
  }
  .sec-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
  .sec-title { font-size: 14px; font-weight: 600; margin: 0; letter-spacing: -0.01em; }
  .sec-actions { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .hidden { display: none !important; }

  .pill {
    background: var(--surface-2); border: 1px solid var(--border); color: var(--muted);
    padding: 4px 10px; border-radius: 999px; cursor: pointer; font-size: 11.5px;
    font-weight: 500; transition: border-color .12s, color .12s, background .12s; white-space: nowrap;
  }
  .pill:hover { border-color: var(--mb-75); color: var(--text); }
  .pill.active {
    background: linear-gradient(135deg, var(--mb-50) 0%, var(--mb-75) 100%);
    border-color: transparent; color: #fff; font-weight: 600;
  }

  .controls { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 7px; align-items: center; }
  input[type=search], select {
    background: var(--surface-2); border: 1px solid var(--border); color: var(--text);
    border-radius: 7px; padding: 5px 9px; font-size: 12px; height: 30px; outline: none;
  }
  input[type=search] { min-width: 220px; flex: 1; }
  input[type=search]::placeholder { color: var(--muted); opacity: 0.78; }
  input[type=search]:focus, select:focus { border-color: var(--mb-75); }
  .toggles { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 8px; }

  table { width: 100%; border-collapse: collapse; }
  .ld-table { font-size: 12px; }
  .ld-table th, .ld-table td { padding: 4px 8px; border-bottom: 1px solid var(--border); }
  .ld-table th { color: var(--muted); font-size: 10.5px; text-transform: uppercase; letter-spacing: .4px; text-align: left; }
  .ld-table tbody tr { cursor: pointer; transition: background .1s; }
  .ld-table tbody tr:hover { background: rgba(123, 44, 191, 0.18); }

  .acc-table { table-layout: fixed; font-size: 12.5px; }
  .acc-table th, .acc-table td {
    padding: 5px 7px; border-bottom: 1px solid rgba(199, 146, 234, 0.14);
    vertical-align: middle; text-align: left; word-break: normal; overflow-wrap: break-word;
  }
  .acc-table th {
    position: sticky; top: 0; z-index: 2; background: var(--surface-head);
    color: var(--muted); font-size: 10.5px; font-weight: 600; text-transform: uppercase;
    letter-spacing: .4px; border-bottom: 1px solid var(--border-strong); white-space: nowrap;
  }
  .acc-table tbody tr { cursor: pointer; transition: background .1s; }
  .acc-table tbody tr:hover { background: rgba(123, 44, 191, 0.16); }

  .num { text-align: right !important; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .muted { color: var(--muted); font-size: 11px; }

  .clamp {
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
    overflow: hidden; line-height: 1.28;
  }
  tr.expanded .clamp { display: block; -webkit-line-clamp: unset; overflow: visible; }

  .badge {
    display: inline-block; padding: 2px 7px; border-radius: 6px; font-size: 11px;
    font-weight: 600; white-space: nowrap; background: var(--surface-2); border: 1px solid var(--border);
  }
  .b-jackpot { background: rgba(252, 211, 77, 0.14); border-color: rgba(252, 211, 77, 0.55); color: var(--gold); }
  .b-duo { background: rgba(224, 82, 151, 0.18); border-color: rgba(224, 82, 151, 0.55); color: var(--mb-100); }
  .b-target, .b-bargain, .b-drop { background: rgba(52, 211, 153, 0.14); border-color: rgba(52, 211, 153, 0.48); color: var(--green); }
  .b-swift { background: rgba(125, 211, 252, 0.14); border-color: rgba(125, 211, 252, 0.45); color: var(--blue); }
  .b-foreign { color: var(--muted); }

  .ld-pill {
    display: inline-block; background: rgba(123, 44, 191, 0.28); border: 1px solid rgba(199, 146, 234, 0.35);
    color: var(--mb-100); border-radius: 5px; padding: 1px 5px; font-size: 10.5px; font-weight: 600; margin-right: 4px;
  }
  .vs-hot { color: var(--green); font-weight: 700; white-space: nowrap; }
  .vs-good { color: var(--green-soft); font-weight: 600; white-space: nowrap; }
  .vs-bad { color: var(--rose); white-space: nowrap; }

  .open-link {
    display: inline-block; margin-top: 2px; padding: 2px 7px; border-radius: 5px;
    background: rgba(224, 82, 151, 0.16); border: 1px solid rgba(224, 82, 151, 0.45);
    color: var(--mb-100); font-size: 11px; font-weight: 600; text-decoration: none; white-space: nowrap;
  }
  .open-link:hover { background: var(--mb-75); color: #fff; text-decoration: none; }
  .empty { text-align: center; color: var(--muted); padding: 24px; }

  @media (max-width: 980px) {
    .acc-wrap { overflow-x: auto; }
    .acc-table { min-width: 980px; }
  }
</style>
</head>
<body>
<div class="accent-bar"></div>
<div class="wrap">
  <header>
    <div>
      <h1>Radar de Contas SW</h1>
      <div class="sub">Atualizado automaticamente em <span id="gen-at"></span> • Clique em qualquer linha para expandir texto completo</div>
    </div>
    <div class="kpis" id="kpis"></div>
  </header>

  <section>
    <div class="sec-head">
      <h2 class="sec-title">Base de Preços por Qtd de LDs (Referência para Busca Manual)</h2>
      <div class="sec-actions">
        <div class="sec-actions" id="srv-tabs"></div>
        <button class="pill" id="btn-toggle-ld" type="button">Recolher</button>
      </div>
    </div>
    <div id="ld-panel">
      <table class="ld-table">
        <thead>
          <tr>
            <th>Qtd LDs</th><th class="num">Amostras</th><th class="num">Mínimo</th>
            <th class="num">P25 (Barato)</th><th class="num">Mediana (P50)</th><th class="num" title="Média sem valores extremos (filtro IQR)">Média Limpa</th>
            <th class="num">R$/LD (P50)</th><th class="num">Máximo</th>
          </tr>
        </thead>
        <tbody id="ld-body"></tbody>
      </table>
    </div>
  </section>

  <section>
    <div class="sec-head">
      <h2 class="sec-title">Contas (<span id="shown-count">0</span>)</h2>
      <button class="pill" id="btn-reset" type="button">Limpar filtros</button>
    </div>
    <div class="controls">
      <input id="q" type="search" placeholder="Buscar LD (Lucifer, Nephthys...), vendedor, grupo ou PvP...">
      <select id="sort">
        <option value="pct">Ordenar: Melhor % vs. Mediana</option>
        <option value="prio">Ordenar: Prioridade (Jackpot / Alvos)</option>
        <option value="price_asc">Ordenar: Menor Preço (R$)</option>
        <option value="rld_asc">Ordenar: Menor R$/LD</option>
        <option value="recent">Ordenar: Mais Recentes</option>
        <option value="lds_desc">Ordenar: Maior Qtd LDs</option>
      </select>
      <select id="f-srv">
        <option value="">Servidor: Todos</option>
        <option value="Global">Global</option>
        <option value="Europa">Europa</option>
        <option value="Ásia">Ásia</option>
        <option value="Não informado">Não informado</option>
      </select>
      <select id="f-lds">
        <option value="">Qtd LDs: Todas</option>
        <option value="1">1 LD</option><option value="2">2 LDs</option><option value="3">3 LDs</option>
        <option value="4">4 LDs</option><option value="5">5 LDs</option><option value="6">6 LDs</option>
        <option value="7+">7+ LDs</option>
      </select>
      <select id="f-orig">
        <option value="">Origem: Todas</option>
        <option value="Facebook">Facebook</option>
        <option value="WhatsApp">WhatsApp</option>
      </select>
    </div>
    <div class="toggles" id="toggles">
      <button class="pill" data-k="urgent" type="button">Só Alvos / Jackpot</button>
      <button class="pill" data-k="lucifer" type="button">Com Lúcifer</button>
      <button class="pill" data-k="below" type="button">Abaixo da Mediana</button>
      <button class="pill" data-k="p500" type="button">Até R$ 500</button>
      <button class="pill" data-k="p1000" type="button">Até R$ 1.000</button>
      <button class="pill" data-k="no_foreign" type="button">Ocultar Gringas (USD)</button>
    </div>
    <div class="acc-wrap">
      <table class="acc-table">
        <colgroup>
          <col style="width:94px">
          <col style="width:60px">
          <col style="width:28%">
          <col style="width:104px">
          <col style="width:124px">
          <col style="width:17%">
          <col style="width:14%">
          <col style="width:76px">
        </colgroup>
        <thead>
          <tr>
            <th>Status</th><th>Srv</th><th>LDs</th><th class="num">Preço</th>
            <th>vs. Mercado</th><th>Swift / Runas</th><th>Vendedor / Origem</th><th>Post</th>
          </tr>
        </thead>
        <tbody id="acc-body"></tbody>
      </table>
    </div>
  </section>

  <section id="quarantine-sec" class="hidden">
    <div class="sec-head">
      <h2 class="sec-title">Quarentena — Posts Não Estruturados (<span id="q-count">0</span>)</h2>
      <button class="pill" id="btn-toggle-q" type="button">Expandir</button>
    </div>
    <div id="q-panel" class="hidden">
      <table class="acc-table" style="table-layout:fixed">
        <colgroup>
          <col style="width:160px">
          <col style="width:150px">
          <col style="width:140px">
          <col>
        </colgroup>
        <thead>
          <tr><th>Origem / Data</th><th>Vendedor</th><th>Motivo</th><th>Texto Bruto</th></tr>
        </thead>
        <tbody id="q-body"></tbody>
      </table>
    </div>
  </section>
</div>

<script>
const DATA = __RADAR_JSON__;
const fmtBRL = v => v == null ? "A combinar" : "R$ " + Math.round(v).toLocaleString("pt-BR");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safeUrl = u => {
  const s = String(u || "").trim();
  return (s.toLowerCase().startsWith("https://") || s.toLowerCase().startsWith("http://")) ? s : "";
};
const stripUrls = s => String(s || "").replace(/https?:\\/\\/\\S+/gi, "").replace(/[|\\s]+$/g, "").replace(/^\\s*[|\\s]+/g, "").replace(/\\|\\s*\\|/g, "|").trim();
const shortOrigin = o => String(o || "")
  .replace(/WhatsApp \\(SÓ VENDAS 1! MERCADO SWBR\\)/g, "WPP Só Vendas")
  .replace(/WhatsApp \\(SW - \\(Trocas e Vendas\\) 1\\)/g, "WPP SW Trocas")
  .replace(/WhatsApp \\(Trocas\\/Vendas SW SHOP - 2\\)/g, "WPP SW Shop")
  .replace(/WhatsApp \\(MERCADO SWBR\\)/g, "WPP Mercado");

const state = { srvTab: "Global", ldCollapsed: false, qCollapsed: true, q: "", sort: "pct", srv: "", lds: "", orig: "", urgent: false, lucifer: false, below: false, p500: false, p1000: false, no_foreign: false };

function renderHeader() {
  document.getElementById("gen-at").textContent = DATA.generated_at;
  const k = DATA.kpis;
  document.getElementById("kpis").innerHTML = [
    `<div class="kpi"><strong>${k.total}</strong> contas</div>`,
    `<div class="kpi"><strong>${k.brl_priced}</strong> em R$</div>`,
    `<div class="kpi"><strong style="color:var(--gold)">${k.urgent}</strong> alvos / jackpots</div>`,
    `<div class="kpi"><strong style="color:var(--green)">${k.bargains}</strong> pechinchas &le; -30%</div>`
  ].join("");
}

function renderLdTable() {
  const srvs = ["Global", "Todos", "Europa", "Ásia"].filter(s => DATA.ld_table.some(r => r.servidor === s));
  if (!srvs.includes(state.srvTab) && srvs.length) state.srvTab = srvs[0];
  document.getElementById("srv-tabs").innerHTML = srvs.map(s =>
    `<button class="pill ${state.srvTab === s ? "active" : ""}" data-srv="${esc(s)}" type="button">${esc(s)}</button>`
  ).join("");
  document.querySelectorAll("#srv-tabs .pill").forEach(b => b.onclick = () => { state.srvTab = b.dataset.srv; renderLdTable(); });

  const rows = DATA.ld_table.filter(r => r.servidor === state.srvTab);
  document.getElementById("ld-body").innerHTML = rows.length ? rows.map(r => `
    <tr data-ld="${esc(r.ld_label)}" title="Clique para filtrar contas com ${esc(r.ld_label)} LDs">
      <td><strong>${esc(r.ld_label)} ${r.ld_label === "1" ? "LD" : "LDs"}</strong></td>
      <td class="num">${r.amostras}</td>
      <td class="num">${fmtBRL(r.min)}</td>
      <td class="num" style="color:var(--green)">${fmtBRL(r.p25)}</td>
      <td class="num"><strong>${fmtBRL(r.p50)}</strong></td>
      <td class="num"${r.outliers_removidos ? ` title="${r.outliers_removidos} extremo(s) filtrado(s)"` : ""}>${fmtBRL(r.media)}</td>
      <td class="num muted">${r.r_por_ld_p50 != null ? fmtBRL(r.r_por_ld_p50) + "/LD" : "—"}</td>
      <td class="num muted">${fmtBRL(r.max)}</td>
    </tr>
  `).join("") : '<tr><td colspan="8" class="empty">Sem dados para este servidor.</td></tr>';

  document.querySelectorAll("#ld-body tr[data-ld]").forEach(tr => tr.onclick = () => {
    const val = parseInt(tr.dataset.ld, 10) >= 7 || tr.dataset.ld === "10+" ? "7+" : tr.dataset.ld;
    document.getElementById("f-lds").value = val;
    state.lds = val;
    if (state.srvTab !== "Todos") {
      document.getElementById("f-srv").value = state.srvTab;
      state.srv = state.srvTab;
    }
    renderAccounts();
    document.getElementById("acc-body").scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function tierBadgeClass(t) {
  if (t === "jackpot") return "b-jackpot";
  if (t === "duo_premium" || t === "lucifer_usd") return "b-duo";
  if (t === "target" || t === "bargain" || t === "drop") return "b-target";
  if (t === "swift") return "b-swift";
  if (t === "foreign") return "b-foreign";
  return "";
}

function renderVsCell(a) {
  if (a.pct_vs_p50 != null && a.p50_ref != null) {
    const p = Math.round(a.pct_vs_p50);
    const cls = p <= -30 ? "vs-hot" : p <= -15 ? "vs-good" : p > 15 ? "vs-bad" : "";
    const prefix = p <= -30 ? "🔥 " : p <= -15 ? "💎 " : p <= 15 ? "✅ " : "🔺 ";
    const pStr = p > 0 ? `+${p}%` : `${p}%`;
    return `<div class="${cls}">${prefix}${pStr}</div><div class="muted">P50 ${fmtBRL(a.p50_ref)}</div>`;
  }
  return `<div class="muted">${esc(a.vs_mercado || "—")}</div>`;
}

function renderAccounts() {
  const q = state.q.trim().toLowerCase();
  let list = DATA.accounts.filter(a => {
    if (state.srv && a.srv_norm !== state.srv) return false;
    if (state.orig && !a.origens.toLowerCase().includes(state.orig.toLowerCase())) return false;
    if (state.lds) {
      if (state.lds === "7+") { if ((a.qtd_lds ?? -1) < 7) return false; }
      else if (a.qtd_lds !== Number(state.lds)) return false;
    }
    if (state.urgent && !a.urgent) return false;
    if (state.lucifer && !a.tem_lucifer) return false;
    if (state.below && (a.pct_vs_p50 == null || a.pct_vs_p50 >= 0)) return false;
    if (state.p500 && (a.preco_brl == null || a.preco_brl > 500 || a.foreign)) return false;
    if (state.p1000 && (a.preco_brl == null || a.preco_brl > 1000 || a.foreign)) return false;
    if (state.no_foreign && a.foreign) return false;
    if (q) {
      const hay = `${a.lds_texto} ${a.lds_canon} ${a.vendedores} ${a.origens} ${a.pvp_extras} ${a.runas_speed} ${a.servidor}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const numOrInf = (v, desc = false) => v == null ? (desc ? -1e12 : 1e12) : v;
  list.sort((a, b) => {
    if (state.sort === "pct") return numOrInf(a.pct_vs_p50) - numOrInf(b.pct_vs_p50) || a.rank - b.rank || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    if (state.sort === "prio") return a.rank - b.rank || numOrInf(a.pct_vs_p50) - numOrInf(b.pct_vs_p50) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    if (state.sort === "price_asc") return (a.foreign - b.foreign) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    if (state.sort === "rld_asc") return (a.foreign - b.foreign) || numOrInf(a.r_por_ld) - numOrInf(b.r_por_ld);
    if (state.sort === "lds_desc") return numOrInf(b.qtd_lds, true) - numOrInf(a.qtd_lds, true) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    return b.id - a.id;
  });

  document.getElementById("shown-count").textContent = `${list.length} de ${DATA.accounts.length}`;
  document.getElementById("acc-body").innerHTML = list.length ? list.map(a => {
    const link = safeUrl(a.link);
    const priceStr = a.foreign ? esc(a.obs_preco || "USD/Gringo") : `<strong>${fmtBRL(a.preco_brl)}</strong>`;
    const rldStr = (!a.foreign && a.r_por_ld != null) ? `<div class="muted">${fmtBRL(a.r_por_ld)}/LD</div>` : "";
    const ldPill = `${a.qtd_lds != null ? a.qtd_lds + " LD" + (a.qtd_lds === 1 ? "" : "s") : "LDs"}${a.tier_max ? " • " + esc(a.tier_max) : ""}`;
    const infoParts = [a.swift_max ? `Swift ${a.swift_max}` : "", stripUrls(a.runas_speed), stripUrls(a.pvp_extras)].filter(Boolean);
    const infoText = infoParts.join(" • ") || "—";
    const origShort = shortOrigin(a.origens || "—");
    return `<tr>
      <td><span class="badge ${tierBadgeClass(a.alert_tier)}">${esc(a.badge)}</span></td>
      <td>${esc(a.srv_norm)}</td>
      <td title="${esc(a.lds_texto)}"><div class="clamp"><span class="ld-pill">${ldPill}</span>${esc(a.lds_texto)}</div></td>
      <td class="num">${priceStr}${rldStr}</td>
      <td>${renderVsCell(a)}</td>
      <td title="${esc(infoText)}"><div class="clamp muted" style="color:var(--text)">${esc(infoText)}</div></td>
      <td title="${esc(a.vendedores + ' | ' + a.origens)}"><div class="clamp"><strong>${esc(a.vendedores || "—")}</strong> <span class="muted">• ${esc(origShort)}</span></div></td>
      <td><div class="muted">${esc(a.data_post || "—")}</div>${link ? `<a class="open-link" href="${esc(link)}" target="_blank" rel="noopener">Abrir</a>` : ""}</td>
    </tr>`;
  }).join("") : '<tr><td colspan="8" class="empty">Nenhuma conta encontrada com os filtros atuais.</td></tr>';

  document.querySelectorAll("#acc-body tr").forEach(tr => tr.onclick = e => {
    if (e.target.closest("a")) return;
    tr.classList.toggle("expanded");
  });
}

document.getElementById("btn-toggle-ld").onclick = e => {
  state.ldCollapsed = !state.ldCollapsed;
  document.getElementById("ld-panel").classList.toggle("hidden", state.ldCollapsed);
  e.target.textContent = state.ldCollapsed ? "Expandir" : "Recolher";
};
document.getElementById("q").oninput = e => { state.q = e.target.value; renderAccounts(); };
document.getElementById("sort").onchange = e => { state.sort = e.target.value; renderAccounts(); };
document.getElementById("f-srv").onchange = e => { state.srv = e.target.value; renderAccounts(); };
document.getElementById("f-lds").onchange = e => { state.lds = e.target.value; renderAccounts(); };
document.getElementById("f-orig").onchange = e => { state.orig = e.target.value; renderAccounts(); };
document.querySelectorAll("#toggles .pill").forEach(b => b.onclick = () => {
  const k = b.dataset.k;
  state[k] = !state[k];
  b.classList.toggle("active", state[k]);
  renderAccounts();
});
document.getElementById("btn-reset").onclick = () => {
  Object.assign(state, { q: "", sort: "pct", srv: "", lds: "", orig: "", urgent: false, lucifer: false, below: false, p500: false, p1000: false, no_foreign: false });
  document.getElementById("q").value = "";
  document.getElementById("sort").value = "pct";
  document.getElementById("f-srv").value = "";
  document.getElementById("f-lds").value = "";
  document.getElementById("f-orig").value = "";
  document.querySelectorAll("#toggles .pill").forEach(b => b.classList.remove("active"));
  renderAccounts();
};

function renderQuarantine() {
  const items = DATA.quarantine || [];
  const sec = document.getElementById("quarantine-sec");
  document.getElementById("q-count").textContent = String(items.length);
  if (!items.length) { sec.classList.add("hidden"); return; }
  sec.classList.remove("hidden");
  document.getElementById("q-body").innerHTML = items.map(it => {
    const link = safeUrl(it.link_post);
    const orig = shortOrigin(it.origem || "—");
    return `<tr>
      <td><div>${esc(orig)}</div><div class="muted">${esc(it.data_post || it.coletado_em || "—")}</div></td>
      <td title="${esc(it.vendedor)}"><div class="clamp">${esc(it.vendedor || "—")}</div></td>
      <td class="muted">${esc(it.motivo || "—")}${link ? `<div><a class="open-link" href="${esc(link)}" target="_blank" rel="noopener">Abrir</a></div>` : ""}</td>
      <td title="${esc(it.texto_bruto)}"><div class="clamp">${esc(it.texto_bruto)}</div></td>
    </tr>`;
  }).join("");
  document.querySelectorAll("#q-body tr").forEach(tr => tr.onclick = e => {
    if (e.target.closest("a")) return;
    tr.classList.toggle("expanded");
  });
}

document.getElementById("btn-toggle-q").onclick = e => {
  state.qCollapsed = !state.qCollapsed;
  document.getElementById("q-panel").classList.toggle("hidden", state.qCollapsed);
  e.target.textContent = state.qCollapsed ? "Expandir" : "Recolher";
};

renderHeader();
renderLdTable();
renderAccounts();
renderQuarantine();
</script>
</body>
</html>
"""


def _norm_srv_label(srv: str) -> str:
    ns = sw_db.norm_server(srv)
    return "Global" if ns == "global" else "Europa" if ns == "europa" else "Ásia" if ns == "asia" else "Não informado"


def build_dashboard_payload(conn) -> dict:
    """Monta os dados estruturados do painel a partir do banco SQLite."""
    market = sw_db.compute_market_detailed(conn)
    eval_details = market["eval_details"]
    rows = conn.execute("SELECT * FROM anuncios WHERE status='ativo' ORDER BY id DESC").fetchall()

    accounts = []
    urgent_cnt = bargain_cnt = brl_cnt = 0
    for row in rows:
        d = dict(row)
        aid = d["id"]
        ev_info = eval_details.get(aid, {})
        is_bargain = bool(ev_info.get("is_bargain"))
        alert = sw_db.evaluate_alert(d, is_bargain=is_bargain)
        foreign = sw_db.row_is_foreign(d)
        p_now = sw_db.to_num(d.get("preco_brl"))
        qtd = d.get("qtd_lds")
        r_por_ld = round(p_now / qtd) if (not foreign and p_now and p_now > 0 and qtd and qtd >= 1) else None
        if alert["urgent"]:
            urgent_cnt += 1
        if is_bargain:
            bargain_cnt += 1
        if not foreign and p_now and p_now > 0:
            brl_cnt += 1

        accounts.append({
            "id": aid,
            "srv_norm": _norm_srv_label(d.get("servidor") or ""),
            "servidor": d.get("servidor") or "Não informado",
            "qtd_lds": qtd,
            "tier_max": d.get("tier_max") or "",
            "lds_texto": d.get("lds_texto") or "",
            "lds_canon": ", ".join(sw_db._parse_canon_lds(d.get("lds_canonicos"))),
            "tem_lucifer": bool(d.get("tem_lucifer")),
            "preco_brl": p_now,
            "r_por_ld": r_por_ld,
            "obs_preco": d.get("obs_preco") or "",
            "foreign": foreign,
            "vs_mercado": ev_info.get("vs_mercado") or "",
            "pct_vs_p50": ev_info.get("pct_vs_p50"),
            "p50_ref": ev_info.get("p50_ref"),
            "is_bargain": is_bargain,
            "alert_tier": alert["tier"],
            "badge": TIER_BADGE.get(alert["tier"], "Normal"),
            "urgent": alert["urgent"],
            "rank": alert["rank"],
            "swift_max": d.get("swift_max"),
            "runas_speed": d.get("runas_speed") or "",
            "pvp_extras": d.get("pvp_extras") or "",
            "vendedores": d.get("vendedor_principal") or d.get("vendedores") or "",
            "origens": d.get("origens") or "",
            "data_post": d.get("data_post") or "",
            "link": d.get("link_post") or d.get("album_url") or "",
        })

    return {
        "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "kpis": {"total": len(accounts), "brl_priced": brl_cnt, "urgent": urgent_cnt, "bargains": bargain_cnt},
        "ld_table": market["ld_table"],
        "accounts": accounts,
        "quarantine": sw_db.list_quarentena(conn, limit=30),
    }


def export_html(conn, output_path: Path) -> None:
    """Exporta o painel HTML autocontido com os dados atuais do SQLite."""
    payload = build_dashboard_payload(conn)
    safe_json = (
        json.dumps(payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    html = HTML_TEMPLATE.replace("__RADAR_JSON__", safe_json)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera radar_sw.html a partir do banco SQLite.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Caminho do banco SQLite.")
    parser.add_argument("--output", default=str(DEFAULT_HTML), help="Caminho do arquivo HTML de saída.")
    args = parser.parse_args()

    conn = sw_db.get_connection(Path(args.db))
    try:
        export_html(conn, Path(args.output))
    finally:
        conn.close()
    print(f"HTML_EXPORT_OK arquivo={args.output}")


if __name__ == "__main__":
    main()
