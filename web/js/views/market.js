/** Visão 3: Inteligência de Mercado (Base por LD + Gráfico Comparativo + Vendidas & Expiradas). */
import { apiJson, esc, fmtBRL, relHours, shortOrigin, showToast } from "../api.js";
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
        <span><span class="legend-dot" style="background:#8B83AD"></span>Mediana BR (P50)</span>
        <span><span class="legend-dot" style="background:#F5B942"></span>Líquido Est. G2G (Piso)</span>
        <span><span class="legend-dot" style="background:#34D399"></span>Vendidas (P50)</span>
      </div>
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:200px;display:block">
        ${valid.map((r, i) => {
          const x0 = 42 + i * groupW;
          const items = [
            { v: r.p50 || 0, c: "#8B83AD" },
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
          return `${bars}<text x="${x0 + bw * 1.5}" y="168" text-anchor="middle" fill="#B4ACD4" font-size="11">${esc(r.ld_label)} LDs</text>`;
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

  const k = payload.kpis || {};

  root.innerHTML = `
    <div class="view-head">
      <div>
        <h1 class="view-title">Inteligência de Mercado</h1>
        <p class="view-sub">Referência BR vs piso internacional G2G/Eldorado e histórico de contas encerradas</p>
      </div>
      <div class="toolbar-group">
        <button class="pill preset ${marketState.subTab === "ld" ? "active" : ""}" data-msub="ld" type="button">Base por LD</button>
        <button class="pill preset ${marketState.subTab === "sold" ? "active" : ""}" data-msub="sold" type="button">Vendidas (${k.vendidas ?? soldList.length})</button>
        <button class="pill preset ${marketState.subTab === "expired" ? "active" : ""}" data-msub="expired" type="button">Expiradas &gt;3d (${k.expiradas ?? expList.length})</button>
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
                  <td class="num" style="color:var(--sem-gold)">${esc(r.g2g_usd || "—")}${r.g2g_net_brl ? `<div class="price-sub">${fmtBRL(r.g2g_net_brl)} líq.</div>` : ""}</td>
                  <td class="num" style="color:var(--sem-profit)">${r.vendidas_n ? `${fmtBRL(r.vendidas_p50)} <span class="muted">(${r.vendidas_n})</span>` : "—"}</td>
                  <td class="num hide-sm muted">${r.r_por_ld_p50 != null ? `${fmtBRL(r.r_por_ld_p50)}/LD` : "—"}</td>
                </tr>`).join("") : `<tr><td colspan="8"><div class="empty-state">Sem amostras suficientes para este recorte.</div></td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    ` : renderArchiveList(marketState.subTab === "sold" ? soldList : expList, marketState.subTab)}
  `;

  root.querySelectorAll("[data-msub]").forEach(b => { b.onclick = () => { marketState.subTab = b.dataset.msub; handlers.rerender(); }; });
  root.querySelectorAll("[data-msrv]").forEach(b => { b.onclick = () => { marketState.srvTab = b.dataset.msrv; handlers.rerender(); }; });

  root.querySelectorAll("tr[data-ld]").forEach(tr => {
    tr.onclick = () => {
      const n = tr.dataset.ld === "10+" ? 10 : parseInt(tr.dataset.ld, 10);
      handlers.onFilterOppFromMarket(n >= 8 ? "8+" : String(n), isLatam ? "LATAM" : marketState.srvTab);
    };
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
            ${rows.length ? rows.map(a => `
              <tr class="clickable" data-aid="${a.id}">
                <td>
                  <span class="tag ${isSold ? "tag-profit" : ""}">${isSold ? "Vendida" : "Expirada"}</span>
                  <div class="price-sub">${esc(a.vendido_motivo || relHours(a.last_seen_hours_ago))}</div>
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
              </tr>`).join("") : `<tr><td colspan="5"><div class="empty-state">Nenhum registro nesta categoria ainda.</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
}
