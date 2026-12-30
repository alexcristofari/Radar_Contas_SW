/** Visão 1: Oportunidades (Tela inicial — ordenada por Mais Recentes, tabela enxuta de 5 colunas). */
import { esc, fmtBRL, fmtUSD, relHours, safeUrl, shortOrigin, wppLink } from "../api.js";
import { ico } from "../icons.js";

const PRESETS = [
  { id: "recent", lbl: "Mais Recentes" },
  { id: "roi", lbl: "Melhor ROI" },
  { id: "focus", lbl: "Foco 5–8+" },
  { id: "targets", lbl: "Alvos ≤ R$ 1.000" },
];

const WINDOWS = [
  { v: "all", lbl: "Todas" },
  { v: "1", lbl: "1h" },
  { v: "3", lbl: "3h" },
  { v: "6", lbl: "6h" },
  { v: "24", lbl: "24h" },
  { v: "48", lbl: "48h" },
];

const PRICE_BANDS = [
  { id: "", lbl: "Todas as faixas" },
  { id: "lt250", lbl: "Abaixo de R$ 250" },
  { id: "250_500", lbl: "R$ 250 – 500" },
  { id: "500_1000", lbl: "R$ 500 – 1.000" },
  { id: "gt1000", lbl: "Acima de R$ 1.000" },
];

function matchesPriceBand(a, band) {
  if (!band) return true;
  if (a.preco_brl == null || a.preco_brl <= 0) return false;
  if (band === "lt250") return a.preco_brl < 250;
  if (band === "250_500") return a.preco_brl >= 250 && a.preco_brl <= 500;
  if (band === "500_1000") return a.preco_brl > 500 && a.preco_brl <= 1000;
  if (band === "gt1000") return a.preco_brl > 1000;
  return true;
}

export function createOppState() {
  return {
    preset: "recent",
    sort: "recent",
    rmode: "seen",
    window: "all",
    priceBand: "",
    srv: "",
    lds: "",
    orig: "",
    roi40: false,
    profit250: false,
    lucifer: false,
    below: false,
    onlyGlobalEu: false,
    onlyHighConf: false,
    showLatam: false,
    popoverOpen: false,
  };
}

function applyPreset(st, preset) {
  st.preset = preset;
  if (preset === "recent") st.sort = "recent";
  else if (preset === "roi") {
    st.sort = "roi_combo";
    if (st.window === "all") st.window = "48";
  }
  else if (preset === "focus") st.sort = "prio";
  else if (preset === "targets") st.sort = "prio";
}

function filterAccounts(accounts, st, searchQuery) {
  const q = (searchQuery || "").trim().toLowerCase();
  return (accounts || []).filter(a => {
    if ((a.status || "ativo") !== "ativo") return false;
    if (!st.showLatam && st.orig !== "LATAM" && a.is_latam) return false;

    if (st.preset === "roi" && (a.foreign || a.g2g_suspect || a.g2g_profit_mid == null || a.g2g_profit_mid <= 0)) return false;
    if (st.preset === "focus" && (a.qtd_lds ?? -1) < 5) return false;
    if (st.preset === "targets" && (!a.urgent || a.preco_brl == null || a.preco_brl > 1000)) return false;

    if (st.window !== "all") {
      const lim = Number(st.window);
      const hrs = st.rmode === "seen" ? a.last_seen_hours_ago : a.added_hours_ago;
      if (hrs == null || hrs > lim) return false;
    }

    if (st.srv && a.srv_norm !== st.srv) return false;
    if (st.onlyGlobalEu && a.srv_norm !== "Global" && a.srv_norm !== "Europa") return false;
    if (st.onlyHighConf && a.g2g_confidence_level !== "alta") return false;
    if (st.orig && !(a.origens || "").toLowerCase().includes(st.orig.toLowerCase())) return false;
    if (st.lds) {
      if (st.lds === "5+") { if ((a.qtd_lds ?? -1) < 5) return false; }
      else if (st.lds === "8+") { if ((a.qtd_lds ?? -1) < 8) return false; }
      else if (a.qtd_lds !== Number(st.lds)) return false;
    }

    if (st.roi40 && (a.foreign || a.g2g_suspect || a.g2g_roi_mid == null || a.g2g_roi_mid < 40 || (a.g2g_profit_mid ?? 0) < 120)) return false;
    if (st.profit250 && (a.foreign || a.g2g_suspect || (a.g2g_profit_mid ?? 0) < 250)) return false;
    if (st.lucifer && !a.tem_lucifer) return false;
    if (st.below && (a.pct_vs_p50 == null || a.pct_vs_p50 >= 0)) return false;

    if (q) {
      const hay = `${a.lds_texto} ${a.lds_canon} ${a.vendedores} ${a.origens} ${a.pvp_extras} ${a.runas_speed} ${a.servidor}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function sortAccounts(list, st) {
  const numOrInf = (v, desc = false) => (v == null ? (desc ? -1e12 : 1e12) : v);
  const roiOk = a => !a.foreign && !a.g2g_suspect;
  const isFresh = a => (a.last_seen_hours_ago != null && a.last_seen_hours_ago <= 48);
  return list.slice().sort((a, b) => {
    if (st.sort === "recent") {
      if (st.rmode === "seen") return (b.last_seen_ts - a.last_seen_ts) || (b.id - a.id);
      return (b.added_ts - a.added_ts) || (b.id - a.id);
    }
    if (st.sort === "roi_combo") {
      const va = roiOk(a) && a.g2g_roi_rank_score != null;
      const vb = roiOk(b) && b.g2g_roi_rank_score != null;
      if (va !== vb) return va ? -1 : 1;
      const fa = isFresh(a);
      const fb = isFresh(b);
      if (fa !== fb) return fa ? -1 : 1;
      return numOrInf(b.g2g_roi_rank_score, true) - numOrInf(a.g2g_roi_rank_score, true);
    }
    if (st.sort === "roi_desc") {
      const va = roiOk(a) && a.g2g_roi_mid != null;
      const vb = roiOk(b) && b.g2g_roi_mid != null;
      if (va !== vb) return va ? -1 : 1;
      const fa = isFresh(a);
      const fb = isFresh(b);
      if (fa !== fb) return fa ? -1 : 1;
      return numOrInf(b.g2g_roi_mid, true) - numOrInf(a.g2g_roi_mid, true);
    }
    if (st.sort === "profit_desc") {
      const fa = isFresh(a);
      const fb = isFresh(b);
      if (fa !== fb) return fa ? -1 : 1;
      return numOrInf(b.g2g_profit_mid, true) - numOrInf(a.g2g_profit_mid, true);
    }
    if (st.sort === "buyer_match") {
      return (numOrInf(b.buyer_match, true) - numOrInf(a.buyer_match, true)) || (numOrInf(b.g2g_profit_mid, true) - numOrInf(a.g2g_profit_mid, true));
    }
    if (st.sort === "price_asc") {
      return (a.foreign - b.foreign) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
    }
    return a.rank - b.rank || numOrInf(a.pct_vs_p50) - numOrInf(b.pct_vs_p50) || numOrInf(a.preco_brl) - numOrInf(b.preco_brl);
  });
}

function renderStatusTags(a) {
  const tags = [];
  const ldLbl = a.qtd_lds != null ? `${a.qtd_lds} LD${a.qtd_lds === 1 ? "" : "s"}` : "LDs";
  tags.push(`<span class="tag ${a.tem_lucifer ? "tag-gold" : ""}">${ldLbl}${a.tier_max ? " • " + esc(a.tier_max) : ""}</span>`);
  tags.push(`<span class="tag">${esc(a.srv_norm)}</span>`);
  if (a.alert_tier === "jackpot") tags.push('<span class="tag tag-gold">Jackpot</span>');
  else if (a.alert_tier === "focus_5_8") tags.push('<span class="tag tag-accent">Foco 5–8+</span>');
  else if (a.alert_tier === "duo_premium") tags.push('<span class="tag tag-accent">Duo Lúcifer</span>');
  else if (a.urgent) tags.push('<span class="tag tag-profit">Alvo</span>');
  if (a.swift_max && a.swift_max >= 225) tags.push(`<span class="tag tag-info">Swift ${a.swift_max}</span>`);
  if (a.added_hours_ago != null && a.added_hours_ago <= 6) tags.push('<span class="tag tag-profit">Nova</span>');
  else if (a.last_seen_hours_ago != null && a.last_seen_hours_ago >= 48) {
    const daysOld = Math.max(2, Math.round(a.last_seen_hours_ago / 24));
    tags.push(`<span class="tag ${a.last_seen_hours_ago >= 96 ? "tag-danger" : ""}">Antiga (${daysOld}d)</span>`);
  }
  if (a.buyer_match != null && a.buyer_match >= 75) tags.push(`<span class="tag tag-profit">DNA ${a.buyer_match}%</span>`);
  if (a.is_latam) tags.push('<span class="tag">LATAM</span>');
  return tags.join("");
}

function renderRoiCell(a) {
  if (a.foreign) return `<span class="muted">${esc(a.obs_preco || "USD/Gringo")}</span>`;
  if (a.g2g_suspect) return `<span class="roi-main roi-warn">Conferir preço</span><div class="price-sub">Valor fora da faixa</div>`;
  if (a.g2g_profit_mid == null) return `<span class="muted">${esc(a.g2g_short || a.vs_mercado || "—")}</span>`;
  const cls = a.g2g_profit_mid >= 250 && (a.g2g_roi_mid ?? 0) >= 40 ? "roi-pos" : a.g2g_profit_mid >= 80 ? "roi-mid" : "muted";
  const sign = a.g2g_profit_mid >= 0 ? "+" : "";
  const confLvl = a.g2g_confidence_level || "baixa";
  const confScore = a.g2g_confidence_score ?? 0;
  const confBadge = confLvl === "alta"
    ? `<span class="tag tag-profit" style="font-size:10px;padding:1px 6px">Alta ${confScore}%</span>`
    : confLvl === "media"
    ? `<span class="tag tag-gold" style="font-size:10px;padding:1px 6px">Média ${confScore}%</span>`
    : `<span class="tag" style="font-size:10px;padding:1px 6px">Baixa</span>`;
  return `
    <div class="roi-main num ${cls}">${sign}${fmtBRL(a.g2g_profit_mid)} <span style="font-weight:500">(${a.g2g_roi_mid ?? 0}%)</span> ${confBadge}</div>
    <div class="price-sub num">${a.g2g_usd_mid ? `Est. ${fmtUSD(a.g2g_usd_mid)} Eldorado (líq. Nubank)` : ""}${a.g2g_comps_count ? ` • ${a.g2g_comps_count} comps` : ""}${a.pct_vs_p50 != null ? ` • ${a.pct_vs_p50 > 0 ? "+" : ""}${Math.round(a.pct_vs_p50)}% P50` : ""}</div>
  `;
}

export function renderOpportunities(root, payload, st, searchQuery, handlers) {
  const k = payload.kpis || {};
  const inv = payload.inventory_summary || {};
  const activeBR = (payload.accounts || []).filter(a => (a.status || "ativo") === "ativo" && !a.is_latam);
  const news6h = activeBR.filter(a => a.added_hours_ago != null && a.added_hours_ago <= 6).length;

  const baseFiltered = filterAccounts(payload.accounts, st, searchQuery);
  const bandCounts = {};
  for (const b of PRICE_BANDS) {
    bandCounts[b.id] = b.id ? baseFiltered.filter(a => matchesPriceBand(a, b.id)).length : baseFiltered.length;
  }
  const filtered = sortAccounts(baseFiltered.filter(a => matchesPriceBand(a, st.priceBand)), st);
  const advCount = [st.srv, st.lds, st.orig, st.roi40, st.profit250, st.lucifer, st.below, st.showLatam].filter(Boolean).length;

  root.innerHTML = `
    <div class="view-head">
      <div>
        <h1 class="view-title">Oportunidades</h1>
        <p class="view-sub">${filtered.length} conta(s) exibida(s) • Clique na linha para abrir histórico, simulador e gerador de anúncio</p>
      </div>
      <div class="toolbar-group">
        <select id="opp-sort" class="pill" style="border-radius:8px;padding:0 10px" aria-label="Ordenação">
          <option value="recent" ${st.sort === "recent" ? "selected" : ""}>Ordem: Mais Recentes</option>
          <option value="roi_combo" ${st.sort === "roi_combo" ? "selected" : ""}>Ordem: Melhor ROI + Lucro</option>
          <option value="buyer_match" ${st.sort === "buyer_match" ? "selected" : ""}>Ordem: Match com Meu Perfil (DNA)</option>
          <option value="roi_desc" ${st.sort === "roi_desc" ? "selected" : ""}>Ordem: Maior ROI (%)</option>
          <option value="profit_desc" ${st.sort === "profit_desc" ? "selected" : ""}>Ordem: Maior Lucro Est.</option>
          <option value="prio" ${st.sort === "prio" ? "selected" : ""}>Ordem: Prioridade</option>
          <option value="price_asc" ${st.sort === "price_asc" ? "selected" : ""}>Ordem: Menor Preço</option>
        </select>
      </div>
    </div>

    <div class="stat-strip">
      <div class="stat-card">
        <div class="stat-label">Descobertas recentes (6h / 24h)</div>
        <div class="stat-value" style="color:var(--sem-profit)">${news6h} <span class="muted" style="font-size:13px;font-weight:500">/ ${k.added_24h ?? 0} em 24h</span></div>
        <div class="stat-note">${k.total ?? 0} ativas monitoradas (&le; 7d)</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Alvos no Orçamento (&le; R$ 1.000)</div>
        <div class="stat-value" style="color:var(--sem-gold)">${k.urgent ?? 0} <span class="muted" style="font-size:13px;font-weight:500">• ${k.roi_hot ?? 0} ROI &ge; 40%</span></div>
        <div class="stat-note">${k.focus_5_8 ?? 0} contas no foco 5–8+ LDs</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Meu Estoque Ativo</div>
        <div class="stat-value">${inv.em_estoque ?? 0} <span class="muted" style="font-size:13px;font-weight:500">conta(s)</span></div>
        <div class="stat-note">Capital investido: ${fmtBRL(inv.investido_estoque_brl || 0)}</div>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group">
        ${PRESETS.map(p => `<button class="pill preset ${st.preset === p.id ? "active" : ""}" data-preset="${p.id}" type="button">${esc(p.lbl)}</button>`).join("")}
        <span class="sep-v"></span>
        ${WINDOWS.map(w => `<button class="pill ${st.window === w.v ? "active" : ""}" data-win="${w.v}" type="button">${esc(w.lbl)}</button>`).join("")}
      </div>
      <div class="toolbar-group">
        <button class="pill ${st.onlyGlobalEu ? "active" : ""}" id="btn-only-ge" type="button">Só Global/EU</button>
        <button class="pill ${st.onlyHighConf ? "active" : ""}" id="btn-only-conf" type="button">Alta Confiança</button>
        <button class="pill ${st.rmode === "seen" ? "active" : ""}" data-rmode="seen" type="button">Recentes + Reposts</button>
        <button class="pill ${st.rmode === "added" ? "active" : ""}" data-rmode="added" type="button">Só Inéditas</button>
        <button class="btn btn-sm ${advCount ? "btn-primary" : ""}" id="btn-adv-filters" type="button">${ico("sliders", 14)} Filtros${advCount ? ` (${advCount})` : ""}</button>
      </div>

      <div class="filter-popover ${st.popoverOpen ? "" : "hidden"}" id="opp-popover">
        <div class="popover-grid">
          <div class="field">
            <label>Servidor</label>
            <select id="pf-srv">
              <option value="">Todos</option>
              <option value="Global" ${st.srv === "Global" ? "selected" : ""}>Global</option>
              <option value="Europa" ${st.srv === "Europa" ? "selected" : ""}>Europa</option>
              <option value="Ásia" ${st.srv === "Ásia" ? "selected" : ""}>Ásia</option>
            </select>
          </div>
          <div class="field">
            <label>Qtd LDs</label>
            <select id="pf-lds">
              <option value="">Todas</option>
              <option value="5+" ${st.lds === "5+" ? "selected" : ""}>5+ LDs</option>
              <option value="2" ${st.lds === "2" ? "selected" : ""}>2 LDs (Lúcifer)</option>
              <option value="3" ${st.lds === "3" ? "selected" : ""}>3 LDs</option>
              <option value="4" ${st.lds === "4" ? "selected" : ""}>4 LDs</option>
              <option value="5" ${st.lds === "5" ? "selected" : ""}>5 LDs</option>
              <option value="6" ${st.lds === "6" ? "selected" : ""}>6 LDs</option>
              <option value="7" ${st.lds === "7" ? "selected" : ""}>7 LDs</option>
              <option value="8+" ${st.lds === "8+" ? "selected" : ""}>8+ LDs</option>
            </select>
          </div>
          <div class="field" style="grid-column:span 2">
            <label>Origem</label>
            <select id="pf-orig">
              <option value="">Todas (BR padrão)</option>
              <option value="WhatsApp" ${st.orig === "WhatsApp" ? "selected" : ""}>WhatsApp</option>
              <option value="Facebook" ${st.orig === "Facebook" ? "selected" : ""}>Facebook</option>
              <option value="LATAM" ${st.orig === "LATAM" ? "selected" : ""}>Facebook LATAM</option>
            </select>
          </div>
        </div>
        <div class="popover-toggles">
          <button class="pill ${st.roi40 ? "active" : ""}" data-pt="roi40" type="button">ROI &ge; 40%</button>
          <button class="pill ${st.profit250 ? "active" : ""}" data-pt="profit250" type="button">Lucro &ge; R$ 250</button>
          <button class="pill ${st.lucifer ? "active" : ""}" data-pt="lucifer" type="button">Com Lúcifer</button>
          <button class="pill ${st.below ? "active" : ""}" data-pt="below" type="button">Abaixo P50</button>
          <button class="pill ${st.showLatam ? "active" : ""}" data-pt="showLatam" type="button">Mostrar LATAM/Gringo</button>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <button class="btn btn-sm" id="btn-pf-reset" type="button">Limpar tudo</button>
          <button class="btn btn-sm btn-primary" id="btn-pf-close" type="button">Aplicar</button>
        </div>
      </div>
    </div>

    <div class="price-band-bar" id="opp-price-bands" role="group" aria-label="Faixas de preço">
      <span class="price-band-label">Faixa de preço:</span>
      ${PRICE_BANDS.map(b => `
        <button class="pill band-pill ${st.priceBand === b.id ? "active" : ""}" data-pband="${b.id}" type="button">
          ${esc(b.lbl)} <span class="band-count">${bandCounts[b.id] ?? 0}</span>
        </button>
      `).join("")}
    </div>

    <div class="surface-panel">
      <div class="table-scroll">
        <table class="data-table opp-table">
          <thead>
            <tr>
              <th class="col-star" title="Em Análise">${ico("star", 13)}</th>
              <th class="col-ld">Conta &amp; LDs</th>
              <th class="num col-price">Preço BR</th>
              <th class="col-roi">Lucro &amp; ROI Est.</th>
              <th class="hide-sm col-source">Quando &amp; Fonte</th>
              <th class="num hide-mobile-act col-act">Ação</th>
            </tr>
          </thead>
          <tbody>
            ${filtered.length ? filtered.map(a => {
              const zap = wppLink(a);
              const link = safeUrl(a.link);
              const hrs = st.rmode === "seen" ? a.last_seen_hours_ago : a.added_hours_ago;
              const priceMain = a.foreign ? esc(a.obs_preco || "USD/Gringo") : fmtBRL(a.preco_brl);
              const priceSub = !a.foreign && a.r_por_ld != null ? `${fmtBRL(a.r_por_ld)}/LD` : (a.obs_preco && !a.is_latam ? esc(a.obs_preco) : "");
              const srcLine = `${shortOrigin(a.origens || "—")}${a.vendedores ? ` • ${String(a.vendedores).slice(0, 22)}` : ""}`;
              const isWatch = Boolean(a.in_watchlist);
              return `
                <tr class="clickable" data-aid="${a.id}">
                  <td class="col-star" onclick="event.stopPropagation()">
                    <button class="star-btn ${isWatch ? "active" : ""}" data-star-aid="${a.id}" type="button" title="${isWatch ? "Remover de Em Análise" : "Marcar em Em Análise"}" aria-label="${isWatch ? "Remover de Em Análise" : "Marcar em Em Análise"}">${ico(isWatch ? "starFill" : "star", 15)}</button>
                  </td>
                  <td class="col-ld">
                    <div class="meta-row">${renderStatusTags(a)}</div>
                    <div class="ld-line">${esc(a.lds_texto || "—")}</div>
                  </td>
                  <td class="num col-price">
                    <div class="price-main">${priceMain}</div>
                    ${priceSub ? `<div class="price-sub">${priceSub}</div>` : ""}
                  </td>
                  <td class="col-roi">${renderRoiCell(a)}</td>
                  <td class="hide-sm col-source">
                    <div class="src-time" title="Visto ${esc(relHours(hrs))}${a.post_date_label ? ` • Post ${esc(a.post_date_label)}` : ""}">Visto ${relHours(hrs)}${st.rmode === "seen" && a.vezes_visto > 1 ? ` <span class="muted">(${a.vezes_visto}×)</span>` : ""}${a.post_date_label ? ` <span class="muted" style="font-size:11px;font-weight:400">&bull; Post ${esc(a.post_date_label)}</span>` : ""}</div>
                    <div class="price-sub" title="${esc(srcLine)}">${esc(srcLine)}</div>
                  </td>
                  <td class="num hide-mobile-act col-act">
                    <div class="row-actions" onclick="event.stopPropagation()">
                      ${zap ? `<a class="btn btn-sm btn-profit" href="${esc(zap)}" target="_blank" rel="noopener">${ico("message", 13)} Zap</a>` : ""}
                      ${!zap && link ? `<a class="btn btn-sm" href="${esc(link)}" target="_blank" rel="noopener">${ico("external", 13)} Abrir</a>` : ""}
                      ${zap && link ? `<a class="btn btn-icon btn-sm" href="${esc(link)}" target="_blank" rel="noopener" title="Abrir post">${ico("external", 13)}</a>` : ""}
                    </div>
                  </td>
                </tr>
              `;
            }).join("") : `<tr><td colspan="6"><div class="empty-state">Nenhuma conta encontrada nessa janela/filtro. Tente ampliar o período ou limpar filtros avançados.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;

  root.querySelectorAll("tr[data-aid]").forEach(tr => {
    tr.onclick = () => handlers.onOpenAccount(Number(tr.dataset.aid));
  });
  root.querySelectorAll("td.col-star").forEach(td => {
    td.onclick = e => {
      e.stopPropagation();
      const btn = td.querySelector("[data-star-aid]");
      if (btn && handlers.onToggleWatchlist) handlers.onToggleWatchlist(Number(btn.dataset.starAid));
    };
  });
  root.querySelectorAll("[data-preset]").forEach(b => {
    b.onclick = () => { applyPreset(st, b.dataset.preset); handlers.rerender(); };
  });
  root.querySelectorAll("[data-win]").forEach(b => {
    b.onclick = () => { st.window = b.dataset.win; handlers.rerender(); };
  });
  root.querySelectorAll("[data-pband]").forEach(b => {
    b.onclick = () => {
      const next = b.dataset.pband;
      st.priceBand = next && st.priceBand === next ? "" : next;
      handlers.rerender();
    };
  });
  root.querySelectorAll("[data-rmode]").forEach(b => {
    b.onclick = () => { st.rmode = b.dataset.rmode; handlers.rerender(); };
  });
  const btnOnlyGe = document.getElementById("btn-only-ge");
  if (btnOnlyGe) btnOnlyGe.onclick = () => { st.onlyGlobalEu = !st.onlyGlobalEu; handlers.rerender(); };
  const btnOnlyConf = document.getElementById("btn-only-conf");
  if (btnOnlyConf) btnOnlyConf.onclick = () => { st.onlyHighConf = !st.onlyHighConf; handlers.rerender(); };
  const sortSel = document.getElementById("opp-sort");
  if (sortSel) sortSel.onchange = e => { st.sort = e.target.value; handlers.rerender(); };

  const advBtn = document.getElementById("btn-adv-filters");
  if (advBtn) advBtn.onclick = e => { e.stopPropagation(); st.popoverOpen = !st.popoverOpen; handlers.rerender(); };
  const closePf = document.getElementById("btn-pf-close");
  if (closePf) closePf.onclick = () => { st.popoverOpen = false; handlers.rerender(); };
  const resetPf = document.getElementById("btn-pf-reset");
  if (resetPf) resetPf.onclick = () => { Object.assign(st, createOppState()); handlers.rerender(); };

  const srvSel = document.getElementById("pf-srv");
  if (srvSel) srvSel.onchange = e => { st.srv = e.target.value; handlers.rerender(); };
  const ldsSel = document.getElementById("pf-lds");
  if (ldsSel) ldsSel.onchange = e => { st.lds = e.target.value; handlers.rerender(); };
  const origSel = document.getElementById("pf-orig");
  if (origSel) origSel.onchange = e => { st.orig = e.target.value; handlers.rerender(); };

  root.querySelectorAll("[data-pt]").forEach(b => {
    b.onclick = () => { st[b.dataset.pt] = !st[b.dataset.pt]; handlers.rerender(); };
  });
}
