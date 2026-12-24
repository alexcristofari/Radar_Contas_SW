/** Visão 3: Inteligência de Mercado (Base por LD + Pisos Ao Vivo & Meta LD + Top Fornecedores + Vendidas). */
import { apiJson, esc, fmtBRL, fmtUSD, relHours, safeUrl, shortOrigin, showToast, wppPartnerLink } from "../api.js";
import { ico } from "../icons.js";

function renderComparativeChart(rows) {
  const valid = (rows || []).filter(r => r.ld_sort >= 3 && r.ld_sort <= 9 && (r.p50 || r.g2g_net_brl));
  if (!valid.length) return "";
  const maxV = Math.max(500, ...valid.flatMap(r => [r.p50 || 0, r.g2g_net_brl || 0, r.vendidas_p50 || 0]));
  const w = 760;
  const h = 185;
  const groupW = Math.floor((w - 70) / valid.length);
  const bw = Math.min(18, Math.floor((groupW - 14) / 3));

  return `
    <div class="chart-wrap">
      <div class="chart-legend">
        <span><span class="legend-dot" style="background:#97798E"></span>Mediana BR (P50)</span>
        <span><span class="legend-dot" style="background:#F5B942"></span>Líquido Est. G2G (Piso)</span>
        <span><span class="legend-dot" style="background:#34D399"></span>Vendidas (P50)</span>
      </div>
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:200px;display:block">
        ${valid.map((r, i) => {
          const x0 = 42 + i * groupW;
          const items = [
            { v: r.p50 || 0, c: "#97798E" },
            { v: r.g2g_net_brl || 0, c: "#F5B942" },
            { v: r.vendidas_p50 || 0, c: "#34D399" },
          ];
          const bars = items.map((it, j) => {
            if (!it.v) return "";
            const bh = Math.max(4, Math.round((it.v / maxV) * 125));
            const x = x0 + j * (bw + 3);
            const y = 148 - bh;
            return `<rect x="${x}" y="${y}" width="${bw}" height="${bh}" rx="3" fill="${it.c}"/>`;
          }).join("");
          return `${bars}<text x="${x0 + bw * 1.5}" y="168" text-anchor="middle" fill="#C9AFC0" font-size="11">${esc(r.ld_label)} LDs</text>`;
        }).join("")}
      </svg>
    </div>
  `;
}

export function renderMarketView(root, payload, marketState, handlers) {
  const srvs = ["Global", "Todos", "Europa", "Ásia"].filter(s => (payload.ld_table || []).some(r => r.servidor === s));
  srvs.push("LATAM / Gringo");
  if (!srvs.includes(marketState.srvTab) && srvs.length) marketState.srvTab = srvs[0];

  const isLatam = marketState.srvTab === "LATAM / Gringo";
  const ldRows = isLatam ? (payload.ld_table_latam || []) : (payload.ld_table || []).filter(r => r.servidor === marketState.srvTab);
  const soldList = (payload.accounts || []).filter(a => a.status === "vendido");
  const expList = (payload.accounts || []).filter(a => a.status === "expirado");
  const sellers = payload.top_sellers || [];

  const k = payload.kpis || {};

  root.innerHTML = `
    <div class="view-head">
      <div>
        <h1 class="view-title">Inteligência de Mercado</h1>
        <p class="view-sub">Referência BR vs piso internacional G2G/Eldorado, fornecedores e histórico</p>
      </div>
      <div class="toolbar-group">
        <button class="pill preset ${marketState.subTab === "ld" ? "active" : ""}" data-msub="ld" type="button">Base por LD</button>
        <button class="pill preset ${marketState.subTab === "floors" ? "active" : ""}" data-msub="floors" type="button">Pisos &amp; Meta LD</button>
        <button class="pill preset ${marketState.subTab === "sellers" ? "active" : ""}" data-msub="sellers" type="button">Top Fornecedores (${sellers.length})</button>
        <button class="pill preset ${marketState.subTab === "sold" ? "active" : ""}" data-msub="sold" type="button">Vendidas (${k.vendidas ?? soldList.length})</button>
        ${(k.expiradas ?? expList.length) > 0 ? `<button class="pill preset ${marketState.subTab === "expired" ? "active" : ""}" data-msub="expired" type="button">Expiradas &gt;7d (${k.expiradas ?? expList.length})</button>` : ""}
      </div>
    </div>

    ${marketState.subTab === "ld" ? `
      <div class="toolbar">
        <div class="toolbar-group">
          ${srvs.map(s => `<button class="pill ${marketState.srvTab === s ? "active" : ""}" data-msrv="${esc(s)}" type="button">${esc(s)}</button>`).join("")}
        </div>
        <span class="muted" style="font-size:12px">Clique em uma linha para filtrar Oportunidades</span>
      </div>
      ${renderComparativeChart(ldRows)}
      <div class="surface-panel">
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Qtd LDs</th><th class="num">Amostras</th><th class="num">P25 (Barato)</th>
                <th class="num">Mediana (P50)</th><th class="num hide-sm">Média Limpa</th>
                <th class="num">Piso G2G (US$)</th><th class="num">Vendidas (P50)</th><th class="num hide-sm">R$/LD (P50)</th>
              </tr>
            </thead>
            <tbody>
              ${ldRows.length ? ldRows.map(r => `
                <tr class="clickable" data-ld="${esc(r.ld_label)}">
                  <td><strong>${esc(r.ld_label)} ${r.ld_label === "1" ? "LD" : "LDs"}</strong></td>
                  <td class="num">${r.amostras}</td>
                  <td class="num" style="color:var(--sem-profit)">${r.p25 != null ? fmtBRL(r.p25) : "—"}</td>
                  <td class="num"><strong>${r.p50 != null ? fmtBRL(r.p50) : "—"}</strong></td>
                  <td class="num hide-sm muted">${r.media != null ? fmtBRL(r.media) : "—"}</td>
                  <td class="num" style="color:var(--sem-gold)">${esc(r.g2g_usd || "—")}${r.g2g_net_brl ? `<div class="price-sub">${fmtBRL(r.g2g_net_brl)} líq.${r.floor_source && r.floor_source !== "Tabela base" ? ` • ${esc(r.floor_source)}` : ""}</div>` : ""}</td>
                  <td class="num" style="color:var(--sem-profit)">${r.vendidas_n ? `${fmtBRL(r.vendidas_p50)} <span class="muted">(${r.vendidas_n})</span>` : "—"}</td>
                  <td class="num hide-sm muted">${r.r_por_ld_p50 != null ? `${fmtBRL(r.r_por_ld_p50)}/LD` : "—"}</td>
                </tr>`).join("") : `<tr><td colspan="8"><div class="empty-state">Sem amostras suficientes para este recorte.</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    ` : marketState.subTab === "floors" ? renderFloorsAndMetaTab(payload, marketState) : marketState.subTab === "sellers" ? renderTopSellers(sellers) : renderArchiveList(marketState.subTab === "sold" ? soldList : expList, marketState.subTab)}
  `;

  root.querySelectorAll("[data-msub]").forEach(b => { b.onclick = () => { marketState.subTab = b.dataset.msub; handlers.rerender(); }; });
  root.querySelectorAll("[data-msrv]").forEach(b => { b.onclick = () => { marketState.srvTab = b.dataset.msrv; handlers.rerender(); }; });
  if (marketState.subTab === "floors") {
    bindFloorsAndMetaEvents(root, marketState, handlers);
  }

  root.querySelectorAll("tr[data-ld]").forEach(tr => {
    tr.onclick = () => {
      const n = tr.dataset.ld === "10+" ? 10 : parseInt(tr.dataset.ld, 10);
      handlers.onFilterOppFromMarket(n >= 8 ? "8+" : String(n), isLatam ? "LATAM" : marketState.srvTab);
    };
  });
  root.querySelectorAll("tr[data-seller]").forEach(tr => {
    tr.onclick = () => handlers.onFilterVendor(tr.dataset.seller);
  });
  root.querySelectorAll("[data-seller-btn]").forEach(b => {
    b.onclick = e => { e.stopPropagation(); handlers.onFilterVendor(b.dataset.sellerBtn); };
  });
  root.querySelectorAll("tr[data-aid]").forEach(tr => {
    tr.onclick = () => handlers.onOpenAccount(Number(tr.dataset.aid));
  });
  root.querySelectorAll("[data-act-sold]").forEach(b => {
    b.onclick = async e => {
      e.stopPropagation();
      try {
        await apiJson("/api/mark-sold", "POST", { id: Number(b.dataset.actSold), motivo: "manual" });
        showToast("Promovida para Vendidas!");
        await handlers.refresh();
      } catch (err) { showToast(err.message, true); }
    };
  });
  root.querySelectorAll("[data-act-reopen]").forEach(b => {
    b.onclick = async e => {
      e.stopPropagation();
      try {
        await apiJson("/api/reopen", "POST", { id: Number(b.dataset.actReopen) });
        showToast("Reaberta para ativas!");
        await handlers.refresh();
      } catch (err) { showToast(err.message, true); }
    };
  });
}

function renderTopSellers(sellers) {
  return `
    <div class="surface-panel">
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>Vendedor &amp; Origem</th>
              <th class="num">Contas (5+ / Lúci)</th>
              <th class="num">vs. P50 Médio</th>
              <th class="num hide-sm">Menor Preço</th>
              <th class="hide-sm">Última Vez</th>
              <th class="num">Parceria</th>
            </tr>
          </thead>
          <tbody>
            ${sellers.length ? sellers.map(s => {
              const zap = wppPartnerLink(s.vendedor);
              const avgPct = s.avg_pct_vs_p50;
              const pctCls = avgPct != null && avgPct < 0 ? "roi-pos" : avgPct != null && avgPct <= 15 ? "roi-mid" : "muted";
              const pctStr = avgPct != null ? `${avgPct > 0 ? "+" : ""}${avgPct}%` : "—";
              return `
                <tr class="clickable" data-seller="${esc(s.vendedor)}">
                  <td>
                    <div style="font-weight:600">${esc(s.vendedor)}</div>
                    <div class="price-sub">${esc(shortOrigin(s.origens || "—"))}</div>
                  </td>
                  <td class="num">
                    <strong>${s.total_contas}</strong> <span class="muted">(${s.ativas} ativas)</span>
                    <div class="price-sub">${s.qtd_5plus || 0}× 5+ LD &bull; ${s.qtd_lucifer || 0}× Lúcifer</div>
                  </td>
                  <td class="num">
                    <div class="roi-main ${pctCls}">${pctStr}</div>
                    <div class="price-sub">${s.abaixo_p50 || 0} abaixo P50</div>
                  </td>
                  <td class="num hide-sm">${s.min_preco_brl != null ? fmtBRL(s.min_preco_brl) : "—"}</td>
                  <td class="hide-sm muted">${esc(s.ultima_vez || "—")}</td>
                  <td class="num" onclick="event.stopPropagation()">
                    ${zap ? `<a class="btn btn-sm btn-profit" href="${esc(zap)}" target="_blank" rel="noopener">${ico("message", 13)} Parceria Zap</a>` : `<button class="btn btn-sm" data-seller-btn="${esc(s.vendedor)}" type="button">Ver contas</button>`}
                  </td>
                </tr>
              `;
            }).join("") : `<tr><td colspan="6"><div class="empty-state">Coletando histórico suficiente para ranquear fornecedores.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderArchiveList(rows, kind) {
  const isSold = kind === "sold";
  return `
    <div class="surface-panel">
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>Status / Motivo</th><th>Conta &amp; LDs</th><th class="num">Preço</th><th class="hide-sm">Vendedor / Origem</th><th class="num">Ação</th></tr>
          </thead>
          <tbody>
            ${rows.length ? rows.map(a => {
              const motivoLow = String(a.vendido_motivo || "").toLowerCase();
              const isAutoSemRepost = isSold && (motivoLow.startsWith("sem_repost_") || motivoLow.startsWith("expirado_"));
              const badgeCls = isAutoSemRepost ? "tag-info" : (isSold ? "tag-profit" : "");
              const badgeTxt = isAutoSemRepost ? "Sem repost" : (isSold ? "Vendida" : "Expirada");
              const motivoTxt = motivoLow.startsWith("sem_repost_")
                ? `Sem repost (${motivoLow.replace("sem_repost_", "")})`
                : (a.vendido_motivo || relHours(a.last_seen_hours_ago));
              return `
              <tr class="clickable" data-aid="${a.id}">
                <td>
                  <span class="tag ${badgeCls}">${badgeTxt}</span>
                  <div class="price-sub">${esc(motivoTxt)}</div>
                </td>
                <td>
                  <div class="meta-row"><span class="tag">${a.qtd_lds ?? "?"} LDs</span><span class="tag">${esc(a.srv_norm)}</span></div>
                  <div class="ld-line">${esc(a.lds_texto)}</div>
                </td>
                <td class="num"><div class="price-main">${fmtBRL(a.preco_brl)}</div></td>
                <td class="hide-sm"><div>${esc(a.vendedores || "—")}</div><div class="price-sub">${esc(shortOrigin(a.origens || ""))}</div></td>
                <td class="num">
                  <div class="row-actions" onclick="event.stopPropagation()">
                    ${!isSold ? `<button class="btn btn-sm btn-profit" data-act-sold="${a.id}" type="button">${ico("check", 12)} Vendida</button>` : ""}
                    <button class="btn btn-sm" data-act-reopen="${a.id}" type="button">${ico("history", 12)} Reabrir</button>
                  </div>
                </td>
              </tr>`;
            }).join("") : `<tr><td colspan="5"><div class="empty-state">Nenhum registro nesta categoria ainda.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderFloorsAndMetaTab(payload, marketState) {
  const floors = payload.market_floors_intl || [];
  const fMeta = payload.market_floors_meta || {};
  const floorSources = fMeta.floor_sources || {};
  const fxUsd = Number(payload.fx_usd || 5.6);
  const srv = marketState.floorSrv === "Europa" ? "Europa" : "Global";
  const ldTargets = [5, 6, 7, 8];

  const byKey = {};
  for (const row of floors) {
    byKey[`${row.plataforma}|${row.servidor}|${row.qtd_lds}`] = row;
  }

  const ldMetaAll = payload.ld_market_value || [];
  const sugCount = ldMetaAll.filter(x => Boolean(x.tier_sugerido)).length;
  const fMode = marketState.metaFilter || "all";
  let metaRows = ldMetaAll.filter(r => {
    const t = String(r.tier_atual || "").toUpperCase();
    if (fMode === "hot") return String(r.tendencia || "").includes("Em alta");
    if (fMode === "arb") return String(r.tendencia || "").includes("Arbitragem");
    if (fMode === "tierSS") return t === "SSS" || t === "SS";
    if (fMode === "tierSPlus") return t === "S+";
    if (fMode === "tierS") return t === "S";
    if (fMode === "tierA") return t === "A";
    if (fMode === "tierBC") return t === "B" || t === "C";
    if (fMode === "sug") return Boolean(r.tier_sugerido);
    return true;
  });

  const sKey = marketState.metaSort || "valor_score";
  metaRows = metaRows.slice().sort((a, b) => {
    if (sKey === "premio_usd") return (Number(b.premio_usd ?? -9999) - Number(a.premio_usd ?? -9999));
    if (sKey === "rta_win_rate") return (Number(b.rta_win_rate ?? 0) - Number(a.rta_win_rate ?? 0));
    if (sKey === "taxa_giro_pct") return (Number(b.taxa_giro_pct ?? 0) - Number(a.taxa_giro_pct ?? 0));
    return (Number(b.valor_score ?? 0) - Number(a.valor_score ?? 0));
  });

  const v3 = payload.intelligence_v3 || {};

  return `
    <div class="stat-strip cols-4" id="market-v3-strip" style="margin-bottom:14px">
      <div class="stat-card">
        <div class="stat-label">Ofertas Rastreadas (v3)</div>
        <div class="stat-value">${v3.total_tracked ?? 0}</div>
        <div class="stat-note">Eldorado: ${v3.eldorado_count ?? 0} &bull; PA: ${v3.pa_count ?? 0}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Giro Real (&le; 7d)</div>
        <div class="stat-value" style="color:var(--sem-profit)">${v3.fast_sold_count ?? 0}</div>
        <div class="stat-note">Encalhadas (&ge; 14d): ${v3.stale_count ?? 0}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Spread Real PA vs Eldorado</div>
        <div class="stat-value" style="color:var(--sem-gold)">${v3.pa_spread_pct != null ? `${v3.pa_spread_pct > 0 ? "+" : ""}${v3.pa_spread_pct}%` : "Aguard. PA"}</div>
        <div class="stat-note">Rode Atualizar_Piso_PA.bat</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Backtest Vendas Reais</div>
        <div class="stat-value">${v3.avg_error_pct != null ? `±${v3.avg_error_pct}%` : "Coletando"}</div>
        <div class="stat-note">${v3.sold_backtest_n ?? 0} venda(s) calibrada(s)</div>
      </div>
    </div>

    <div class="toolbar" style="margin-bottom:10px">
      <div class="toolbar-group">
        <button class="pill ${srv === "Global" ? "active" : ""}" data-fsrv="Global" type="button">Global (Foco)</button>
        <button class="pill ${srv === "Europa" ? "active" : ""}" data-fsrv="Europa" type="button">Europa</button>
      </div>
      <div class="toolbar-group">
        <span class="muted" style="font-size:11.5px">Eldorado: <strong>${esc(fMeta.last_run || "Pendente")}</strong> &bull; PA: <strong>${esc(fMeta.pa_last_run || "Proj. Eldorado")}</strong></span>
        <button class="btn btn-sm" id="btn-pa-manual-toggle" type="button">${ico("edit", 13)} Ajustar Piso PA</button>
        <button class="btn btn-sm btn-primary" id="btn-refresh-floors" type="button">${ico("refresh", 13)} Atualizar Eldorado Agora</button>
      </div>
    </div>

    ${fMeta.last_error ? `<div class="muted" style="color:var(--sem-danger);font-size:12px;margin-bottom:8px">Último aviso Eldorado: ${esc(fMeta.last_error)}</div>` : ""}

    <div class="inline-form ${marketState.showManualPa ? "" : "hidden"}" id="pa-manual-form" style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <strong style="font-size:13.5px">Salvar Piso Manual (PlayerAuctions / Eldorado)</strong>
        <button class="btn btn-sm" id="btn-pa-manual-close" type="button">${ico("x", 13)} Fechar</button>
      </div>
      <div class="form-grid-4">
        <div class="field">
          <label>Plataforma</label>
          <select id="f-pm-plat">
            <option value="PlayerAuctions">PlayerAuctions</option>
            <option value="Eldorado">Eldorado</option>
          </select>
        </div>
        <div class="field">
          <label>Servidor</label>
          <select id="f-pm-srv">
            <option value="Global" ${srv === "Global" ? "selected" : ""}>Global</option>
            <option value="Europa" ${srv === "Europa" ? "selected" : ""}>Europa</option>
          </select>
        </div>
        <div class="field">
          <label>Qtd LDs</label>
          <select id="f-pm-qtd">
            <option value="5">5 LDs</option>
            <option value="6">6 LDs</option>
            <option value="7">7 LDs</option>
            <option value="8">8 LDs</option>
          </select>
        </div>
        <div class="field">
          <label>Piso Real (US$)</label>
          <input id="f-pm-min" type="number" step="1" min="20" placeholder="ex: 245">
        </div>
        <div class="field">
          <label>P25 US$ (opc.)</label>
          <input id="f-pm-p25" type="number" step="1" min="20" placeholder="igual ao piso">
        </div>
        <div class="field">
          <label>Mediana P50 US$ (opc.)</label>
          <input id="f-pm-p50" type="number" step="1" min="20" placeholder="+20% auto">
        </div>
        <div class="field" style="grid-column:span 2;justify-content:flex-end">
          <button class="btn btn-primary" id="btn-pa-manual-save" type="button" style="align-self:flex-start">${ico("check", 13)} Salvar Piso Manual</button>
        </div>
      </div>
    </div>

    <div class="surface-panel" style="margin-bottom:14px">
      <div style="padding:10px 14px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">
        <strong>Pisos Internacionais Ao Vivo (5–8 LDs &bull; ${esc(srv)})</strong>
        <span class="muted" style="font-size:11.5px">Calibra automaticamente ROI do painel e Discord Modo Sniper</span>
      </div>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>Faixa</th>
              <th class="num">Eldorado Ao Vivo</th>
              <th class="num">PlayerAuctions</th>
              <th class="num">Líq. Est. Eldorado</th>
              <th>Fonte Ativa ROI</th>
              <th class="num">Top 5 Ofertas</th>
            </tr>
          </thead>
          <tbody>
            ${ldTargets.map(q => {
              const eld = byKey[`Eldorado|${srv}|${q}`];
              const pa = byKey[`PlayerAuctions|${srv}|${q}`];
              const expKey = `${srv}|${q}`;
              const isExp = marketState.expandedFloorKey === expKey;
              const links = (eld && Array.isArray(eld.top_links)) ? eld.top_links : [];
              const eldMin = eld ? (eld.min_real_usd ?? eld.p10_usd ?? eld.p25_usd) : null;
              const eldP20 = eld ? (eld.p10_usd != null && eld.p25_usd != null ? Math.round(Number(eld.p10_usd) * 0.35 + Number(eld.p25_usd) * 0.65) : (eld.p25_usd ?? eldMin)) : null;
              const eldNet = eldMin ? Math.round(Number(eldMin) * 0.90 * 0.97 * fxUsd) : null;
              const paMin = pa ? (pa.min_real_usd ?? pa.p10_usd ?? pa.p25_usd) : null;
              const paP20 = pa ? (pa.p25_usd ?? paMin) : null;
              const paBadge = !pa
                ? ""
                : pa.fonte === "assistido_pa"
                ? '<span class="tag tag-profit">PA Real</span>'
                : pa.fonte === "manual"
                ? '<span class="tag tag-info">PA Manual</span>'
                : '<span class="tag">Proj. Eldorado</span>';
              const activeSrc = srv === "Global"
                ? (floorSources[q] || "Tabela base")
                : (eld && (eld.amostras || 0) >= 3 ? "Eldorado Europa" : "Tabela Europa");
              return `
                <tr>
                  <td><strong>${q} LDs</strong></td>
                  <td class="num">
                    ${eld ? `<strong style="color:var(--sem-gold)">US$ ${Math.round(eldMin)}–${Math.round(eldP20 || eldMin)}</strong><div class="price-sub">Mín / P20 &bull; Mediana US$ ${Math.round(eld.p50_usd || eldP20 || eldMin)} (${eld.amostras || 0} ofertas)</div>` : '<span class="muted">Sem coleta</span>'}
                  </td>
                  <td class="num">
                    ${pa ? `<strong>US$ ${Math.round(paMin)}–${Math.round(paP20 || paMin)}</strong><div class="price-sub">${paBadge}</div>` : '<span class="muted">—</span>'}
                  </td>
                  <td class="num" style="color:var(--sem-profit)">${eldNet != null ? `${fmtBRL(eldNet)} <span class="muted">(piso)</span>` : "—"}</td>
                  <td><span class="tag ${activeSrc === "Tabela base" ? "" : "tag-accent"}">${esc(activeSrc)}</span></td>
                  <td class="num">
                    ${links.length ? `<button class="btn btn-sm" data-exp-floor="${esc(expKey)}" type="button">${isExp ? "Ocultar" : `Ver ${links.length}`}</button>` : '<span class="muted">—</span>'}
                  </td>
                </tr>
                ${isExp && links.length ? `
                  <tr>
                    <td colspan="6" style="background:rgba(255,255,255,0.02);padding:10px 14px">
                      <div style="display:flex;flex-direction:column;gap:6px">
                        ${links.map((lk, idx) => {
                          const u = safeUrl(lk.url);
                          return `
                            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:12px">
                              <span><strong>#${idx + 1} ${fmtUSD(lk.price_usd)}</strong> &bull; ${esc(lk.title)}${lk.seller ? ` <span class="muted">(${esc(lk.seller)})</span>` : ""}</span>
                              ${u ? `<a class="btn btn-sm" href="${esc(u)}" target="_blank" rel="noopener">${ico("external", 12)} Abrir</a>` : ""}
                            </div>
                          `;
                        }).join("")}
                      </div>
                    </td>
                  </tr>
                ` : ""}
              `;
            }).join("")}
          </tbody>
        </table>
      </div>
    </div>

    <div class="surface-panel">
      <div style="padding:10px 14px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <div>
          <strong>Ranking LDs Mais Valiosos &amp; Meta RTA (${metaRows.length})</strong>
          <div class="muted" style="font-size:11.5px">Cruza prêmio USD na Eldorado + meta RTA + giro real no Brasil &bull; Clique na linha para buscar em Oportunidades</div>
        </div>
        <div class="toolbar-group">
          <button class="pill ${fMode === "all" ? "active" : ""}" data-mfilt="all" type="button">Todos (${ldMetaAll.length})</button>
          <button class="pill ${fMode === "tierSS" ? "active" : ""}" data-mfilt="tierSS" type="button">SSS / SS</button>
          <button class="pill ${fMode === "tierSPlus" ? "active" : ""}" data-mfilt="tierSPlus" type="button">S+</button>
          <button class="pill ${fMode === "tierS" ? "active" : ""}" data-mfilt="tierS" type="button">S</button>
          <button class="pill ${fMode === "tierA" ? "active" : ""}" data-mfilt="tierA" type="button">A</button>
          <button class="pill ${fMode === "tierBC" ? "active" : ""}" data-mfilt="tierBC" type="button">B / C</button>
          <button class="pill ${fMode === "hot" ? "active" : ""}" data-mfilt="hot" type="button">Em alta</button>
          <button class="pill ${fMode === "arb" ? "active" : ""}" data-mfilt="arb" type="button">Arbitragem BR</button>
          ${sugCount ? `<button class="pill ${fMode === "sug" ? "active" : ""}" data-mfilt="sug" type="button">Sugestões (${sugCount})</button>` : ""}
          <select id="sel-meta-sort" style="height:28px;font-size:12px">
            <option value="valor_score" ${sKey === "valor_score" ? "selected" : ""}>Ordenar: Score</option>
            <option value="premio_usd" ${sKey === "premio_usd" ? "selected" : ""}>Ordenar: Prêmio USD</option>
            <option value="rta_win_rate" ${sKey === "rta_win_rate" ? "selected" : ""}>Ordenar: RTA WR</option>
            <option value="taxa_giro_pct" ${sKey === "taxa_giro_pct" ? "selected" : ""}>Ordenar: Giro BR</option>
          </select>
        </div>
      </div>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>LD &amp; Tier</th>
              <th class="num">Prêmio USD Eldorado</th>
              <th class="num">Meta RTA (WR / PR)</th>
              <th class="num">Giro BR (30d)</th>
              <th class="num hide-sm">Preço BR P50</th>
              <th>Tendência</th>
              <th class="num">Score / Tier</th>
            </tr>
          </thead>
          <tbody>
            ${metaRows.length ? metaRows.map(m => {
              const prem = m.premio_usd;
              const premStr = prem == null ? "—" : `${prem >= 0 ? "+" : "-"}US$ ${Math.abs(Math.round(prem))}`;
              const premCls = prem != null && prem >= 25 ? "roi-pos" : prem != null && prem <= -20 ? "roi-warn" : "";
              const tCur = String(m.tier_atual || "B").toUpperCase();
              const tierCls = tCur === "SSS" ? "tag-gold" : (tCur === "SS" || tCur === "S+") ? "tag-profit" : (tCur === "S" || tCur === "A") ? "tag-accent" : "";
              const tendStr = String(m.tendencia || "Estável").replace(/^[^\w\sÀ-ÿ]+\s*/, "");
              const tendCls = tendStr.includes("Arbitragem") ? "tag-profit" : tendStr.includes("Em alta") ? "tag-gold" : tendStr.includes("Frio") ? "tag-danger" : "";
              const tierOpts = ["SSS", "SS", "S+", "S", "A", "B", "C"].map(t => `<option value="${t}" ${tCur === t ? "selected" : ""}>${t}</option>`).join("");
              return `
                <tr class="clickable" data-meta-ld="${esc(m.ld_canonico)}">
                  <td>
                    <div style="display:flex;align-items:center;gap:6px">
                      <strong>${esc(m.ld_canonico)}</strong>
                      <span class="tag ${tierCls}">${esc(tCur)}</span>
                    </div>
                    ${m.rta_role ? `<div class="price-sub">${esc(m.rta_role)}</div>` : ""}
                  </td>
                  <td class="num">
                    <span class="roi-main ${premCls}">${esc(premStr)}</span>
                    ${m.amostras_eld ? `<div class="price-sub">Med US$ ${Math.round(m.preco_eld_med_usd || 0)} (${m.amostras_eld}x)</div>` : '<div class="price-sub">Sem amostra</div>'}
                  </td>
                  <td class="num">
                    ${m.rta_win_rate != null ? `<strong>${Number(m.rta_win_rate).toFixed(1)}%</strong> WR<div class="price-sub">${Number(m.rta_pick_rate || 0).toFixed(1)}% PR</div>` : '<span class="muted">—</span>'}
                  </td>
                  <td class="num">
                    <strong>${Number(m.taxa_giro_pct || 0).toFixed(0)}%</strong>
                    <div class="price-sub">${m.vendidos_30d || 0}V / ${m.ativos_agora || 0}A</div>
                  </td>
                  <td class="num hide-sm">${m.preco_br_p50 != null ? fmtBRL(m.preco_br_p50) : "—"}</td>
                  <td><span class="tag ${tendCls}">${esc(tendStr)}</span></td>
                  <td class="num" onclick="event.stopPropagation()">
                    <div style="display:inline-flex;align-items:center;gap:6px">
                      <span><strong>${Math.round(m.valor_score || 0)}</strong><span class="muted">/100</span></span>
                      <select class="sel-ld-tier" data-ld="${esc(m.ld_canonico)}" style="height:26px;font-size:11.5px;padding:0 4px" aria-label="Tier de ${esc(m.ld_canonico)}">${tierOpts}</select>
                    </div>
                    ${m.tier_sugerido ? `<div style="margin-top:4px"><button class="btn btn-sm btn-gold" data-apply-ld="${esc(m.ld_canonico)}" data-apply-tier="${esc(m.tier_sugerido)}" type="button">Aplicar ${esc(m.tier_sugerido)}</button></div>` : ""}
                  </td>
                </tr>
              `;
            }).join("") : `<tr><td colspan="7"><div class="empty-state">Clique em "Atualizar Eldorado Agora" para calcular o ranking completo.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function bindFloorsAndMetaEvents(root, marketState, handlers) {
  root.querySelectorAll("[data-fsrv]").forEach(b => {
    b.onclick = () => { marketState.floorSrv = b.dataset.fsrv; handlers.rerender(); };
  });
  root.querySelectorAll("[data-exp-floor]").forEach(b => {
    b.onclick = () => {
      marketState.expandedFloorKey = marketState.expandedFloorKey === b.dataset.expFloor ? null : b.dataset.expFloor;
      handlers.rerender();
    };
  });
  root.querySelectorAll("[data-mfilt]").forEach(b => {
    b.onclick = () => { marketState.metaFilter = b.dataset.mfilt; handlers.rerender(); };
  });
  const sortSel = root.querySelector("#sel-meta-sort");
  if (sortSel) {
    sortSel.onchange = e => { marketState.metaSort = e.target.value; handlers.rerender(); };
  }
  const btnManualToggle = root.querySelector("#btn-pa-manual-toggle");
  if (btnManualToggle) {
    btnManualToggle.onclick = () => { marketState.showManualPa = !marketState.showManualPa; handlers.rerender(); };
  }
  const btnManualClose = root.querySelector("#btn-pa-manual-close");
  if (btnManualClose) {
    btnManualClose.onclick = () => { marketState.showManualPa = false; handlers.rerender(); };
  }
  const btnManualSave = root.querySelector("#btn-pa-manual-save");
  if (btnManualSave) {
    btnManualSave.onclick = async () => {
      const minUsd = Number(document.getElementById("f-pm-min")?.value || 0);
      if (!minUsd || minUsd <= 0) { showToast("Informe o Piso Real em US$.", true); return; }
      const p25Val = document.getElementById("f-pm-p25")?.value.trim();
      const p50Val = document.getElementById("f-pm-p50")?.value.trim();
      try {
        await apiJson("/api/market-floors/manual", "POST", {
          plataforma: document.getElementById("f-pm-plat")?.value || "PlayerAuctions",
          servidor: document.getElementById("f-pm-srv")?.value || "Global",
          qtd_lds: Number(document.getElementById("f-pm-qtd")?.value || 5),
          min_real_usd: minUsd,
          p25_usd: p25Val ? Number(p25Val) : null,
          p50_usd: p50Val ? Number(p50Val) : null,
        });
        marketState.showManualPa = false;
        showToast("Piso manual salvo e ROI recalibrado!");
        await handlers.refresh();
      } catch (err) { showToast(err.message, true); }
    };
  }
  const btnRefreshFloors = root.querySelector("#btn-refresh-floors");
  if (btnRefreshFloors) {
    btnRefreshFloors.onclick = async () => {
      btnRefreshFloors.disabled = true;
      try {
        await apiJson("/api/market-floors/refresh", "POST", {});
        showToast("Coleta Eldorado + Meta RTA iniciada! Atualizando em ~10s...");
        setTimeout(() => handlers.refresh(), 10000);
      } catch (err) {
        showToast(err.message, true);
        btnRefreshFloors.disabled = false;
      }
    };
  }
  root.querySelectorAll("[data-meta-ld]").forEach(tr => {
    tr.onclick = () => handlers.onFilterLdFromMeta(tr.dataset.metaLd);
  });
  root.querySelectorAll("[data-apply-ld]").forEach(b => {
    b.onclick = async e => {
      e.stopPropagation();
      b.disabled = true;
      try {
        await apiJson("/api/ld-meta/apply-tier", "POST", {
          ld_canonico: b.dataset.applyLd,
          new_tier: b.dataset.applyTier,
        });
        showToast(`${b.dataset.applyLd} atualizado para Tier ${b.dataset.applyTier}!`);
        await handlers.refresh();
      } catch (err) {
        showToast(err.message, true);
        b.disabled = false;
      }
    };
  });
  root.querySelectorAll(".sel-ld-tier").forEach(sel => {
    sel.onclick = e => e.stopPropagation();
    sel.onchange = async e => {
      e.stopPropagation();
      const ld = sel.dataset.ld;
      const newTier = sel.value;
      sel.disabled = true;
      try {
        await apiJson("/api/ld-meta/apply-tier", "POST", {
          ld_canonico: ld,
          new_tier: newTier,
        });
        showToast(`${ld} movido para Tier ${newTier}!`);
        await handlers.refresh();
      } catch (err) {
        showToast(err.message, true);
        sel.disabled = false;
      }
    };
  });
}
