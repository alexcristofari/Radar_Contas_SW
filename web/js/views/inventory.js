/** Visão 2: Meu Estoque & Finanças (substitui o .txt com lucro real, calibração e gerador de anúncio). */
import { buildShowcaseEN } from "../ad_generator.js";
import { apiJson, copyText, esc, fmtBRL, fmtUSD, safeUrl, showToast } from "../api.js";
import { ico } from "../icons.js";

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
  return `
    <section class="drawer-section" id="inv-goal-2027" style="margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;margin-bottom:8px">
        <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap">
          <h3 class="drawer-sec-title" style="margin:0">Meta 2027 &bull; R$ 100.000</h3>
          <span class="num" style="font-size:13px;font-weight:700;color:var(--sem-profit)">${fmtBRL(g.current_brl)} <span class="muted" style="font-weight:500">(${pct.toFixed(1)}%)</span></span>
        </div>
        <span class="muted num" style="font-size:11.5px">Ritmo nec.: <strong style="color:var(--text-primary)">${fmtBRL(g.needed_per_month_brl)}/mês</strong> (${g.months_left}m até 31/12/27) &bull; c/ estoque atual: <strong style="color:var(--sem-gold)">${fmtBRL(g.projected_brl)}</strong> (${projPct.toFixed(1)}%)</span>
      </div>
      <div style="position:relative;height:9px;border-radius:999px;background:var(--bg-canvas);border:1px solid var(--border);overflow:hidden">
        <div style="position:absolute;inset:0 auto 0 0;width:${projPct}%;background:rgba(245,185,66,0.28);border-radius:999px"></div>
        <div style="position:relative;height:100%;width:${pct}%;background:var(--accent-grad);border-radius:999px"></div>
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
  const fxStr = (s.fx_usd || 5.73).toFixed(2).replace(".", ",");

  return `
    <section class="drawer-section" id="inv-sell-all-sim" style="margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:9px">
        <h3 class="drawer-sec-title" style="margin:0">Simulador: Se vender todo o estoque atual (${s.em_estoque} conta(s) &bull; custo ${fmtBRL(costEst)})</h3>
        <span class="muted" style="font-size:11.5px">Ref. US$ 1 = R$ ${fxStr}</span>
      </div>
      <div class="sim-grid">
        ${cards.map(c => {
          const isBest = Number(c.profit_brl ?? -1e9) === bestProfit && bestProfit > 0;
          const sign = (c.profit_brl || 0) >= 0 ? "+" : "";
          const cls = (c.profit_brl || 0) >= 0 ? "roi-pos" : "roi-warn";
          const postSkrill = c.platform === "Eldorado" ? Math.round((c.net_brl || 0) * 0.91 - costEst) : null;
          return `
            <div class="sim-cell ${isBest ? "best" : ""}">
              <div class="muted" style="font-size:11px;font-weight:600">${esc(c.platform)} (${c.fee_pct}%)</div>
              <div class="roi-main num ${cls}" style="font-size:15px;margin-top:2px">${sign}${fmtBRL(c.profit_brl)} (${c.roi_pct ?? 0}%)</div>
              <div class="price-sub num">Líq. ${fmtBRL(c.net_brl)} &bull; Bruto ${fmtUSD(c.gross_usd)}</div>
              ${postSkrill !== null ? `<div class="price-sub num">Pós-Skrill (~-9%): ${postSkrill >= 0 ? "+" : ""}${fmtBRL(postSkrill)}</div>` : ""}
            </div>
          `;
        }).join("")}
      </div>
      ${(s.vendidas > 0 || hasFallback) ? `
        <div class="muted" style="font-size:11.5px;margin-top:8px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px">
          ${s.vendidas > 0 ? `<span>Ciclo completo (estoque + ${s.vendidas} vendida(s)): <strong style="color:var(--sem-profit)">+${fmtBRL(bestCycle)}</strong></span>` : ""}
          ${hasFallback ? `<span>* Contas sem preço próprio em Eldorado/G2G usam o valor PA como base.</span>` : ""}
        </div>
      ` : ""}
    </section>
  `;
}

export function renderInventoryView(root, payload, invUiState, handlers) {
  const items = payload.inventory || [];
  const s = payload.inventory_summary || {};
  const invEvals = payload.inventory_evals || {};
  const editItem = invUiState.editId ? items.find(x => x.id === invUiState.editId) : null;
  const src = editItem || invUiState.preset || {};
  const sellItem = invUiState.sellId ? items.find(x => x.id === invUiState.sellId) : null;
  const activeCount = items.filter(x => (x.status || "estoque") === "estoque").length;

  root.innerHTML = `
    <div class="view-head">
      <div>
        <h1 class="view-title">Meu Estoque &amp; ROI Real</h1>
        <p class="view-sub">${(s.calibracao_por_ld && s.calibracao_por_ld.length)
          ? "Calibração ativa: " + s.calibracao_por_ld.map(c => `${c.qtd_lds} LDs → US$ ${c.floor_usd}–${c.ceil_usd}`).join(" • ")
          : "A calibração automática ativa assim que você registrar 2+ vendas reais na mesma faixa de LD"}</p>
      </div>
      <div class="toolbar-group">
        <button class="btn" id="btn-inv-price-check" type="button" ${activeCount ? "" : "disabled"}>${ico("search")} Prever Preços Reais (${activeCount})</button>
        <button class="btn" id="btn-inv-showcase-en" type="button" ${activeCount ? "" : "disabled"}>${ico("copy")} Copiar Vitrine EN (${activeCount})</button>
        <button class="btn btn-primary" id="btn-inv-add" type="button">${ico("plus")} Adicionar Conta</button>
      </div>
    </div>

    ${renderGoal2027Bar(s)}

    <div class="stat-strip cols-4">
      <div class="stat-card">
        <div class="stat-label">Capital em Estoque</div>
        <div class="stat-value" style="color:var(--text-primary)">${fmtBRL(s.investido_estoque_brl || 0)}</div>
        <div class="stat-note">${s.em_estoque || 0} conta(s) à venda</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Listado PA / Eldorado</div>
        <div class="stat-value" style="color:var(--sem-gold)">${fmtUSD(s.listado_pa_usd || 0)}</div>
        <div class="stat-note">Líq. est.: ${fmtBRL(s.est_liquido_pa_brl || 0)} PA • ${fmtBRL(s.est_liquido_eld_brl || 0)} Eld.</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Lucro Realizado</div>
        <div class="stat-value" style="color:var(--sem-profit)">${fmtBRL(s.lucro_realizado_brl || 0)}</div>
        <div class="stat-note">${s.vendidas || 0} vendida(s)${s.roi_real_medio_pct != null ? ` • ROI ${s.roi_real_medio_pct}%` : ""}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Giro Médio</div>
        <div class="stat-value">${s.giro_medio_dias != null ? `${s.giro_medio_dias} dias` : "—"}</div>
        <div class="stat-note">Receita líq.: ${fmtBRL(s.receita_liquida_brl || 0)}</div>
      </div>
    </div>

    ${renderSellAllSimulator(s)}

    ${renderProfitChart(items)}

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

    <div class="surface-panel">
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>Status</th>
              <th>Conta &amp; LDs</th>
              <th class="num">Investido</th>
              <th>Anúncios / Líq. Est.</th>
              <th>Resultado Real</th>
              <th class="hide-sm">E-mail / Álbum</th>
              <th class="num">Ações</th>
            </tr>
          </thead>
          <tbody>
            ${items.length ? items.map(it => {
              const isSold = it.status === "vendida";
              const imgUrl = safeUrl(it.imgur_url);
              const platLines = [
                it.preco_pa_usd != null ? `PA ${fmtUSD(it.preco_pa_usd)} <span class="muted">(+${it.est_pa_roi_pct ?? 0}%)</span>` : "",
                it.preco_eldorado_usd != null ? `Eld ${fmtUSD(it.preco_eldorado_usd)} <span class="muted">(+${it.est_eld_roi_pct ?? 0}%)</span>` : "",
                it.preco_g2g_usd != null ? `G2G ${fmtUSD(it.preco_g2g_usd)}` : "",
              ].filter(Boolean).join("<br>") || '<span class="muted">—</span>';
              const resReal = isSold
                ? `<div class="roi-main num ${(it.lucro_real_brl ?? 0) >= 0 ? "roi-pos" : "roi-warn"}">${fmtBRL(it.lucro_real_brl)}</div><div class="price-sub">${esc(it.plataforma_venda)} • ${fmtUSD(it.preco_venda_usd)} (${it.roi_real_pct ?? 0}%)</div>`
                : `<span class="muted">${it.est_eld_profit_brl != null ? `Eld. est.: +${fmtBRL(it.est_eld_profit_brl)}` : "Em anúncio"}</span>`;
              return `
                <tr>
                  <td>
                    <span class="tag ${isSold ? "tag-profit" : "tag-accent"}">${isSold ? "Vendida" : "Estoque"}</span>
                    ${it.dias_giro != null ? `<div class="price-sub">${it.dias_giro} dia(s)</div>` : ""}
                    ${(!isSold && it.dias_giro != null && it.dias_giro >= 30)
                      ? '<div style="margin-top:4px"><span class="tag tag-danger">30d+ &bull; Liberar caixa</span></div>'
                      : (!isSold && it.dias_giro != null && it.dias_giro >= 15)
                      ? '<div style="margin-top:4px"><span class="tag tag-gold">15d+ &bull; Bump / -$20</span></div>'
                      : ""}
                  </td>
                  <td>
                    <div class="meta-row">
                      <span class="tag ${it.tem_lucifer ? "tag-gold" : ""}">${it.qtd_lds || "?"} LDs</span>
                      <span class="tag">${esc(it.servidor)}</span>
                    </div>
                    <div class="ld-line">${esc(it.lds_texto || it.titulo)}</div>
                    ${it.notas ? `<div class="price-sub">${esc(it.notas)}</div>` : ""}
                  </td>
                  <td class="num">
                    <div class="price-main">${fmtBRL(it.custo_total_brl)}</div>
                    <div class="price-sub">Pago ${fmtBRL(it.custo_compra_brl)}${it.custo_mid_brl ? ` + ${fmtBRL(it.custo_mid_brl)} mid` : ""}</div>
                  </td>
                  <td style="font-size:12px;line-height:1.45">${platLines}</td>
                  <td>${resReal}</td>
                  <td class="hide-sm">
                    ${it.email_dedicado ? `<button class="btn btn-sm" data-copy-email="${esc(it.email_dedicado)}" type="button">${ico("copy", 12)} ${esc(it.email_dedicado)}</button>` : '<span class="muted">—</span>'}
                    ${imgUrl ? `<div style="margin-top:4px"><a class="btn btn-sm" href="${esc(imgUrl)}" target="_blank" rel="noopener">${ico("external", 12)} Imgur</a></div>` : ""}
                  </td>
                  <td class="num">
                    <div class="row-actions">
                      <button class="btn btn-sm" data-adgen="${it.id}" type="button" title="Gerar título, HTML PA e texto Eldorado">${ico("sparkles", 13)} Anúncio</button>
                      <button class="btn btn-icon btn-sm" data-edit="${it.id}" type="button" title="Editar">${ico("edit", 13)}</button>
                      ${!isSold ? `<button class="btn btn-sm btn-profit" data-sell="${it.id}" type="button">${ico("dollar", 13)} Vender</button>` : ""}
                      <button class="btn btn-icon btn-sm btn-danger" data-del="${it.id}" type="button" title="Remover">${ico("trash", 13)}</button>
                    </div>
                  </td>
                </tr>
                ${(!isSold && invEvals[String(it.id)]) ? renderInvEvalRow(it, invEvals[String(it.id)], invUiState.expandedCompsId === it.id) : ""}
              `;
            }).join("") : `<tr><td colspan="7"><div class="empty-state">Nenhuma conta cadastrada no Meu Estoque ainda.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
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

function renderInvEvalRow(it, ev, isExpanded) {
  const diag = String(ev.diagnostico || "");
  const diagCls = diag.includes("Acima")
    ? "tag-danger"
    : diag.includes("Pouco acima")
    ? "tag-gold"
    : diag.includes("No preço real")
    ? "tag-profit"
    : "tag-accent";
  const comps = Array.isArray(ev.comps) ? ev.comps : [];
  const fProf = Math.round(ev.fast_profit_brl || 0);
  const mProf = Math.round(ev.fair_profit_brl || 0);
  const sProf = Math.round(ev.post_skrill_fair_brl || 0);

  return `
    <tr class="inv-eval-row">
      <td colspan="7" style="background:rgba(255,255,255,0.025);padding:9px 14px;border-bottom:1px solid var(--border)">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px">
          <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px">
            <span class="tag ${diagCls}">${esc(diag)}</span>
            <span class="muted" style="font-size:11.5px">${esc(ev.notas_calculo || "")}</span>
          </div>
          <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:12px">
            <span class="tag">⚡ Giro Rápido: <strong style="color:var(--sem-gold)">${fmtUSD(ev.fast_eld_usd)}</strong> (PA ${fmtUSD(ev.fast_pa_usd)}) &bull; ${fProf >= 0 ? "+" : ""}${fmtBRL(fProf)}</span>
            <span class="tag tag-profit">🎯 Valor Real: <strong>${fmtUSD(ev.fair_eld_usd)}</strong> (PA ${fmtUSD(ev.fair_pa_usd)}) &bull; ${mProf >= 0 ? "+" : ""}${fmtBRL(mProf)} (pós-Skrill ${sProf >= 0 ? "+" : ""}${fmtBRL(sProf)})</span>
            <span class="tag">💎 Teto: <strong>${fmtUSD(ev.ceil_eld_usd)}</strong> (PA ${fmtUSD(ev.ceil_pa_usd)})</span>
            ${comps.length ? `<button class="btn btn-sm" data-exp-comps="${it.id}" type="button">${isExpanded ? "Ocultar" : `Ver ${comps.length} comps`}</button>` : ""}
          </div>
        </div>
        ${isExpanded && comps.length ? `
          <div style="margin-top:8px;padding-top:8px;border-top:1px dashed var(--border);display:flex;flex-direction:column;gap:5px">
            ${comps.map((c, idx) => {
              const u = safeUrl(c.url);
              return `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11.5px">
                  <span><strong>#${idx + 1} ${fmtUSD(c.price_usd)}</strong> ${c.match_tag ? `<span class="tag">${esc(c.match_tag)}</span>` : ""} ${esc(c.title)}</span>
                  ${u ? `<a class="btn btn-sm" href="${esc(u)}" target="_blank" rel="noopener">${ico("external", 11)} Eldorado</a>` : ""}
                </div>
              `;
            }).join("")}
          </div>
        ` : ""}
      </td>
    </tr>
  `;
}
