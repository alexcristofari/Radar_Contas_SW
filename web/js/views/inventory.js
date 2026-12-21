/** Visão 2: Meu Estoque & ROI Real (layout espaçado, Base de Preços Calibrada e previsão Eldorado/PA). */
import { buildShowcaseEN } from "../ad_generator.js";
import { apiJson, copyText, esc, fmtBRL, fmtUSD, safeUrl, showToast } from "../api.js";
import { ico } from "../icons.js";

function stripEmojis(txt) {
  return String(txt ?? "")
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

function calcRealNubankBrl(grossUsd, fxUsd, feePct = 10) {
  if (!grossUsd || grossUsd <= 0 || !fxUsd || fxUsd <= 0) return 0;
  const afterPlat = Number(grossUsd) * (1 - feePct / 100);
  const afterSkrill = Math.max(0, afterPlat * 0.95 - 1.0);
  return Math.round(afterSkrill * Number(fxUsd) * 0.920);
}

function renderCalibrationSection(s, fxUsd) {
  const cal = s.calibracao_por_ld || [];
  const fxStr = Number(fxUsd || 5.6).toFixed(2).replace(".", ",");
  if (!cal.length) {
    return `
      <section class="inv-section">
        <div class="inv-sec-head">
          <h2 class="inv-sec-title">Base de Preços Calibrada</h2>
          <span class="muted" style="font-size:12px">Ativa automaticamente com coleta da Eldorado ao vivo ou 2+ vendas reais na faixa</span>
        </div>
      </section>
    `;
  }
  return `
    <section class="inv-section" id="inv-calibration-section">
      <div class="inv-sec-head">
        <h2 class="inv-sec-title">Base de Preços Calibrada (Global)</h2>
        <span class="muted" style="font-size:12px">Câmbio ref. US$ 1 = R$ ${fxStr} &bull; Líquido real est. no Nubank (Eldorado 10% + Skrill 5%+$1 + câmbio/saque)</span>
      </div>
      <div class="cal-grid">
        ${cal.map(c => {
          const q = Number(c.qtd_lds || 0);
          const isFocus = q >= 5 && q <= 8;
          const loUsd = Math.round(Number(c.floor_usd || 0));
          const hiUsd = Math.round(Number(c.ceil_usd || 0));
          const loBrl = calcRealNubankBrl(loUsd, fxUsd, 10);
          const hiBrl = calcRealNubankBrl(hiUsd, fxUsd, 10);
          const srcTxt = stripEmojis(c.fonte || "Eldorado").replace(" ao vivo", "");
          return `
            <div class="cal-card ${isFocus ? "focus" : ""}">
              <div class="cal-top">
                <span class="cal-ld">${q} ${q === 1 ? "LD" : "LDs"}</span>
                <span class="cal-src">${esc(srcTxt)}</span>
              </div>
              <div class="cal-usd">US$ ${loUsd} – ${hiUsd}</div>
              <div class="cal-brl">Nubank ${fmtBRL(loBrl)} – ${fmtBRL(hiBrl)}</div>
            </div>
          `;
        }).join("")}
      </div>
    </section>
  `;
}

function renderProfitChart(items) {
  const sold = (items || []).filter(x => x.status === "vendida" && x.lucro_real_brl != null);
  if (!sold.length) return "";
  const maxVal = Math.max(100, ...sold.map(x => Math.abs(x.lucro_real_brl)));
  const bars = sold.slice(0, 8).reverse();
  const w = 680;
  const h = 150;
  const barW = Math.min(54, Math.floor((w - 60) / Math.max(1, bars.length)) - 10);
  const gap = Math.floor((w - 60 - barW * bars.length) / Math.max(1, bars.length));
  return `
    <div class="chart-wrap">
      <div class="chart-legend">
        <span><span class="legend-dot" style="background:var(--sem-profit)"></span>Lucro realizado por venda (R$)</span>
      </div>
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:170px;display:block">
        ${bars.map((b, idx) => {
          const val = Number(b.lucro_real_brl || 0);
          const bh = Math.max(8, Math.round((Math.abs(val) / maxVal) * 95));
          const x = 32 + idx * (barW + gap);
          const y = 115 - bh;
          const color = val >= 0 ? "#34D399" : "#FB7185";
          return `
            <rect x="${x}" y="${y}" width="${barW}" height="${bh}" rx="4" fill="${color}" fill-opacity="0.88"/>
            <text x="${x + barW / 2}" y="${y - 6}" text-anchor="middle" fill="#F7EEF4" font-size="11" font-weight="600">${Math.round(val)}</text>
            <text x="${x + barW / 2}" y="135" text-anchor="middle" fill="#97798E" font-size="10.5">${b.qtd_lds || "?"}LD</text>
          `;
        }).join("")}
      </svg>
    </div>
  `;
}

function renderGoal2027Bar(s) {
  const g = s.goal_2027;
  if (!g) return "";
  const pct = Math.min(100, Math.max(0, Number(g.pct || 0)));
  const projPct = Math.min(100, Math.max(pct, Number(g.projected_pct || pct)));
  const remBrl = g.remaining_brl != null ? Number(g.remaining_brl) : Math.max(0, Number(g.target_brl || 100000) - Number(g.current_brl || 0));
  return `
    <section class="goal-hero" id="inv-goal-2027" aria-label="Meta 2027">
      <div class="goal-hero-top">
        <div class="goal-hero-main">
          <div class="goal-hero-eyebrow">Meta 2027 &bull; ${fmtBRL(g.target_brl || 100000)}</div>
          <div class="goal-hero-value num">
            <span>${fmtBRL(g.current_brl)}</span>
            <span class="goal-hero-pct">${pct.toFixed(1)}%</span>
          </div>
        </div>
        <div class="goal-hero-badge num">Faltam ${fmtBRL(remBrl)}</div>
      </div>
      <div class="goal-hero-track">
        <div class="goal-hero-proj" style="width:${projPct}%"></div>
        <div class="goal-hero-fill" style="width:${pct}%"></div>
      </div>
      <div class="goal-hero-foot num">
        <span>Ritmo necessário: <strong>${fmtBRL(g.needed_per_month_brl)}/mês</strong> (${g.months_left}m até 31/12/27)</span>
        <span>Projeção c/ estoque atual: <strong style="color:var(--sem-gold)">${fmtBRL(g.projected_brl)}</strong> (${projPct.toFixed(1)}%)</span>
      </div>
    </section>
  `;
}

function renderSellAllSimulator(s) {
  const sim = s.sim_sell_all;
  if (!sim || !(s.em_estoque > 0)) return "";
  const cards = ["eldorado", "g2g", "pa"].map(k => sim[k]).filter(Boolean);
  if (!cards.length) return "";
  const bestProfit = Math.max(...cards.map(c => Number(c.profit_brl ?? -1e9)));
  const hasFallback = cards.some(c => (c.fallback_count || 0) > 0);
  const bestCycle = Math.max(...cards.map(c => Number(c.total_cycle_profit_brl ?? 0)));
  const costEst = Number(s.investido_estoque_brl || 0);
  const fxStr = (s.fx_usd || 5.6).toFixed(2).replace(".", ",");

  return `
    <section class="drawer-section" id="inv-sell-all-sim" style="padding:16px 18px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">
        <h3 class="drawer-sec-title" style="margin:0">Simulador: Venda Total do Estoque (${s.em_estoque} conta(s) &bull; custo ${fmtBRL(costEst)})</h3>
        <span class="muted" style="font-size:12px">Ref. US$ 1 = R$ ${fxStr}</span>
      </div>
      <div class="sim-grid" style="gap:12px">
        ${cards.map(c => {
          const isBest = Number(c.profit_brl ?? -1e9) === bestProfit && bestProfit > 0;
          const sign = (c.profit_brl || 0) >= 0 ? "+" : "";
          const cls = (c.profit_brl || 0) >= 0 ? "roi-pos" : "roi-warn";
          return `
            <div class="sim-cell ${isBest ? "best" : ""}" style="padding:12px 14px">
              <div class="muted" style="font-size:11.5px;font-weight:600">${esc(c.platform)} (${c.fee_pct}%)</div>
              <div class="roi-main num ${cls}" style="font-size:16px;margin-top:4px">${sign}${fmtBRL(c.profit_brl)} (${c.roi_pct ?? 0}%)</div>
              <div class="price-sub num" style="margin-top:4px">Nubank líq. ${fmtBRL(c.net_brl)} &bull; Bruto ${fmtUSD(c.gross_usd)}</div>
            </div>
          `;
        }).join("")}
      </div>
      ${(s.vendidas > 0 || hasFallback) ? `
        <div class="muted" style="font-size:12px;margin-top:10px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px">
          ${s.vendidas > 0 ? `<span>Ciclo completo (estoque + ${s.vendidas} vendida(s)): <strong style="color:var(--sem-profit)">+${fmtBRL(bestCycle)}</strong></span>` : ""}
          ${hasFallback ? `<span>* Contas sem preço próprio em Eldorado/G2G usam o valor PA como base.</span>` : ""}
        </div>
      ` : ""}
    </section>
  `;
}

function renderActiveAccountCard(it, ev, isCompsExpanded) {
  const imgUrl = safeUrl(it.imgur_url);
  const giroTag = (it.dias_giro != null && it.dias_giro >= 30)
    ? `<span class="tag tag-danger">${it.dias_giro}d em estoque &bull; Liberar caixa</span>`
    : (it.dias_giro != null && it.dias_giro >= 15)
    ? `<span class="tag tag-gold">${it.dias_giro}d em estoque &bull; Revisar preço</span>`
    : (it.dias_giro != null ? `<span class="tag">${it.dias_giro} dia(s)</span>` : "");

  const paStr = it.preco_pa_usd != null ? `${fmtUSD(it.preco_pa_usd)} (+${it.est_pa_roi_pct ?? 0}%)` : "—";
  const eldStr = it.preco_eldorado_usd != null ? `${fmtUSD(it.preco_eldorado_usd)} (+${it.est_eld_roi_pct ?? 0}%)` : "—";
  const g2gStr = it.preco_g2g_usd != null ? fmtUSD(it.preco_g2g_usd) : "—";

  const estProfit = it.est_eld_profit_brl != null
    ? `${it.est_eld_profit_brl >= 0 ? "+" : ""}${fmtBRL(it.est_eld_profit_brl)}`
    : "Sem preço Eldorado";

  const showTurnHint = (it.dias_giro != null && it.dias_giro >= 12)
    && (it.preco_pa_usd != null && it.preco_pa_usd > 0)
    && (it.preco_eldorado_usd == null || it.preco_eldorado_usd >= it.preco_pa_usd * 0.96);
  const sugEld = showTurnHint
    ? Math.max(29, Math.round((it.preco_pa_usd * 0.82 / 0.90) / 10) * 10 - 1)
    : null;

  return `
    <article class="inv-card-item">
      <div class="inv-card-head">
        <div style="flex:1;min-width:240px">
          <div class="meta-row" style="gap:7px">
            <span class="tag tag-accent">Em Estoque</span>
            <span class="tag ${it.tem_lucifer ? "tag-gold" : ""}">${it.qtd_lds || "?"} LDs</span>
            <span class="tag">${esc(it.servidor)}</span>
            ${it.tem_lucifer ? '<span class="tag tag-gold">Lucifer</span>' : ""}
            ${giroTag}
          </div>
          <div class="inv-card-title">${esc(stripEmojis(it.lds_texto || it.titulo))}</div>
          ${it.notas ? `<div class="inv-card-notes">${esc(stripEmojis(it.notas))}</div>` : ""}
          ${showTurnHint ? `<div class="muted" style="font-size:12px;margin-top:6px;color:var(--sem-gold)">Dica de giro (${it.dias_giro}d): baixar Eldorado p/ US$ ${sugEld} mantém o mesmo líquido da PA (${fmtUSD(it.preco_pa_usd)}).</div>` : ""}
        </div>
        <div class="row-actions">
          <button class="btn btn-sm" data-adgen="${it.id}" type="button" title="Gerar título, HTML PA e texto Eldorado">${ico("sparkles", 13)} Anúncio</button>
          <button class="btn btn-icon btn-sm" data-edit="${it.id}" type="button" title="Editar">${ico("edit", 13)}</button>
          <button class="btn btn-sm btn-profit" data-sell="${it.id}" type="button">${ico("dollar", 13)} Vender</button>
          <button class="btn btn-icon btn-sm btn-danger" data-del="${it.id}" type="button" title="Remover">${ico("trash", 13)}</button>
        </div>
      </div>

      <div class="inv-metrics-grid">
        <div>
          <div class="inv-metric-lbl">Investido</div>
          <div class="inv-metric-val">${fmtBRL(it.custo_total_brl)}</div>
          <div class="inv-metric-sub">Pago ${fmtBRL(it.custo_compra_brl)}${it.custo_mid_brl ? ` + ${fmtBRL(it.custo_mid_brl)} mid` : ""}</div>
        </div>
        <div>
          <div class="inv-metric-lbl">Listada em</div>
          <div class="inv-metric-val" style="color:var(--sem-gold)">PA ${esc(paStr)}</div>
          <div class="inv-metric-sub">Eldorado ${esc(eldStr)}${it.preco_g2g_usd != null ? ` &bull; G2G ${esc(g2gStr)}` : ""}</div>
        </div>
        <div>
          <div class="inv-metric-lbl">Lucro Real Est. (Eldorado → Nubank)</div>
          <div class="inv-metric-val" style="color:var(--sem-profit)">${esc(estProfit)}</div>
          <div class="inv-metric-sub">${it.est_eld_net_brl != null ? `Nubank est. ${fmtBRL(it.est_eld_net_brl)}` : "Preencha valor Eldorado"}</div>
        </div>
        <div>
          <div class="inv-metric-lbl">Acesso &amp; Galeria</div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:2px">
            ${it.email_dedicado ? `<button class="btn btn-sm" data-copy-email="${esc(it.email_dedicado)}" type="button">${ico("copy", 12)} ${esc(it.email_dedicado)}</button>` : '<span class="muted" style="font-size:12px">Sem e-mail</span>'}
            ${imgUrl ? `<a class="btn btn-sm" href="${esc(imgUrl)}" target="_blank" rel="noopener">${ico("external", 12)} Imgur</a>` : ""}
          </div>
        </div>
      </div>

      ${ev ? renderInvEvalBox(it, ev, isCompsExpanded) : ""}
    </article>
  `;
}

function renderInvEvalBox(it, ev, isExpanded) {
  const diag = stripEmojis(ev.diagnostico || "");
  const diagLow = diag.toLowerCase();
  const diagCls = diagLow.startsWith("acima")
    ? "tag-danger"
    : diagLow.startsWith("pouco acima")
    ? "tag-gold"
    : diagLow.startsWith("no preço real")
    ? "tag-profit"
    : "tag-accent";
  const comps = Array.isArray(ev.comps) ? ev.comps : [];
  const fProf = Math.round(ev.fast_profit_brl || 0);
  const mProf = Math.round(ev.fair_profit_brl || 0);
  const sProf = Math.round(ev.post_skrill_fair_brl || 0);

  return `
    <div class="inv-eval-box inv-eval-row">
      <div class="inv-eval-head">
        <div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px">
          <span class="tag ${diagCls}">${esc(diag)}</span>
          <span class="muted" style="font-size:12px">${esc(stripEmojis(ev.notas_calculo || ""))}</span>
        </div>
        ${comps.length ? `<button class="btn btn-sm" data-exp-comps="${it.id}" type="button">${isExpanded ? "Ocultar concorrentes" : `Ver ${comps.length} concorrentes reais`}</button>` : ""}
      </div>

      <div class="inv-eval-tiers">
        <div class="inv-tier-cell">
          <div class="inv-metric-lbl">Giro Rápido</div>
          <div class="inv-metric-val" style="color:var(--sem-gold)">Eldorado ${fmtUSD(ev.fast_eld_usd)} &bull; PA ${fmtUSD(ev.fast_pa_usd)}</div>
          <div class="inv-metric-sub">Lucro est.: ${fProf >= 0 ? "+" : ""}${fmtBRL(fProf)}</div>
        </div>
        <div class="inv-tier-cell featured">
          <div class="inv-metric-lbl" style="color:var(--sem-profit)">Valor Real de Mercado</div>
          <div class="inv-metric-val" style="color:var(--sem-profit)">Eldorado ${fmtUSD(ev.fair_eld_usd)} &bull; PA ${fmtUSD(ev.fair_pa_usd)}</div>
          <div class="inv-metric-sub">Lucro Nubank est.: ${mProf >= 0 ? "+" : ""}${fmtBRL(mProf)}</div>
        </div>
        <div class="inv-tier-cell">
          <div class="inv-metric-lbl">Teto (Venda Sem Pressa)</div>
          <div class="inv-metric-val">Eldorado ${fmtUSD(ev.ceil_eld_usd)} &bull; PA ${fmtUSD(ev.ceil_pa_usd)}</div>
          <div class="inv-metric-sub">Faixa máxima comparável</div>
        </div>
      </div>

      ${isExpanded && comps.length ? `
        <div class="inv-comps-list">
          ${comps.map((c, idx) => {
            const u = safeUrl(c.url);
            return `
              <div class="inv-comp-row">
                <span><strong>#${idx + 1} ${fmtUSD(c.price_usd)}</strong> ${c.match_tag ? `<span class="tag" style="margin:0 6px">${esc(stripEmojis(c.match_tag))}</span>` : ""} ${esc(stripEmojis(c.title))}</span>
                ${u ? `<a class="btn btn-sm" href="${esc(u)}" target="_blank" rel="noopener">${ico("external", 12)} Eldorado</a>` : ""}
              </div>
            `;
          }).join("")}
        </div>
      ` : ""}
    </div>
  `;
}

function renderSoldHistorySection(soldItems) {
  if (!soldItems.length) return "";
  return `
    <section class="inv-section">
      <div class="inv-sec-head">
        <h2 class="inv-sec-title">Histórico de Vendidas (${soldItems.length})</h2>
        <span class="muted" style="font-size:12px">Base para calibração de ROI real</span>
      </div>
      <div class="surface-panel">
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Conta &amp; LDs</th>
                <th class="num">Investido</th>
                <th>Venda &amp; Plataforma</th>
                <th class="num">Lucro Real</th>
                <th class="num">Ações</th>
              </tr>
            </thead>
            <tbody>
              ${soldItems.map(it => `
                <tr>
                  <td>
                    <div class="meta-row">
                      <span class="tag tag-profit">Vendida</span>
                      <span class="tag">${it.qtd_lds || "?"} LDs</span>
                      <span class="tag">${esc(it.servidor)}</span>
                      ${it.dias_giro != null ? `<span class="tag">${it.dias_giro} dia(s)</span>` : ""}
                    </div>
                    <div class="ld-line">${esc(stripEmojis(it.lds_texto || it.titulo))}</div>
                  </td>
                  <td class="num">
                    <div class="price-main">${fmtBRL(it.custo_total_brl)}</div>
                    <div class="price-sub">Pago ${fmtBRL(it.custo_compra_brl)}</div>
                  </td>
                  <td>
                    <div><strong>${esc(it.plataforma_venda || "—")}</strong> &bull; ${fmtUSD(it.preco_venda_usd)}</div>
                    <div class="price-sub">${esc(it.data_venda || "—")} &bull; ROI ${it.roi_real_pct ?? 0}%</div>
                  </td>
                  <td class="num">
                    <div class="roi-main ${(it.lucro_real_brl ?? 0) >= 0 ? "roi-pos" : "roi-warn"}">${fmtBRL(it.lucro_real_brl)}</div>
                    <div class="price-sub">Líq. ${fmtBRL(it.liquido_brl)}</div>
                  </td>
                  <td class="num">
                    <div class="row-actions">
                      <button class="btn btn-sm" data-adgen="${it.id}" type="button" title="Abrir gerador de anúncio">${ico("sparkles", 13)} Anúncio</button>
                      <button class="btn btn-icon btn-sm" data-edit="${it.id}" type="button" title="Editar">${ico("edit", 13)}</button>
                      <button class="btn btn-icon btn-sm btn-danger" data-del="${it.id}" type="button" title="Remover">${ico("trash", 13)}</button>
                    </div>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  `;
}

export function renderInventoryView(root, payload, invUiState, handlers) {
  const items = payload.inventory || [];
  const s = payload.inventory_summary || {};
  const invEvals = payload.inventory_evals || {};
  const fxUsd = Number(payload.fx_usd || s.fx_usd || 5.6);
  const editItem = invUiState.editId ? items.find(x => x.id === invUiState.editId) : null;
  const src = editItem || invUiState.preset || {};
  const sellItem = invUiState.sellId ? items.find(x => x.id === invUiState.sellId) : null;
  const activeItems = items.filter(x => (x.status || "estoque") === "estoque");
  const soldItems = items.filter(x => x.status === "vendida");
  const activeCount = activeItems.length;

  const simHtml = renderSellAllSimulator(s);

  root.innerHTML = `
    ${renderGoal2027Bar(s)}

    <div class="view-head">
      <div>
        <h1 class="view-title">Meu Estoque &amp; ROI Real</h1>
        <p class="view-sub">Controle de estoque, previsão real na Eldorado e calibração automática de mercado</p>
      </div>
      <div class="toolbar-group">
        <button class="btn" id="btn-inv-price-check" type="button" ${activeCount ? "" : "disabled"}>${ico("search")} Prever Preços Reais (${activeCount})</button>
        <button class="btn" id="btn-inv-showcase-en" type="button" ${activeCount ? "" : "disabled"}>${ico("copy")} Copiar Vitrine EN (${activeCount})</button>
        <button class="btn btn-primary" id="btn-inv-add" type="button">${ico("plus")} Adicionar Conta</button>
      </div>
    </div>

    <div class="stat-strip cols-4" style="margin-bottom:20px">
      <div class="stat-card">
        <div class="stat-label">Capital em Estoque</div>
        <div class="stat-value" style="color:var(--text-primary)">${fmtBRL(s.investido_estoque_brl || 0)}</div>
        <div class="stat-note">${s.em_estoque || 0} conta(s) à venda</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Listado PA / Eldorado</div>
        <div class="stat-value" style="color:var(--sem-gold)">${fmtUSD(s.listado_pa_usd || 0)}</div>
        <div class="stat-note">Líq. est.: ${fmtBRL(s.est_liquido_pa_brl || 0)} PA &bull; ${fmtBRL(s.est_liquido_eld_brl || 0)} Eld.</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Lucro Realizado</div>
        <div class="stat-value" style="color:var(--sem-profit)">${fmtBRL(s.lucro_realizado_brl || 0)}</div>
        <div class="stat-note">${s.vendidas || 0} vendida(s)${s.roi_real_medio_pct != null ? ` &bull; ROI ${s.roi_real_medio_pct}%` : ""}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Giro Médio</div>
        <div class="stat-value">${s.giro_medio_dias != null ? `${s.giro_medio_dias} dias` : "—"}</div>
        <div class="stat-note">Receita líq.: ${fmtBRL(s.receita_liquida_brl || 0)}</div>
      </div>
    </div>

    ${renderCalibrationSection(s, fxUsd)}

    <div class="inline-form ${invUiState.showForm ? "" : "hidden"}" id="inv-form-box">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong style="font-size:14px">${editItem ? `Editar Conta #${editItem.id}` : "Cadastrar Nova Conta"}</strong>
        <button class="btn btn-sm" id="btn-inv-cancel" type="button">${ico("x")} Fechar</button>
      </div>
      <div class="form-grid-4">
        <div class="field"><label>Qtd LDs</label><input id="f-inv-qtd" type="number" min="2" max="50" value="${esc(src.qtd_lds ?? "")}" placeholder="5"></div>
        <div class="field"><label>Servidor</label>
          <select id="f-inv-srv">
            <option value="Global" ${(src.servidor || "Global") === "Global" ? "selected" : ""}>Global</option>
            <option value="Europa" ${src.servidor === "Europa" ? "selected" : ""}>Europa</option>
            <option value="Ásia" ${src.servidor === "Ásia" ? "selected" : ""}>Ásia</option>
          </select>
        </div>
        <div class="field" style="grid-column:span 2"><label>LDs / Descrição</label><input id="f-inv-lds" type="text" value="${esc(src.lds_texto || src.titulo || "")}" placeholder="Lucifer + Nephthys + Dyeus"></div>
        <div class="field"><label>Pago na conta (R$)</label><input id="f-inv-custo" type="number" step="0.01" value="${esc(src.custo_compra_brl ?? "")}"></div>
        <div class="field"><label>Taxa Mid (R$)</label><input id="f-inv-mid" type="number" step="0.01" value="${esc(src.custo_mid_brl ?? 0)}"></div>
        <div class="field"><label>Data da compra</label><input id="f-inv-data" type="date" value="${esc(src.data_compra || new Date().toISOString().slice(0, 10))}"></div>
        <div class="field"><label>E-mail dedicado (@alezmail.com)</label><input id="f-inv-email" type="text" value="${esc(src.email_dedicado || "")}" placeholder="nome@alezmail.com"></div>
        <div class="field"><label>PlayerAuctions (US$)</label><input id="f-inv-pa" type="number" step="0.01" value="${esc(src.preco_pa_usd ?? "")}"></div>
        <div class="field"><label>Eldorado (US$)</label><input id="f-inv-eld" type="number" step="0.01" value="${esc(src.preco_eldorado_usd ?? "")}"></div>
        <div class="field"><label>G2G (US$)</label><input id="f-inv-g2g" type="number" step="0.01" value="${esc(src.preco_g2g_usd ?? "")}"></div>
        <div class="field"><label>Link Imgur</label><input id="f-inv-imgur" type="text" value="${esc(src.imgur_url || "")}" placeholder="https://imgur.com/a/..."></div>
      </div>
      <div class="form-foot">
        <div class="field" style="flex:1;min-width:220px"><label>Notas (nunca colocar senhas)</label><input id="f-inv-notas" type="text" value="${esc(src.notas || "")}"></div>
        <button class="btn btn-primary" id="btn-inv-save" type="button">${ico("check")} Salvar no Estoque</button>
      </div>
    </div>

    <div class="inline-form ${sellItem ? "" : "hidden"}" id="inv-sell-box">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong style="font-size:14px;color:var(--sem-profit)">Registrar Venda — ${sellItem ? esc(sellItem.lds_texto || sellItem.titulo) : ""}</strong>
        <button class="btn btn-sm" id="btn-sell-cancel" type="button">${ico("x")} Fechar</button>
      </div>
      <div class="form-grid-4">
        <div class="field"><label>Plataforma</label>
          <select id="f-sell-plat">
            <option value="PlayerAuctions">PlayerAuctions (18%)</option>
            <option value="Eldorado">Eldorado (10%)</option>
            <option value="G2G">G2G (12%)</option>
            <option value="EpicNPC">EpicNPC (5%)</option>
            <option value="Direto">Direto (0%)</option>
          </select>
        </div>
        <div class="field"><label>Preço vendido (US$)</label><input id="f-sell-usd" type="number" step="0.01" value="${sellItem ? esc(sellItem.preco_pa_usd ?? sellItem.preco_eldorado_usd ?? "") : ""}"></div>
        <div class="field"><label>Taxa (%)</label><input id="f-sell-fee" type="number" step="0.1" value="18"></div>
        <div class="field"><label>Líquido recebido (R$, opcional)</label><input id="f-sell-liq" type="number" step="0.01" placeholder="Auto se vazio"></div>
      </div>
      <div class="form-foot">
        <div class="field" style="width:190px"><label>Data da venda</label><input id="f-sell-data" type="date" value="${new Date().toISOString().slice(0, 10)}"></div>
        <button class="btn btn-profit" id="btn-sell-confirm" type="button">${ico("check")} Confirmar Venda</button>
      </div>
    </div>

    <section class="inv-section">
      <div class="inv-sec-head">
        <h2 class="inv-sec-title">Contas em Estoque (${activeItems.length})</h2>
        <span class="muted" style="font-size:12px">Cards detalhados com previsão de mercado e concorrência na Eldorado</span>
      </div>
      ${activeItems.length ? `
        <div class="inv-cards">
          ${activeItems.map(it => renderActiveAccountCard(it, invEvals[String(it.id)], invUiState.expandedCompsId === it.id)).join("")}
        </div>
      ` : `<div class="surface-panel"><div class="empty-state">Nenhuma conta ativa em estoque no momento.</div></div>`}
    </section>

    ${simHtml ? `
      <section class="inv-section">
        <div class="inv-sec-head">
          <h2 class="inv-sec-title">Simulador de Venda Total do Estoque</h2>
        </div>
        ${simHtml}
      </section>
    ` : ""}

    ${renderSoldHistorySection(soldItems)}

    ${renderProfitChart(items)}
  `;

  const btnPriceCheck = document.getElementById("btn-inv-price-check");
  if (btnPriceCheck) {
    btnPriceCheck.onclick = async () => {
      btnPriceCheck.disabled = true;
      btnPriceCheck.innerHTML = `${ico("refresh")} Analisando Eldorado...`;
      try {
        const res = await apiJson("/api/inventory/price-check", "POST", { live: true });
        showToast(`Previsão real atualizada para ${res.count || activeCount} conta(s)!`);
        await handlers.refresh();
      } catch (err) {
        showToast("Erro ao prever preços: " + err.message, true);
        btnPriceCheck.disabled = false;
      }
    };
  }

  root.querySelectorAll("[data-exp-comps]").forEach(b => {
    b.onclick = () => {
      const id = Number(b.dataset.expComps);
      invUiState.expandedCompsId = invUiState.expandedCompsId === id ? null : id;
      handlers.rerender();
    };
  });

  const btnShowcase = document.getElementById("btn-inv-showcase-en");
  if (btnShowcase) {
    btnShowcase.onclick = () => {
      const txt = buildShowcaseEN(items);
      if (!txt) return showToast("Nenhuma conta ativa no estoque.", true);
      copyText(txt);
      showToast(`Vitrine EN copiada (${activeCount} conta${activeCount > 1 ? "s" : ""})!`);
    };
  }

  document.getElementById("btn-inv-add").onclick = () => {
    invUiState.showForm = true;
    invUiState.editId = null;
    invUiState.sellId = null;
    handlers.rerender();
  };
  document.getElementById("btn-inv-cancel").onclick = () => {
    invUiState.showForm = false;
    invUiState.editId = null;
    invUiState.preset = null;
    handlers.rerender();
  };
  const sellCancel = document.getElementById("btn-sell-cancel");
  if (sellCancel) sellCancel.onclick = () => { invUiState.sellId = null; handlers.rerender(); };

  const platSel = document.getElementById("f-sell-plat");
  if (platSel) {
    const fees = { PlayerAuctions: 18, Eldorado: 10, G2G: 12, EpicNPC: 5, Direto: 0 };
    platSel.onchange = e => { document.getElementById("f-sell-fee").value = String(fees[e.target.value] ?? 10); };
  }

  document.getElementById("btn-inv-save").onclick = async () => {
    const numOrNull = id => { const v = document.getElementById(id).value.trim(); return v ? Number(v) : null; };
    const body = {
      id: invUiState.editId || null,
      anuncio_id: (invUiState.preset && invUiState.preset.anuncio_id) || null,
      qtd_lds: numOrNull("f-inv-qtd"),
      servidor: document.getElementById("f-inv-srv").value,
      lds_texto: document.getElementById("f-inv-lds").value.trim(),
      custo_compra_brl: numOrNull("f-inv-custo") || 0,
      custo_mid_brl: numOrNull("f-inv-mid") || 0,
      data_compra: document.getElementById("f-inv-data").value,
      email_dedicado: document.getElementById("f-inv-email").value.trim(),
      preco_pa_usd: numOrNull("f-inv-pa"),
      preco_eldorado_usd: numOrNull("f-inv-eld"),
      preco_g2g_usd: numOrNull("f-inv-g2g"),
      imgur_url: document.getElementById("f-inv-imgur").value.trim(),
      notas: document.getElementById("f-inv-notas").value.trim(),
    };
    try {
      await apiJson("/api/inventory/save", "POST", body);
      invUiState.showForm = false;
      invUiState.editId = null;
      invUiState.preset = null;
      showToast("Conta salva no Meu Estoque!");
      await handlers.refresh();
    } catch (err) {
      showToast("Erro ao salvar: " + err.message, true);
    }
  };

  const sellConfirm = document.getElementById("btn-sell-confirm");
  if (sellConfirm && sellItem) {
    sellConfirm.onclick = async () => {
      const vUsd = Number(document.getElementById("f-sell-usd").value || 0);
      if (!vUsd || vUsd <= 0) { showToast("Informe o preço vendido em US$.", true); return; }
      const liqRaw = document.getElementById("f-sell-liq").value.trim();
      try {
        await apiJson("/api/inventory/sell", "POST", {
          id: sellItem.id,
          plataforma: document.getElementById("f-sell-plat").value,
          preco_venda_usd: vUsd,
          taxa_pct: Number(document.getElementById("f-sell-fee").value || 0),
          liquido_brl: liqRaw ? Number(liqRaw) : null,
          data_venda: document.getElementById("f-sell-data").value,
        });
        invUiState.sellId = null;
        showToast("Venda registrada!");
        await handlers.refresh();
      } catch (err) {
        showToast("Erro: " + err.message, true);
      }
    };
  }

  root.querySelectorAll("[data-copy-email]").forEach(b => { b.onclick = () => copyText(b.dataset.copyEmail, "E-mail"); });
  root.querySelectorAll("[data-adgen]").forEach(b => {
    b.onclick = () => {
      const it = items.find(x => x.id === Number(b.dataset.adgen));
      if (it) handlers.onOpenAdGen(it);
    };
  });
  root.querySelectorAll("[data-edit]").forEach(b => {
    b.onclick = () => { invUiState.editId = Number(b.dataset.edit); invUiState.showForm = true; invUiState.sellId = null; handlers.rerender(); };
  });
  root.querySelectorAll("[data-sell]").forEach(b => {
    b.onclick = () => { invUiState.sellId = Number(b.dataset.sell); invUiState.showForm = false; handlers.rerender(); };
  });
  root.querySelectorAll("[data-del]").forEach(b => {
    b.onclick = async () => {
      if (!confirm("Remover esta conta do Meu Estoque?")) return;
      try {
        await apiJson("/api/inventory/delete", "POST", { id: Number(b.dataset.del) });
        showToast("Conta removida.");
        await handlers.refresh();
      } catch (err) {
        showToast("Erro: " + err.message, true);
      }
    };
  });
}
