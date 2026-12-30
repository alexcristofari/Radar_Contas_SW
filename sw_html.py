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
    "jackpot": "👑 Jackpot",
    "focus_5_8": "🎯 Foco 5–8+",
    "duo_premium": "🔥 Duo Lúcifer",
    "target": "No Range",
    "bargain": "Pechincha",
    "drop": "Queda",
    "drop_silent": "Queda",
    "swift": "Swift 225+",
    "latam": "🌎 LATAM",
    "suspect": "⚠️ Conferir",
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
  .sub-note {
    font-size: 10.5px; color: var(--muted); white-space: normal;
    overflow-wrap: anywhere; line-height: 1.24; margin-top: 2px;
  }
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
  .b-focus { background: rgba(224, 82, 151, 0.22); border-color: rgba(255, 194, 224, 0.65); color: #FFD6EC; }
  .b-duo { background: rgba(224, 82, 151, 0.16); border-color: rgba(224, 82, 151, 0.50); color: var(--mb-100); }
  .b-target, .b-bargain, .b-drop { background: rgba(52, 211, 153, 0.14); border-color: rgba(52, 211, 153, 0.48); color: var(--green); }
  .b-swift { background: rgba(125, 211, 252, 0.14); border-color: rgba(125, 211, 252, 0.45); color: var(--blue); }
  .b-foreign { color: var(--muted); }
  .b-new {
    display: inline-block; margin-left: 4px; padding: 1px 5px; border-radius: 4px;
    background: rgba(52, 211, 153, 0.20); border: 1px solid rgba(52, 211, 153, 0.55);
    color: var(--green); font-size: 9.5px; font-weight: 700; vertical-align: middle;
  }
  .view-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
  .view-tab {
    background: var(--surface-2); border: 1px solid var(--border); color: var(--muted);
    padding: 6px 14px; border-radius: 9px; cursor: pointer; font-size: 12.5px; font-weight: 600;
    transition: border-color .12s, color .12s, background .12s;
  }
  .view-tab:hover { border-color: var(--mb-75); color: var(--text); }
  .view-tab.active {
    background: linear-gradient(135deg, var(--mb-50) 0%, var(--mb-75) 100%);
    border-color: transparent; color: #fff;
  }
  .recent-bar {
    display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
    margin-bottom: 8px; padding: 6px 8px; border-radius: 8px;
    background: rgba(123, 44, 191, 0.12); border: 1px solid var(--border);
  }
  .ld-focus-row { background: rgba(224, 82, 151, 0.08); }

  .ld-pill {
    display: inline-block; background: rgba(123, 44, 191, 0.28); border: 1px solid rgba(199, 146, 234, 0.35);
    color: var(--mb-100); border-radius: 5px; padding: 1px 5px; font-size: 10.5px; font-weight: 600; margin-right: 4px;
  }
  .vs-hot { color: var(--green); font-weight: 700; white-space: nowrap; }
  .vs-good { color: var(--green-soft); font-weight: 600; white-space: nowrap; }
  .vs-bad { color: var(--rose); white-space: nowrap; }

  .open-link {
    display: inline-block; margin-top: 2px; padding: 2px 6px; border-radius: 5px;
    background: rgba(224, 82, 151, 0.16); border: 1px solid rgba(224, 82, 151, 0.45);
    color: var(--mb-100); font-size: 10.5px; font-weight: 600; text-decoration: none; white-space: nowrap;
  }
  .open-link:hover { background: var(--mb-75); color: #fff; text-decoration: none; }
  .acts { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 3px; }
  .act-btn {
    display: inline-block; padding: 2px 6px; border-radius: 5px; cursor: pointer;
    background: var(--surface-2); border: 1px solid var(--border);
    color: var(--muted); font-size: 10.5px; font-weight: 600; white-space: nowrap; text-decoration: none;
  }
  .act-btn:hover { border-color: var(--mb-75); color: #fff; text-decoration: none; }
  .act-sold { border-color: rgba(52, 211, 153, 0.45); color: var(--green); }
  .act-sold:hover { background: rgba(52, 211, 153, 0.22); }
  .act-zap { border-color: rgba(52, 211, 153, 0.40); color: var(--green-soft); }
  .inv-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-bottom: 10px; }
  .inv-card { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 8px 11px; }
  .inv-card .lbl { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .3px; }
  .inv-card .val { font-size: 17px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
  .inv-card .sub-l { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .inv-form { background: rgba(21, 16, 48, 0.96); border: 1px solid var(--border-strong); border-radius: 10px; padding: 11px 12px; margin-bottom: 10px; }
  .inv-form-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin-bottom: 8px; }
  .inv-field { display: flex; flex-direction: column; gap: 3px; }
  .inv-field label { font-size: 11px; color: var(--muted); font-weight: 600; }
  .inv-field input, .inv-field select {
    background: var(--mb-0); border: 1px solid var(--border); color: var(--text);
    border-radius: 7px; padding: 5px 8px; font-size: 12px; height: 30px; outline: none; width: 100%;
  }
  .inv-field input:focus, .inv-field select:focus { border-color: var(--mb-75); }
  .btn-primary {
    background: linear-gradient(135deg, var(--mb-50) 0%, var(--mb-75) 100%);
    border: none; color: #fff; padding: 6px 13px; border-radius: 8px; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .btn-primary:hover { filter: brightness(1.08); }
  @media (max-width: 980px) {
    .inv-grid, .inv-form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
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
      <div class="sub">Atualizado em <span id="gen-at"></span> • Câmbio ref.: <strong>US$ 1 = R$ <span id="fx-usd">5,60</span></strong> • Clique na linha para expandir</div>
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
            <th class="num">R$/LD (P50)</th><th class="num" title="Piso de revenda internacional G2G/Eldorado">Piso G2G (US$)</th>
            <th class="num" title="Mediana dos anúncios marcados como vendidos">Vendidas (P50)</th><th class="num">Máximo</th>
          </tr>
        </thead>
        <tbody id="ld-body"></tbody>
      </table>
    </div>
  </section>

  <section>
    <div class="view-tabs" id="view-tabs">
      <button class="view-tab active" data-view="recent" type="button">🆕 Mais Recentes (<span id="tab-recent-cnt">0</span>)</button>
      <button class="view-tab" data-view="roi" type="button">💰 Melhor ROI (<span id="tab-roi-cnt">0</span>)</button>
      <button class="view-tab" data-view="focus" type="button">🎯 Foco 5–8+ LDs (<span id="tab-focus-cnt">0</span>)</button>
      <button class="view-tab" data-view="all" type="button">📊 Todas as Contas (<span id="tab-all-cnt">0</span>)</button>
      <button class="view-tab" data-view="sold" type="button">✅ Vendidas (<span id="tab-sold-cnt">0</span>)</button>
      <button class="view-tab" data-view="expired" type="button">⏳ Expiradas (&gt;7d) (<span id="tab-exp-cnt">0</span>)</button>
      <button class="view-tab" data-view="inventory" type="button">💼 Meu Estoque (<span id="tab-inv-cnt">0</span>)</button>
    </div>
    <div class="sec-head">
      <h2 class="sec-title"><span id="view-heading">Contas Mais Recentes Adicionadas</span> (<span id="shown-count">0</span>)</h2>
      <button class="pill" id="btn-reset" type="button">Limpar filtros</button>
    </div>
    <div class="recent-bar" id="recent-bar">
      <span class="muted" style="font-weight:600">Mostrar:</span>
      <button class="pill active" data-rmode="added" type="button">✨ Inéditas (descobertas)</button>
      <button class="pill" data-rmode="seen" type="button">♻️ Últimas Postadas / Reposts</button>
      <span class="muted" style="margin-left:6px;font-weight:600">Período:</span>
      <button class="pill active" data-window="all" type="button">Todas</button>
      <button class="pill" data-window="1" type="button">1h</button>
      <button class="pill" data-window="3" type="button">3h</button>
      <button class="pill" data-window="6" type="button">6h</button>
      <button class="pill" data-window="12" type="button">12h</button>
      <button class="pill" data-window="24" type="button">24h</button>
      <button class="pill" data-window="48" type="button">48h</button>
    </div>
    <div class="controls">
      <input id="q" type="search" placeholder="Buscar LD (Lucifer, Nephthys...), vendedor, grupo ou PvP...">
      <select id="sort">
        <option value="recent">Ordenar: Mais Recentes (Adicionadas)</option>
        <option value="roi_combo">Ordenar: 🏆 Melhor ROI + Lucro</option>
        <option value="roi_desc">Ordenar: 🔥 Maior ROI (%)</option>
        <option value="profit_desc">Ordenar: 💰 Maior Lucro Est. (R$)</option>
        <option value="pct">Ordenar: Melhor % vs. Mediana</option>
        <option value="prio">Ordenar: Prioridade (Jackpot / Foco 5–8+)</option>
        <option value="price_asc">Ordenar: Menor Preço (R$)</option>
        <option value="rld_asc">Ordenar: Menor R$/LD</option>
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
        <option value="5+">🎯 5–8+ LDs (Foco)</option>
        <option value="2">2 LDs (Lúcifer)</option>
        <option value="3">3 LDs</option>
        <option value="4">4 LDs</option>
        <option value="5">5 LDs</option>
        <option value="6">6 LDs</option>
        <option value="7">7 LDs</option>
        <option value="8+">8+ LDs</option>
      </select>
      <select id="f-orig">
        <option value="">Origem: Todas</option>
        <option value="Facebook">Facebook (Todos)</option>
        <option value="LATAM">Facebook (LATAM)</option>
        <option value="WhatsApp">WhatsApp</option>
      </select>
    </div>
    <div class="toggles" id="toggles">
      <button class="pill" data-k="focus58" type="button">🎯 Foco 5–8+ LDs</button>
      <button class="pill" data-k="roi40" type="button">🔥 ROI &ge; 40%</button>
      <button class="pill" data-k="profit250" type="button">💰 Lucro &ge; R$ 250</button>
      <button class="pill" data-k="roipos" type="button">📈 ROI Positivo</button>
      <button class="pill" data-k="urgent" type="button">Só Alvos / Jackpot</button>
      <button class="pill" data-k="lucifer" type="button">Com Lúcifer</button>
      <button class="pill" data-k="below" type="button">Abaixo da Mediana</button>
      <button class="pill" data-k="p1000" type="button">Até R$ 1.000</button>
      <button class="pill" data-k="p1500" type="button">Até R$ 1.500</button>
      <button class="pill" data-k="showLatam" type="button">🌎 Mostrar LATAM / Gringo</button>
    </div>
    <div class="acc-wrap" id="acc-list-wrap">
      <table class="acc-table">
        <colgroup>
          <col style="width:100px">
          <col style="width:58px">
          <col style="width:25%">
          <col style="width:110px">
          <col style="width:124px">
          <col style="width:15%">
          <col style="width:14%">
          <col style="width:124px">
        </colgroup>
        <thead>
          <tr>
            <th>Status</th><th>Srv</th><th>LDs</th><th class="num">Preço</th>
            <th>vs. Mercado</th><th>Swift / Runas</th><th>Vendedor / Origem</th><th>Adicionada / Post</th>
          </tr>
        </thead>
        <tbody id="acc-body"></tbody>
      </table>
    </div>
    <div id="inventory-panel" class="hidden">
      <div class="inv-grid" id="inv-kpis"></div>
      <div class="controls" style="justify-content:space-between;margin-bottom:8px">
        <div class="muted" id="inv-calib-note">Calibração automática de piso ativa com 2+ vendas reais na mesma faixa de LD.</div>
        <div class="sec-actions">
          <button class="btn-primary" id="btn-inv-new" type="button">+ Adicionar Conta</button>
          <button class="pill" id="btn-inv-reload" type="button">Atualizar</button>
        </div>
      </div>
      <div id="inv-form" class="inv-form hidden">
        <input type="hidden" id="inv-id" value="">
        <input type="hidden" id="inv-anuncio-id" value="">
        <div class="sec-head" style="margin-bottom:6px">
          <strong id="inv-form-title" style="color:var(--mb-100)">Cadastrar / Editar Conta no Estoque</strong>
          <button class="pill" id="btn-inv-cancel" type="button">Cancelar</button>
        </div>
        <div class="inv-form-grid">
          <div class="inv-field"><label>Qtd LDs</label><input id="inv-qtd" type="number" min="2" max="50" placeholder="5"></div>
          <div class="inv-field"><label>Servidor</label><select id="inv-srv"><option value="Global">Global</option><option value="Europa">Europa</option><option value="Ásia">Ásia</option></select></div>
          <div class="inv-field" style="grid-column:span 2"><label>LDs / Descrição curta</label><input id="inv-lds" type="text" placeholder="Ex.: Maximilian + Elenoa + Elena + Douman + Celia"></div>
          <div class="inv-field"><label>Pago na conta (R$)</label><input id="inv-custo" type="number" step="0.01" placeholder="275"></div>
          <div class="inv-field"><label>Taxa Mid (R$)</label><input id="inv-mid" type="number" step="0.01" value="0"></div>
          <div class="inv-field"><label>Data compra</label><input id="inv-data" type="date"></div>
          <div class="inv-field"><label>E-mail dedicado (@alezmail.com)</label><input id="inv-email" type="text" placeholder="conta@alezmail.com"></div>
          <div class="inv-field"><label>PlayerAuctions (US$)</label><input id="inv-pa" type="number" step="0.01" placeholder="249"></div>
          <div class="inv-field"><label>Eldorado (US$)</label><input id="inv-eld" type="number" step="0.01" placeholder="249"></div>
          <div class="inv-field"><label>G2G (US$)</label><input id="inv-g2g" type="number" step="0.01" placeholder="249"></div>
          <div class="inv-field"><label>Link Imgur</label><input id="inv-imgur" type="text" placeholder="https://imgur.com/a/..."></div>
        </div>
        <div class="inv-form-grid" style="grid-template-columns:1fr auto;align-items:end;margin-bottom:0">
          <div class="inv-field"><label>Observações (sem senhas)</label><input id="inv-notas" type="text" placeholder="Ex.: Recusada proposta de US$ 100"></div>
          <button class="btn-primary" id="btn-inv-save" type="button">Salvar no Estoque</button>
        </div>
      </div>
      <div id="inv-sell-form" class="inv-form hidden">
        <input type="hidden" id="inv-sell-id" value="">
        <div class="sec-head" style="margin-bottom:6px">
          <strong style="color:var(--green)">Registrar Venda Realizada — <span id="inv-sell-title"></span></strong>
          <button class="pill" id="btn-sell-cancel" type="button">Cancelar</button>
        </div>
        <div class="inv-form-grid">
          <div class="inv-field"><label>Plataforma</label><select id="inv-sell-plat"><option value="PlayerAuctions">PlayerAuctions (18%)</option><option value="Eldorado">Eldorado (10%)</option><option value="G2G">G2G (12%)</option><option value="EpicNPC">EpicNPC (5%)</option><option value="Direto">Direto (0%)</option></select></div>
          <div class="inv-field"><label>Preço vendido (US$)</label><input id="inv-sell-usd" type="number" step="0.01" placeholder="129"></div>
          <div class="inv-field"><label>Taxa (%)</label><input id="inv-sell-fee" type="number" step="0.1" value="18"></div>
          <div class="inv-field"><label>Líquido recebido (R$, opcional)</label><input id="inv-sell-liq" type="number" step="0.01" placeholder="Auto se vazio"></div>
        </div>
        <div class="inv-form-grid" style="grid-template-columns:200px 1fr auto;align-items:end;margin-bottom:0">
          <div class="inv-field"><label>Data da venda</label><input id="inv-sell-data" type="date"></div>
          <div class="muted">Se deixar "Líquido (R$)" vazio, calcula automático usando o câmbio do dia + spread 0,97×.</div>
          <button class="btn-primary" id="btn-sell-confirm" type="button">Confirmar Venda</button>
        </div>
      </div>
      <div class="acc-wrap">
        <table class="acc-table">
          <colgroup>
            <col style="width:94px"><col style="width:74px"><col style="width:24%"><col style="width:98px">
            <col style="width:155px"><col style="width:130px"><col style="width:135px"><col style="width:128px">
          </colgroup>
          <thead>
            <tr>
              <th>Status</th><th>Srv / LDs</th><th>Conta / LDs</th><th class="num">Investido</th>
              <th>Anúncios / Líq. Est.</th><th>Resultado Real</th><th>E-mail / Álbum</th><th>Ações</th>
            </tr>
          </thead>
          <tbody id="inv-body"></tbody>
        </table>
      </div>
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

const state = {
  view: "recent", recentMode: "added", recentWindow: "all",
  srvTab: "Global", ldCollapsed: false, qCollapsed: true,
  q: "", sort: "recent", srv: "", lds: "", orig: "",
  focus58: false, roi40: false, profit250: false, roipos: false,
  urgent: false, lucifer: false, below: false, p1000: false, p1500: false, showLatam: false
};

function renderHeader() {
  document.getElementById("gen-at").textContent = DATA.generated_at;
  if (DATA.fx_usd) document.getElementById("fx-usd").textContent = Number(DATA.fx_usd).toFixed(2).replace(".", ",");
  const k = DATA.kpis;
  document.getElementById("kpis").innerHTML = [
    `<div class="kpi"><strong>${k.total}</strong> ativas BR/base</div>`,
    `<div class="kpi"><strong style="color:var(--green)">${k.added_24h}</strong> novas (24h)</div>`,
    `<div class="kpi"><strong style="color:var(--gold)">${k.roi_hot}</strong> ROI &ge; 40%</div>`,
    `<div class="kpi"><strong style="color:var(--mb-100)">${k.focus_5_8}</strong> foco 5–8+ LDs</div>`,
    `<div class="kpi"><strong style="color:var(--green-soft)">${k.vendidas ?? 0}</strong> vendidas</div>`,
    `<div class="kpi"><strong style="color:var(--gold)">${k.urgent}</strong> alvos / jackpots</div>`
  ].join("");
  document.getElementById("tab-recent-cnt").textContent = String(k.added_24h);
  document.getElementById("tab-roi-cnt").textContent = String(k.roi_pos ?? 0);
  document.getElementById("tab-focus-cnt").textContent = String(k.focus_5_8);
  document.getElementById("tab-all-cnt").textContent = String(k.total);
  document.getElementById("tab-sold-cnt").textContent = String(k.vendidas ?? 0);
  document.getElementById("tab-exp-cnt").textContent = String(k.expiradas ?? 0);
  const invCnt = (DATA.inventory_summary && DATA.inventory_summary.em_estoque != null)
    ? DATA.inventory_summary.em_estoque
    : (DATA.inventory || []).filter(x => x.status === "estoque").length;
  document.getElementById("tab-inv-cnt").textContent = String(invCnt);
}

function renderLdTable() {
  const latamTab = "🌎 LATAM / Gringo";
  const srvs = ["Global", "Todos", "Europa", "Ásia"].filter(s => DATA.ld_table.some(r => r.servidor === s));
  srvs.push(latamTab);
  if (!srvs.includes(state.srvTab) && srvs.length) state.srvTab = srvs[0];
  document.getElementById("srv-tabs").innerHTML = srvs.map(s =>
    `<button class="pill ${state.srvTab === s ? "active" : ""}" data-srv="${esc(s)}" type="button">${esc(s)}</button>`
  ).join("");
  document.querySelectorAll("#srv-tabs .pill").forEach(b => b.onclick = () => { state.srvTab = b.dataset.srv; renderLdTable(); });

  const isLatamTab = state.srvTab === latamTab;
  const fmtStat = v => v == null ? "—" : fmtBRL(v);
  const rows = isLatamTab ? (DATA.ld_table_latam || []) : DATA.ld_table.filter(r => r.servidor === state.srvTab);
  document.getElementById("ld-body").innerHTML = rows.length ? rows.map(r => {
    const isFocus = r.ld_sort >= 5;
    const soldTxt = r.vendidas_n ? `${fmtBRL(r.vendidas_p50)} <span class="muted">(${r.vendidas_n})</span>` : "—";
    return `
    <tr data-ld="${esc(r.ld_label)}" class="${isFocus ? "ld-focus-row" : ""}" title="Clique para filtrar contas com ${esc(r.ld_label)} LDs">
      <td><strong>${isFocus ? "🎯 " : ""}${esc(r.ld_label)} ${r.ld_label === "1" ? "LD" : "LDs"}</strong></td>
      <td class="num">${r.amostras}</td>
      <td class="num">${fmtStat(r.min)}</td>
      <td class="num" style="color:var(--green)">${fmtStat(r.p25)}</td>
      <td class="num"><strong>${fmtStat(r.p50)}</strong></td>
      <td class="num"${r.outliers_removidos ? ` title="${r.outliers_removidos} extremo(s) filtrado(s)"` : ""}>${fmtStat(r.media)}</td>
      <td class="num muted">${r.r_por_ld_p50 != null ? fmtBRL(r.r_por_ld_p50) + "/LD" : "—"}</td>
      <td class="num" style="color:var(--gold)" title="${r.g2g_net_brl ? "Líquido est. após taxas: " + fmtBRL(r.g2g_net_brl) : ""}">${esc(r.g2g_usd || "—")}</td>
      <td class="num" style="color:var(--green-soft)">${soldTxt}</td>
      <td class="num muted">${fmtStat(r.max)}</td>
    </tr>`;
  }).join("") : `<tr><td colspan="10" class="empty">${isLatamTab ? "Coletando amostras dos grupos LATAM/Gringo para estudo..." : "Sem dados para este servidor."}</td></tr>`;

  document.querySelectorAll("#ld-body tr[data-ld]").forEach(tr => tr.onclick = () => {
    const n = tr.dataset.ld === "10+" ? 10 : parseInt(tr.dataset.ld, 10);
    const val = n >= 8 ? "8+" : String(n);
    setView("all", false);
    document.getElementById("f-lds").value = val;
    state.lds = val;
    if (isLatamTab) {
      state.showLatam = true;
      const bLat = document.querySelector('#toggles .pill[data-k="showLatam"]');
      if (bLat) bLat.classList.add("active");
      document.getElementById("f-orig").value = "LATAM";
      state.orig = "LATAM";
    } else if (state.srvTab !== "Todos") {
      document.getElementById("f-srv").value = state.srvTab;
      state.srv = state.srvTab;
    }
    renderAccounts();
    document.getElementById("acc-body").scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function tierBadgeClass(t) {
  if (t === "jackpot") return "b-jackpot";
  if (t === "focus_5_8") return "b-focus";
  if (t === "duo_premium" || t === "lucifer_usd") return "b-duo";
  if (t === "target" || t === "bargain" || t === "drop") return "b-target";
  if (t === "swift") return "b-swift";
  if (t === "foreign" || t === "latam" || t === "suspect") return "b-foreign";
  return "";
}

function wppLink(a) {
  const m = String(a.vendedores || "").match(/(?:\\+?55)?\\s*\\(?(\\d{2})\\)?\\s*(9?\\d{4})[-\\s]?(\\d{4})/);
  if (!m) return "";
  const msg = `Opa! Ainda está disponível a conta de ${a.qtd_lds || ""} LDs (${a.lds_texto || ""})?`.slice(0, 140);
  return `https://wa.me/55${m[1]}${m[2]}${m[3]}?text=${encodeURIComponent(msg)}`;
}

async function toggleSold(id, action, btn) {
  if (location.protocol === "file:") {
    alert("Abra o painel pelo servidor do notebook (http://192.168.15.49:8080/radar_sw.html) para marcar contas como vendidas no banco.");
    return;
  }
  const ep = action === "reopen" ? "/api/reopen" : "/api/mark-sold";
  if (btn) btn.disabled = true;
  try {
    const resp = await fetch(ep, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, motivo: "manual" }) });
    const res = await resp.json();
    if (!resp.ok || !res.ok) throw new Error(res.error || "Erro HTTP");
    const acc = DATA.accounts.find(x => x.id === id);
    if (acc) {
      const prev = acc.status || "ativo";
      acc.status = res.status;
      if (prev === "ativo") DATA.kpis.total = Math.max(0, (DATA.kpis.total || 0) - 1);
      else if (prev === "vendido") DATA.kpis.vendidas = Math.max(0, (DATA.kpis.vendidas || 0) - 1);
      else if (prev === "expirado") DATA.kpis.expiradas = Math.max(0, (DATA.kpis.expiradas || 0) - 1);

      if (res.status === "vendido") {
        acc.vendido_motivo = "manual";
        DATA.kpis.vendidas = (DATA.kpis.vendidas || 0) + 1;
      } else {
        acc.vendido_motivo = "";
        DATA.kpis.total = (DATA.kpis.total || 0) + 1;
      }
    }
    renderHeader();
    renderAccounts();
  } catch (err) {
    alert("Falha ao atualizar status: " + err.message);
    if (btn) btn.disabled = false;
  }
}

function copyWppQuery(id, btn) {
  const a = DATA.accounts.find(x => x.id === id);
  if (!a) return;
  const txt = (a.lds_texto && !a.lds_texto.includes("ver album")) ? a.lds_texto.split("+")[0].trim().slice(0, 40) : String(a.vendedores || "");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(txt).catch(() => {});
  }
  if (btn) {
    const old = btn.textContent;
    btn.textContent = "Copiado!";
    setTimeout(() => { btn.textContent = old; }, 1400);
  }
}

function setView(v, autoRender = true) {
  state.view = v;
  const isInv = v === "inventory";
  const showRecentBar = !isInv && v !== "sold" && v !== "expired";
  document.querySelectorAll("#view-tabs .view-tab").forEach(b => b.classList.toggle("active", b.dataset.view === v));
  document.getElementById("recent-bar").classList.toggle("hidden", !showRecentBar);
  document.querySelector(".controls").classList.toggle("hidden", isInv);
  document.getElementById("toggles").classList.toggle("hidden", isInv);
  document.getElementById("acc-list-wrap").classList.toggle("hidden", isInv);
  document.getElementById("btn-reset").classList.toggle("hidden", isInv);
  document.getElementById("inventory-panel").classList.toggle("hidden", !isInv);

  if (isInv) {
    document.getElementById("view-heading").textContent = "Meu Estoque & ROI Real";
    if (autoRender) renderInventory();
    return;
  }
  if (v === "recent") {
    state.sort = "recent";
    document.getElementById("sort").value = "recent";
    document.getElementById("view-heading").textContent = "Contas Mais Recentes Adicionadas";
  } else if (v === "roi") {
    state.sort = "roi_combo";
    document.getElementById("sort").value = "roi_combo";
    document.getElementById("view-heading").textContent = "Melhores Oportunidades de ROI Estimado (Líquido pós G2G + Mid + Spread)";
  } else if (v === "focus") {
    state.sort = "prio";
    document.getElementById("sort").value = "prio";
    document.getElementById("view-heading").textContent = "Foco Principal: 5, 6, 7, 8+ LDs";
  } else if (v === "sold") {
    state.sort = "recent";
    document.getElementById("sort").value = "recent";
    document.getElementById("view-heading").textContent = "Contas Marcadas como Vendidas (Parâmetro de Mercado)";
  } else if (v === "expired") {
    state.sort = "recent";
    document.getElementById("sort").value = "recent";
    document.getElementById("view-heading").textContent = "Contas Expiradas (>7 dias sem reaparecer — não poluem Vendidas P50)";
  } else {
    if (state.sort === "recent" || state.sort === "roi_combo") {
      state.sort = "pct";
      document.getElementById("sort").value = "pct";
    }
    document.getElementById("view-heading").textContent = "Todas as Contas";
  }
  if (autoRender) renderAccounts();
}

function renderVsCell(a) {
  let top = "";
  if (a.pct_vs_p50 != null && a.p50_ref != null) {
    const p = Math.round(a.pct_vs_p50);
    const cls = p <= -30 ? "vs-hot" : p <= -15 ? "vs-good" : p > 15 ? "vs-bad" : "";
    const prefix = p <= -30 ? "🔥 " : p <= -15 ? "💎 " : p <= 15 ? "✅ " : "🔺 ";
    const pStr = p > 0 ? `+${p}%` : `${p}%`;
    top = `<div class="${cls}">${prefix}${pStr}</div><div class="muted">P50 ${fmtBRL(a.p50_ref)}</div>`;
  } else {
    top = `<div class="muted">${esc(a.vs_mercado || "—")}</div>`;
  }
  if (a.g2g_short) {
    let gCls = "color:var(--muted)";
    if (a.g2g_suspect) gCls = "color:var(--rose);font-weight:700";
    else if (a.g2g_profit_min != null && (a.g2g_profit_min >= 250 || (a.g2g_profit_mid >= 300 && a.g2g_roi_mid >= 45))) gCls = "color:var(--green);font-weight:700";
    else if (a.g2g_profit_mid != null && a.g2g_profit_mid >= 120 && (a.g2g_roi_mid ?? 0) >= 20) gCls = "color:var(--gold);font-weight:700";
    top += `<div style="font-size:10.5px;white-space:nowrap;${gCls}" title="${esc(a.g2g_tip || "")}">${esc(a.g2g_short)}</div>`;
  }
  return top;
}

function renderAccounts() {
  const q = state.q.trim().toLowerCase();
  const isSoldView = state.view === "sold";
  const isExpView = state.view === "expired";
  let list = DATA.accounts.filter(a => {
    const st = a.status || "ativo";
    if (isSoldView) {
      if (st !== "vendido") return false;
    } else if (isExpView) {
      if (st !== "expirado") return false;
    } else if (st !== "ativo") {
      return false;
    }
    if (!state.showLatam && state.orig !== "LATAM" && a.is_latam && !isSoldView && !isExpView) return false;
    if (state.view === "focus" && (a.qtd_lds ?? -1) < 5) return false;
    if (state.view === "roi" && (a.foreign || a.g2g_suspect || a.g2g_profit_mid == null || a.g2g_profit_mid <= 0)) return false;
    if (!isSoldView && !isExpView && state.recentWindow !== "all") {
      const lim = Number(state.recentWindow);
      const hrs = state.recentMode === "seen" ? a.last_seen_hours_ago : a.added_hours_ago;
      if (hrs == null || hrs > lim) return false;
    }
    if (state.srv && a.srv_norm !== state.srv) return false;
    if (state.orig && !a.origens.toLowerCase().includes(state.orig.toLowerCase())) return false;
    if (state.lds) {
      if (state.lds === "5+") { if ((a.qtd_lds ?? -1) < 5) return false; }
      else if (state.lds === "8+") { if ((a.qtd_lds ?? -1) < 8) return false; }
      else if (a.qtd_lds !== Number(state.lds)) return false;
    }
    if (state.focus58 && (a.qtd_lds ?? -1) < 5) return false;
    if (state.roi40 && (a.foreign || a.g2g_suspect || a.g2g_roi_mid == null || a.g2g_roi_mid < 40 || a.g2g_profit_mid == null || a.g2g_profit_mid < 120)) return false;
    if (state.profit250 && (a.foreign || a.g2g_suspect || a.g2g_profit_mid == null || a.g2g_profit_mid < 250)) return false;
    if (state.roipos && (a.foreign || a.g2g_suspect || a.g2g_profit_mid == null || a.g2g_profit_mid <= 0)) return false;
    if (state.urgent && !a.urgent) return false;
    if (state.lucifer && !a.tem_lucifer) return false;
    if (state.below && (a.pct_vs_p50 == null || a.pct_vs_p50 >= 0)) return false;
    if (state.p1000 && (a.preco_brl == null || a.preco_brl > 1000 || a.foreign)) return false;
    if (state.p1500 && (a.preco_brl == null || a.preco_brl > 1500 || a.foreign)) return false;
    if (q) {
      const hay = `${a.lds_texto} ${a.lds_canon} ${a.vendedores} ${a.origens} ${a.pvp_extras} ${a.runas_speed} ${a.servidor}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const numOrInf = (v, desc = false) => v == null ? (desc ? -1e12 : 1e12) : v;
  const isRoiValid = a => !a.foreign && !a.g2g_suspect;
  list.sort((a, b) => {
    if (state.sort === "recent") {
      if (isExpView || (state.recentMode === "seen" && !isSoldView)) {
        return (b.last_seen_ts - a.last_seen_ts) || (b.id - a.id);
      }
      return (b.added_ts - a.added_ts) || (b.id - a.id);
    }
    if (state.sort === "roi_combo") {
      const va = isRoiValid(a) && a.g2g_roi_rank_score != null, vb = isRoiValid(b) && b.g2g_roi_rank_score != null;
      if (va !== vb) return va ? -1 : 1;
      return numOrInf(b.g2g_roi_rank_score, true) - numOrInf(a.g2g_roi_rank_score, true) || numOrInf(b.g2g_profit_mid, true) - numOrInf(a.g2g_profit_mid, true);
    }
    if (state.sort === "roi_desc") {
      const va = isRoiValid(a) && a.g2g_roi_mid != null, vb = isRoiValid(b) && b.g2g_roi_mid != null;
      if (va !== vb) return va ? -1 : 1;
      return numOrInf(b.g2g_roi_mid, true) - numOrInf(a.g2g_roi_mid, true) || numOrInf(b.g2g_profit_mid, true) - numOrInf(a.g2g_profit_mid, true);
    }
    if (state.sort === "profit_desc") {
      const va = isRoiValid(a) && a.g2g_profit_mid != null, vb = isRoiValid(b) && b.g2g_profit_mid != null;
      if (va !== vb) return va ? -1 : 1;
      return numOrInf(b.g2g_profit_mid, true) - numOrInf(a.g2g_profit_mid, true) || numOrInf(b.g2g_roi_mid, true) - numOrInf(a.g2g_roi_mid, true);
    }
    if (state.sort === "pct") return numOrInf(a.pct_vs_p50) - numOrInf(b.pct_vs_p50) || a.rank - b.rank || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    if (state.sort === "prio") return a.rank - b.rank || numOrInf(a.pct_vs_p50) - numOrInf(b.pct_vs_p50) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    if (state.sort === "price_asc") return (a.foreign - b.foreign) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    if (state.sort === "rld_asc") return (a.foreign - b.foreign) || numOrInf(a.r_por_ld) - numOrInf(b.r_por_ld);
    if (state.sort === "lds_desc") return numOrInf(b.qtd_lds, true) - numOrInf(a.qtd_lds, true) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    return (b.added_ts - a.added_ts) || (b.id - a.id);
  });

  const totalDen = isSoldView ? (DATA.kpis.vendidas ?? list.length) : isExpView ? (DATA.kpis.expiradas ?? list.length) : DATA.kpis.total;
  document.getElementById("shown-count").textContent = `${list.length} de ${totalDen}`;
  document.getElementById("acc-body").innerHTML = list.length ? list.map(a => {
    const link = safeUrl(a.link);
    const zapUrl = wppLink(a);
    const isWpp = (a.origens || "").toLowerCase().includes("whatsapp");
    const priceStr = a.foreign ? esc(a.obs_preco || "USD/Gringo") : `<strong>${fmtBRL(a.preco_brl)}</strong>`;
    const obsClean = (!a.foreign && a.obs_preco) ? a.obs_preco.replace(/\\[LATAM[^\\]]*\\]\\s*/, "").trim() : "";
    const subPrice = obsClean ? `<div class="sub-note" title="${esc(obsClean)}">${esc(obsClean)}</div>` : "";
    const rldStr = (!a.foreign && a.r_por_ld != null) ? `<div class="muted">${fmtBRL(a.r_por_ld)}/LD</div>` : "";
    const ldPill = `${a.qtd_lds != null ? a.qtd_lds + " LD" + (a.qtd_lds === 1 ? "" : "s") : "LDs"}${a.tier_max ? " • " + esc(a.tier_max) : ""}`;
    const infoParts = [a.swift_max ? `Swift ${a.swift_max}` : "", stripUrls(a.runas_speed), stripUrls(a.pvp_extras)].filter(Boolean);
    const infoText = infoParts.join(" • ") || "—";
    const origShort = shortOrigin(a.origens || "—");
    const newTag = (a.status === "ativo" && a.added_hours_ago != null && a.added_hours_ago <= 6) ? '<span class="b-new">NOVA</span>' : "";
    const showSeen = (!isSoldView && state.recentMode === "seen") || isExpView;
    const tsRaw = showSeen ? (a.ultima_vez_visto || a.primeira_vez_visto) : a.primeira_vez_visto;
    const tsShort = tsRaw ? tsRaw.replace(/\\/\\d{4}/, "") : "—";
    const repostTag = (showSeen && a.vezes_visto > 1) ? ` <span class="muted">(${a.vezes_visto}×)</span>` : "";
    const soldBtn = a.status === "vendido"
      ? `<button class="act-btn" type="button" onclick="event.stopPropagation();toggleSold(${a.id},'reopen',this)" title="Voltar para ativas">↩ Reabrir</button>`
      : a.status === "expirado"
      ? `<button class="act-btn act-sold" type="button" onclick="event.stopPropagation();toggleSold(${a.id},'sold',this)" title="Confirmar como vendida (entra em Vendidas P50)">✅ Vendida</button><button class="act-btn" type="button" onclick="event.stopPropagation();toggleSold(${a.id},'reopen',this)" title="Reabrir como ativa">↩</button>`
      : `<button class="act-btn act-sold" type="button" onclick="event.stopPropagation();toggleSold(${a.id},'sold',this)" title="Marcar como vendida (preserva preço na base)">✅ Vendida</button>`;
    const zapBtn = zapUrl ? `<a class="act-btn act-zap" href="${esc(zapUrl)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="Chamar vendedor no WhatsApp">Zap</a>` : "";
    const copyBtn = isWpp ? `<button class="act-btn" type="button" onclick="event.stopPropagation();copyWppQuery(${a.id},this)" title="Copiar trecho para buscar na lupa do grupo">📋</button>` : "";
    const invBtn = a.status !== "vendido" ? `<button class="act-btn" type="button" onclick="event.stopPropagation();prefillInventoryFromRadar(${a.id})" title="Cadastrar em Meu Estoque">💼</button>` : "";
    const openBtn = link ? `<a class="open-link" href="${esc(link)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">Abrir</a>` : "";
    const badgeLbl = a.status === "vendido" ? "✅ Vendida" : a.status === "expirado" ? "⏳ Expirada (>7d)" : a.badge;
    return `<tr>
      <td><span class="badge ${tierBadgeClass(a.alert_tier)}">${esc(badgeLbl)}</span>${newTag}</td>
      <td>${esc(a.srv_norm)}</td>
      <td title="${esc(a.lds_texto)}"><div class="clamp"><span class="ld-pill">${ldPill}</span>${esc(a.lds_texto)}</div></td>
      <td class="num">${priceStr}${rldStr}${subPrice}</td>
      <td>${renderVsCell(a)}</td>
      <td title="${esc(infoText)}"><div class="clamp muted" style="color:var(--text)">${esc(infoText)}</div></td>
      <td title="${esc(a.vendedores + ' | ' + a.origens)}"><div class="clamp"><strong>${esc(a.vendedores || "—")}</strong> <span class="muted">• ${esc(origShort)}</span></div></td>
      <td><div style="font-size:11.5px;font-weight:600">${esc(tsShort)}${repostTag}</div><div class="muted">${esc(a.vendido_motivo || a.data_post || "")}</div><div class="acts">${openBtn}${zapBtn}${copyBtn}${invBtn}${soldBtn}</div></td>
    </tr>`;
  }).join("") : '<tr><td colspan="8" class="empty">Nenhuma conta encontrada com os filtros atuais.</td></tr>';

  document.querySelectorAll("#acc-body tr").forEach(tr => tr.onclick = e => {
    if (e.target.closest("a")) return;
    tr.classList.toggle("expanded");
  });
}

document.querySelectorAll("#view-tabs .view-tab").forEach(b => b.onclick = () => setView(b.dataset.view));
document.querySelectorAll("#recent-bar .pill[data-rmode]").forEach(b => b.onclick = () => {
  state.recentMode = b.dataset.rmode;
  document.querySelectorAll("#recent-bar .pill[data-rmode]").forEach(x => x.classList.toggle("active", x === b));
  if (state.view === "recent") {
    document.getElementById("view-heading").textContent = state.recentMode === "seen" ? "Últimas Postadas / Reposts" : "Contas Mais Recentes Adicionadas";
  }
  renderAccounts();
});
document.querySelectorAll("#recent-bar .pill[data-window]").forEach(b => b.onclick = () => {
  state.recentWindow = b.dataset.window;
  document.querySelectorAll("#recent-bar .pill[data-window]").forEach(x => x.classList.toggle("active", x === b));
  renderAccounts();
});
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
  Object.assign(state, {
    recentWindow: "all", q: "", srv: "", lds: "", orig: "",
    focus58: false, roi40: false, profit250: false, roipos: false,
    urgent: false, lucifer: false, below: false, p1000: false, p1500: false, showLatam: false
  });
  document.getElementById("q").value = "";
  document.getElementById("f-srv").value = "";
  document.getElementById("f-lds").value = "";
  document.getElementById("f-orig").value = "";
  document.querySelectorAll("#toggles .pill").forEach(b => b.classList.remove("active"));
  document.querySelectorAll("#recent-bar .pill[data-window]").forEach(x => x.classList.toggle("active", x.dataset.window === "all"));
  setView(state.view);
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

const INV_FEES = { PlayerAuctions: 18, Eldorado: 10, G2G: 12, EpicNPC: 5, Direto: 0 };
const fmtUSD = v => v == null ? "—" : "US$ " + Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 0 });
const normNormUrl = u => {
  const s = String(u || "").trim();
  if (!s) return "";
  if (s.startsWith("//")) return "https:" + s;
  if (!s.startsWith("http://") && !s.startsWith("https://") && s.includes(".")) return "https://" + s;
  return safeUrl(s);
};

function renderInventory() {
  const items = DATA.inventory || [];
  const s = DATA.inventory_summary || {};
  document.getElementById("shown-count").textContent = `${items.length} conta(s)`;
  document.getElementById("inv-kpis").innerHTML = [
    `<div class="inv-card"><div class="lbl">Em Estoque</div><div class="val" style="color:var(--mb-100)">${fmtBRL(s.investido_estoque_brl || 0)}</div><div class="sub-l">${s.em_estoque || 0} conta(s) ativa(s)</div></div>`,
    `<div class="inv-card"><div class="lbl">Listado PA / Eldorado</div><div class="val" style="color:var(--gold)">${fmtUSD(s.listado_pa_usd || 0)}</div><div class="sub-l">Líq. est.: ${fmtBRL(s.est_liquido_pa_brl || 0)} (PA) • ${fmtBRL(s.est_liquido_eld_brl || 0)} (Eld.)</div></div>`,
    `<div class="inv-card"><div class="lbl">Lucro Realizado</div><div class="val" style="color:var(--green)">${fmtBRL(s.lucro_realizado_brl || 0)}</div><div class="sub-l">${s.vendidas || 0} vendida(s)${s.roi_real_medio_pct != null ? " • ROI " + s.roi_real_medio_pct + "%" : ""}</div></div>`,
    `<div class="inv-card"><div class="lbl">Giro &amp; Calibração</div><div class="val">${s.giro_medio_dias != null ? s.giro_medio_dias + " dias" : "—"}</div><div class="sub-l">${(s.calibracao_por_ld && s.calibracao_por_ld.length) ? s.calibracao_por_ld.map(c => c.qtd_lds + "LD: US$" + c.floor_usd + "-" + c.ceil_usd).join(", ") : "Calibra c/ 2+ vendas/LD"}</div></div>`
  ].join("");

  document.getElementById("inv-body").innerHTML = items.length ? items.map(it => {
    const isSold = it.status === "vendida";
    const stBadge = isSold ? '<span class="badge b-target">✅ Vendida</span>' : '<span class="badge b-focus">📦 Estoque</span>';
    const giro = it.dias_giro != null ? `<div class="muted">${it.dias_giro} dia(s)</div>` : "";
    const platLines = [
      it.preco_pa_usd != null ? `PA ${fmtUSD(it.preco_pa_usd)} <span class="muted">(+${it.est_pa_roi_pct ?? 0}%)</span>` : "",
      it.preco_eldorado_usd != null ? `Eld ${fmtUSD(it.preco_eldorado_usd)} <span class="muted">(+${it.est_eld_roi_pct ?? 0}%)</span>` : "",
      it.preco_g2g_usd != null ? `G2G ${fmtUSD(it.preco_g2g_usd)}` : ""
    ].filter(Boolean).join("<br>") || '<span class="muted">—</span>';
    const resReal = isSold
      ? `<strong style="color:${(it.lucro_real_brl ?? 0) >= 0 ? "var(--green)" : "var(--rose)"}">${fmtBRL(it.lucro_real_brl)}</strong><div class="muted">${esc(it.plataforma_venda)} • ${fmtUSD(it.preco_venda_usd)} (${it.roi_real_pct ?? 0}%)</div>`
      : (it.est_eld_profit_brl != null ? `<span class="muted">Est. Eld: ${fmtBRL(it.est_eld_profit_brl)}</span>` : '<span class="muted">Aguardando venda</span>');
    const imgUrl = normNormUrl(it.imgur_url);
    const emailHtml = it.email_dedicado
      ? `<div style="font-size:11px;word-break:break-all">${esc(it.email_dedicado)}</div><button class="act-btn" type="button" data-copy="${esc(it.email_dedicado)}" onclick="copyText(this.dataset.copy,this)">📋 E-mail</button>`
      : '<span class="muted">—</span>';
    const imgBtn = imgUrl ? `<a class="open-link" href="${esc(imgUrl)}" target="_blank" rel="noopener">Imgur</a>` : "";
    const sellBtn = isSold ? "" : `<button class="act-btn act-sold" type="button" onclick="openSellForm(${it.id})">💵 Vender</button>`;
    return `<tr>
      <td>${stBadge}${giro}</td>
      <td><strong>${esc(it.servidor)}</strong><div class="muted">${it.qtd_lds || "?"} LDs${it.tem_lucifer ? " • Lúcifer" : ""}</div></td>
      <td><div class="clamp"><strong>${esc(it.lds_texto || it.titulo)}</strong></div>${it.notas ? `<div class="sub-note">${esc(it.notas)}</div>` : ""}</td>
      <td class="num"><strong>${fmtBRL(it.custo_total_brl)}</strong><div class="muted">Pago ${fmtBRL(it.custo_compra_brl)}${it.custo_mid_brl ? " + mid " + fmtBRL(it.custo_mid_brl) : ""}</div></td>
      <td style="font-size:11.5px;line-height:1.35">${platLines}</td>
      <td>${resReal}</td>
      <td>${emailHtml}<div>${imgBtn}</div></td>
      <td><div class="acts"><button class="act-btn" type="button" onclick="openInvForm(${it.id})">✏️</button>${sellBtn}<button class="act-btn" type="button" onclick="deleteInv(${it.id})">🗑️</button></div></td>
    </tr>`;
  }).join("") : '<tr><td colspan="8" class="empty">Nenhuma conta cadastrada no Meu Estoque ainda.</td></tr>';
}

function copyText(txt, btn) {
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).catch(() => {});
  if (btn) { const o = btn.textContent; btn.textContent = "Copiado!"; setTimeout(() => { btn.textContent = o; }, 1200); }
}

function openInvForm(id = null, preset = null) {
  document.getElementById("inv-sell-form").classList.add("hidden");
  const item = id ? (DATA.inventory || []).find(x => x.id === id) : null;
  const src = item || preset || {};
  document.getElementById("inv-id").value = item ? String(item.id) : "";
  document.getElementById("inv-anuncio-id").value = src.anuncio_id || "";
  document.getElementById("inv-form-title").textContent = item ? "Editar Conta #" + item.id : "Adicionar Conta ao Meu Estoque";
  document.getElementById("inv-qtd").value = src.qtd_lds ?? "";
  document.getElementById("inv-srv").value = src.servidor && ["Global","Europa","Ásia"].includes(src.servidor) ? src.servidor : "Global";
  document.getElementById("inv-lds").value = src.lds_texto || src.titulo || "";
  document.getElementById("inv-custo").value = src.custo_compra_brl ?? "";
  document.getElementById("inv-mid").value = src.custo_mid_brl ?? 0;
  document.getElementById("inv-data").value = src.data_compra || new Date().toISOString().slice(0, 10);
  document.getElementById("inv-email").value = src.email_dedicado || "";
  document.getElementById("inv-pa").value = src.preco_pa_usd ?? "";
  document.getElementById("inv-eld").value = src.preco_eldorado_usd ?? "";
  document.getElementById("inv-g2g").value = src.preco_g2g_usd ?? "";
  document.getElementById("inv-imgur").value = src.imgur_url || "";
  document.getElementById("inv-notas").value = src.notas || "";
  document.getElementById("inv-form").classList.remove("hidden");
}

function prefillInventoryFromRadar(aid) {
  const a = DATA.accounts.find(x => x.id === aid);
  if (!a) return;
  setView("inventory", true);
  openInvForm(null, {
    anuncio_id: a.id,
    qtd_lds: a.qtd_lds,
    servidor: a.srv_norm,
    lds_texto: a.lds_texto,
    custo_compra_brl: a.preco_brl || "",
    custo_mid_brl: a.g2g_mid_fee || 0
  });
}

function openSellForm(id) {
  const it = (DATA.inventory || []).find(x => x.id === id);
  if (!it) return;
  document.getElementById("inv-form").classList.add("hidden");
  document.getElementById("inv-sell-id").value = String(id);
  document.getElementById("inv-sell-title").textContent = it.lds_texto || it.titulo || ("Conta #" + id);
  document.getElementById("inv-sell-plat").value = "PlayerAuctions";
  document.getElementById("inv-sell-fee").value = "18";
  document.getElementById("inv-sell-usd").value = it.preco_pa_usd ?? it.preco_eldorado_usd ?? "";
  document.getElementById("inv-sell-liq").value = "";
  document.getElementById("inv-sell-data").value = new Date().toISOString().slice(0, 10);
  document.getElementById("inv-sell-form").classList.remove("hidden");
}

async function apiInventory(ep, method = "POST", body = null) {
  if (location.protocol === "file:") {
    alert("Abra o painel pelo servidor do notebook (http://192.168.15.49:8080/radar_sw.html) para salvar no banco.");
    return null;
  }
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body != null) opts.body = JSON.stringify(body);
  const resp = await fetch(ep, opts);
  const res = await resp.json();
  if (!resp.ok || !res.ok) throw new Error(res.error || "Erro HTTP");
  if (res.items) DATA.inventory = res.items;
  if (res.summary) DATA.inventory_summary = res.summary;
  renderHeader();
  renderInventory();
  return res;
}

document.getElementById("btn-inv-new").onclick = () => openInvForm(null);
document.getElementById("btn-inv-cancel").onclick = () => document.getElementById("inv-form").classList.add("hidden");
document.getElementById("btn-sell-cancel").onclick = () => document.getElementById("inv-sell-form").classList.add("hidden");
document.getElementById("inv-sell-plat").onchange = e => {
  document.getElementById("inv-sell-fee").value = String(INV_FEES[e.target.value] ?? 10);
};
document.getElementById("btn-inv-reload").onclick = async () => {
  try { await apiInventory("/api/inventory", "GET", null); } catch (e) { alert("Erro ao atualizar: " + e.message); }
};
document.getElementById("btn-inv-save").onclick = async () => {
  const numOrNull = id => { const v = document.getElementById(id).value.trim(); return v ? Number(v) : null; };
  const payload = {
    id: numOrNull("inv-id"),
    anuncio_id: numOrNull("inv-anuncio-id"),
    qtd_lds: numOrNull("inv-qtd"),
    servidor: document.getElementById("inv-srv").value,
    lds_texto: document.getElementById("inv-lds").value.trim(),
    custo_compra_brl: numOrNull("inv-custo") || 0,
    custo_mid_brl: numOrNull("inv-mid") || 0,
    data_compra: document.getElementById("inv-data").value,
    email_dedicado: document.getElementById("inv-email").value.trim(),
    preco_pa_usd: numOrNull("inv-pa"),
    preco_eldorado_usd: numOrNull("inv-eld"),
    preco_g2g_usd: numOrNull("inv-g2g"),
    imgur_url: document.getElementById("inv-imgur").value.trim(),
    notas: document.getElementById("inv-notas").value.trim()
  };
  try {
    await apiInventory("/api/inventory/save", "POST", payload);
    document.getElementById("inv-form").classList.add("hidden");
  } catch (e) { alert("Falha ao salvar: " + e.message); }
};
document.getElementById("btn-sell-confirm").onclick = async () => {
  const vUsd = Number(document.getElementById("inv-sell-usd").value || 0);
  if (!vUsd || vUsd <= 0) { alert("Informe o preço vendido em US$."); return; }
  const liqRaw = document.getElementById("inv-sell-liq").value.trim();
  try {
    await apiInventory("/api/inventory/sell", "POST", {
      id: Number(document.getElementById("inv-sell-id").value),
      plataforma: document.getElementById("inv-sell-plat").value,
      preco_venda_usd: vUsd,
      taxa_pct: Number(document.getElementById("inv-sell-fee").value || 0),
      liquido_brl: liqRaw ? Number(liqRaw) : null,
      data_venda: document.getElementById("inv-sell-data").value
    });
    document.getElementById("inv-sell-form").classList.add("hidden");
  } catch (e) { alert("Falha ao registrar venda: " + e.message); }
};
async function deleteInv(id) {
  if (!confirm("Remover esta conta do Meu Estoque?")) return;
  try { await apiInventory("/api/inventory/delete", "POST", { id }); } catch (e) { alert("Falha ao remover: " + e.message); }
}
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
    fx_rates = sw_db.get_fx_rates(conn)
    floor_overrides = sw_db.get_effective_floor_overrides(conn)
    intl_offers_raw = sw_db.list_intl_offers_history(conn)
    intl_buckets = sw_db._bucket_intl_offers(intl_offers_raw)
    intelligence_v3 = sw_db.compute_v3_intelligence_stats(conn)
    eval_details = market["eval_details"]
    rows = conn.execute("SELECT * FROM anuncios WHERE status IN ('ativo', 'vendido', 'expirado') ORDER BY id DESC").fetchall()

    now_dt = datetime.now()
    import sw_watchlist
    buyer_profile = sw_watchlist.compute_buyer_profile(conn)
    watchlist_items = sw_watchlist.list_watchlist(conn, fx_rates=fx_rates)
    watchlist_ids = [int(w["anuncio_id"]) for w in watchlist_items if w.get("anuncio_id")]
    watchlist_id_set = set(watchlist_ids)

    accounts = []
    urgent_cnt = bargain_cnt = brl_cnt = focus_cnt = added_24h_cnt = roi_hot_cnt = roi_pos_cnt = active_cnt = sold_cnt = expired_cnt = 0
    for row in rows:
        d = dict(row)
        aid = d["id"]
        st_acc = str(d.get("status") or "ativo").lower()
        is_sold = (st_acc == "vendido")
        is_exp = (st_acc == "expirado")
        ev_info = eval_details.get(aid, {})
        is_bargain = bool(ev_info.get("is_bargain"))
        alert = sw_db.evaluate_alert(d, is_bargain=is_bargain)
        foreign = sw_db.row_is_foreign(d)
        is_latam = sw_db.is_latam_or_foreign(d)
        p_now = sw_db.to_num(d.get("preco_vendido_brl") if is_sold else d.get("preco_brl")) or sw_db.to_num(d.get("preco_brl"))
        qtd = d.get("qtd_lds")
        r_por_ld = round(p_now / qtd) if (not foreign and p_now and p_now > 0 and qtd and qtd >= 1) else None
        first_seen = d.get("primeira_vez_visto") or d.get("ultima_vez_visto") or ""
        last_seen = d.get("ultima_vez_visto") or first_seen
        added_dt = sw_db._parse_dt(first_seen)
        last_dt = sw_db._parse_dt(last_seen)
        added_ts = int(added_dt.timestamp() * 1000) if added_dt != datetime.min else 0
        last_seen_ts = int(last_dt.timestamp() * 1000) if last_dt != datetime.min else added_ts
        added_hours_ago = round(max(0.0, (now_dt - added_dt).total_seconds() / 3600.0), 2) if added_dt != datetime.min else None
        last_seen_hours_ago = round(max(0.0, (now_dt - last_dt).total_seconds() / 3600.0), 2) if last_dt != datetime.min else added_hours_ago
        norm_dp = sw_db.normalize_post_date_str(
            d.get("data_post") or "",
            ref_dt=added_dt if added_dt != datetime.min else (last_dt if last_dt != datetime.min else now_dt),
        )
        post_dt = sw_db._parse_dt(norm_dp)
        if post_dt != datetime.min:
            post_hours_ago = round(max(0.0, (now_dt - post_dt).total_seconds() / 3600.0), 2)
            post_ts = int(post_dt.timestamp() * 1000)
            post_date_label = post_dt.strftime("%d/%m %H:%M") if (":" in norm_dp) else post_dt.strftime("%d/%m")
        else:
            post_hours_ago = last_seen_hours_ago
            post_ts = last_seen_ts
            post_date_label = ""

        g2g = (
            sw_db.estimate_resale_margin(d, fx_rates=fx_rates, floor_overrides=floor_overrides, intl_offers=intl_buckets)
            if not (is_sold or is_exp)
            else None
        )
        buyer_match_score = (
            sw_watchlist.score_account_buyer_match(d, g2g, buyer_profile)["score"]
            if not (is_sold or is_exp)
            else None
        )
        if is_sold:
            sold_cnt += 1
        elif is_exp:
            expired_cnt += 1
        else:
            active_cnt += 1
            if alert["urgent"]:
                urgent_cnt += 1
            if is_bargain:
                bargain_cnt += 1
            if not foreign and p_now and p_now > 0:
                brl_cnt += 1
            if qtd is not None and qtd >= 5 and not is_latam:
                focus_cnt += 1
            if added_hours_ago is not None and added_hours_ago <= 24.0 and not is_latam:
                added_24h_cnt += 1
            if g2g and not is_latam and not g2g.get("price_suspect"):
                p_mid = g2g.get("profit_mid")
                r_mid = g2g.get("roi_mid")
                if p_mid is not None and p_mid > 0:
                    roi_pos_cnt += 1
                    if r_mid is not None and r_mid >= 40 and p_mid >= 120:
                        roi_hot_cnt += 1
        accounts.append({
            "id": aid,
            "status": st_acc,
            "vendido_motivo": d.get("vendido_motivo") or "",
            "is_latam": is_latam,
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
            "estagio": (g2g.get("estagio") if g2g else d.get("estagio")) or "Mid",
            "g2g_short": g2g["short"] if g2g else "",
            "g2g_score": g2g["score"] if g2g else "",
            "g2g_usd_mid": g2g.get("realistic_usd") if g2g else None,
            "g2g_cost_total": g2g.get("cost_total_brl") if g2g else None,
            "g2g_mid_fee": g2g.get("mid_fee_brl") if g2g else None,
            "g2g_profit_min": g2g["profit_min"] if g2g else None,
            "g2g_profit_mid": g2g.get("profit_mid") if g2g else None,
            "g2g_profit_max": g2g.get("profit_max") if g2g else None,
            "g2g_roi_min": g2g.get("roi_min") if g2g else None,
            "g2g_roi_mid": g2g.get("roi_mid") if g2g else None,
            "g2g_roi_rank_score": g2g.get("roi_rank_score") if g2g else None,
            "g2g_suspect": bool(g2g.get("price_suspect")) if g2g else False,
            "g2g_confidence_score": g2g.get("confidence_score") if g2g else 0,
            "g2g_confidence_level": g2g.get("confidence_level") if g2g else "baixa",
            "g2g_ld_quality": g2g.get("ld_quality_score") if g2g else None,
            "g2g_comps_count": g2g.get("comps_count") if g2g else 0,
            "g2g_qty_floor_usd": g2g.get("qty_floor_usd") if g2g else None,
            "buyer_match": buyer_match_score,
            "in_watchlist": (aid in watchlist_id_set),
            "swift_base100": g2g.get("swift_base100") if g2g else None,
            "collab_orig_count": g2g.get("collab_orig_count") if g2g else 0,
            "g2g_tip": g2g["discord_txt"].replace("**", "").replace("\n", " • ") if g2g else "",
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
            "data_post": norm_dp or d.get("data_post") or "",
            "post_date_label": post_date_label,
            "post_hours_ago": post_hours_ago,
            "post_ts": post_ts,
            "primeira_vez_visto": first_seen,
            "ultima_vez_visto": last_seen,
            "vezes_visto": int(d.get("vezes_visto") or 1),
            "added_ts": added_ts,
            "last_seen_ts": last_seen_ts,
            "added_hours_ago": added_hours_ago,
            "last_seen_hours_ago": last_seen_hours_ago,
            "link": d.get("link_post") or d.get("album_url") or "",
        })

    return {
        "generated_at": now_dt.strftime("%d/%m/%Y %H:%M"),
        "fx_usd": round(float(fx_rates.get("USD", sw_db.USD_TO_BRL)), 2),
        "intelligence_v3": intelligence_v3,
        "kpis": {
            "total": active_cnt,
            "vendidas": sold_cnt,
            "expiradas": expired_cnt,
            "brl_priced": brl_cnt,
            "urgent": urgent_cnt,
            "bargains": bargain_cnt,
            "focus_5_8": focus_cnt,
            "added_24h": added_24h_cnt,
            "roi_hot": roi_hot_cnt,
            "roi_pos": roi_pos_cnt,
        },
        "ld_table": market["ld_table"],
        "ld_table_latam": market["ld_table_latam"],
        "top_sellers": sw_db.compute_top_sellers(conn, eval_details=eval_details),
        "accounts": accounts,
        "quarantine": sw_db.list_quarentena(conn, limit=30),
        "inventory": sw_db.list_inventory(conn, fx_rates=fx_rates),
        "inventory_summary": sw_db.compute_inventory_summary(conn, fx_rates=fx_rates),
        "inventory_evals": sw_db.list_inventory_evals(conn),
        "watchlist": watchlist_items,
        "watchlist_ids": watchlist_ids,
        "buyer_profile": buyer_profile,
        "market_floors_intl": sw_db.list_market_floors(conn),
        "market_floors_meta": {
            "last_run": sw_db.get_meta(conn, "market_floors_last_run"),
            "last_error": sw_db.get_meta(conn, "market_floors_last_error"),
            "pa_last_run": sw_db.get_meta(conn, "pa_floors_last_run"),
            "ld_meta_last_run": sw_db.get_meta(conn, "ld_meta_last_run"),
            "floor_sources": sw_db.get_effective_floor_sources(conn),
        },
        "ld_market_value": sw_db.list_ld_market_values(conn),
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
