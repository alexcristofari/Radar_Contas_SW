/** Aba dedicada "Em Análise": Watchlist, Perfil do Comprador (DNA Real), Varredura Profunda Eldorado, Canela & Anti-Canibalização. */
import { apiJson, copyText, esc, fmtBRL, fmtUSD, safeUrl, showToast } from "../api.js";
import { ico } from "../icons.js";

function tierBadgeCls(t) {
  if (t === "SSS") return "tag-gold";
  if (t === "SS" || t === "S+") return "tag-profit";
  if (t === "S" || t === "A") return "tag-accent";
  return "";
}

function statusTag(st) {
  if (st === "negociando") return '<span class="tag tag-gold">Negociando</span>';
  if (st === "comprada") return '<span class="tag tag-profit">Comprada</span>';
  if (st === "descartada") return '<span class="tag">Descartada</span>';
  return '<span class="tag tag-info">Avaliando</span>';
}

function wppOfferLink(item) {
  const raw = String(item.vendedor || "");
  const m = raw.match(/(?:\+?55)?\s*\(?(\d{2})\)?\s*(9?\d{4})[-\s]?(\d{4})/);
  if (!m) return "";
  const msg = (item.canela && item.canela.zap_offer_msg)
    ? item.canela.zap_offer_msg
    : `Opa! Ainda está disponível a conta de ${item.qtd_lds || ""} LDs?`;
  return `https://wa.me/55${m[1]}${m[2]}${m[3]}?text=${encodeURIComponent(msg)}`;
}

function renderProfileCard(bp) {
  if (!bp || !bp.total_bought) return "";
  const cats = Array.isArray(bp.profit_per_day_by_cat) ? bp.profit_per_day_by_cat : [];
  return `
    <div class="surface-panel" id="watch-buyer-profile" style="padding:14px 16px;margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong style="font-size:14px">Perfil do Comprador (DNA Real do Meu Estoque)</strong>
          <div class="muted" style="font-size:11.5px">Calculado exclusivamente sobre suas ${bp.total_bought} contas atuais (${bp.sold_count} vendidas / ${bp.active_count} ativas)</div>
        </div>
        <div class="meta-row" style="margin:0">
          <span class="tag tag-accent">${bp.global_pct}% Global</span>
          <span class="tag tag-gold">${bp.lucifer_pct}% Lúcifer</span>
          <span class="tag">Ticket R$ ${bp.min_cost_brl}–${bp.max_cost_brl}</span>
        </div>
      </div>

      <div class="stat-strip cols-4" style="margin-bottom:${cats.length ? "12px" : "0"}">
        <div class="stat-card">
          <div class="stat-label">Ticket Médio / Mediana</div>
          <div class="stat-value">${fmtBRL(bp.avg_cost_brl)}</div>
          <div class="stat-note">Mediana: ${fmtBRL(bp.median_cost_brl)}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">ROI Médio Realizado</div>
          <div class="stat-value" style="color:var(--sem-profit)">${Number(bp.avg_roi_real_pct || 0).toFixed(1)}%</div>
          <div class="stat-note">Lucro real: ${fmtBRL(bp.total_profit_real_brl || 0)}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Giro Médio</div>
          <div class="stat-value">${Number(bp.avg_turnover_days || 0).toFixed(1)}d</div>
          <div class="stat-note">Da compra à venda</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Alvo de Concentração</div>
          <div class="stat-value">${bp.active_count} <span class="muted" style="font-size:13px">ativas</span></div>
          <div class="stat-note">${bp.europa_pct}% Europa &bull; ${bp.global_pct}% Global</div>
        </div>
      </div>

      ${cats.length ? `
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Categoria</th>
                <th class="num">Compradas (V / A)</th>
                <th class="num">Lucro Médio</th>
                <th class="num">Giro Médio</th>
                <th class="num">Velocidade (R$/dia)</th>
                <th>Preços Ativos (Eldorado)</th>
              </tr>
            </thead>
            <tbody>
              ${cats.map(c => `
                <tr>
                  <td><strong>${esc(c.categoria)}</strong></td>
                  <td class="num">${c.bought_n} <span class="muted">(${c.sold_n}V / ${c.active_n}A)</span></td>
                  <td class="num">${c.avg_profit_brl != null ? fmtBRL(c.avg_profit_brl) : '<span class="muted">—</span>'}</td>
                  <td class="num">${c.avg_days != null ? `${c.avg_days}d` : '<span class="muted">—</span>'}</td>
                  <td class="num" style="color:${c.profit_per_day_brl ? "var(--sem-profit)" : "var(--text-muted)"}"><strong>${c.profit_per_day_brl != null ? `${fmtBRL(c.profit_per_day_brl)}/dia` : "—"}</strong></td>
                  <td class="muted">${c.active_prices_usd && c.active_prices_usd.length ? c.active_prices_usd.map(p => `US$ ${p}`).join(", ") : "—"}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      ` : ""}
    </div>
  `;
}

function renderDeepScanBlock(w, ds) {
  if (!ds) {
    return `<div class="muted" style="font-size:12px;margin-top:8px">Clique em <strong>Varredura Profunda (Eldorado)</strong> para buscar concorrentes exatos ao vivo e recalcular considerando Ranks, Runas, Leo, Devilmons e Cristais.</div>`;
  }
  const sc = ds.scenarios || {};
  const fast = sc.fast || {};
  const fair = sc.fair || {};
  const pat = sc.patient_pa || {};
  const liveComps = Array.isArray(ds.live_comps) ? ds.live_comps : [];
  const adjTags = Array.isArray(ds.adj_tags) ? ds.adj_tags : [];

  return `
    <div class="watch-deep-block">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:8px">
        <div style="font-size:12px;font-weight:600">Resultado da Varredura Profunda (${ds.offers_fetched || 0} ofertas ao vivo &bull; ${esc(ds.scanned_at || "")})</div>
        ${adjTags.length ? `<div class="meta-row" style="margin:0">${adjTags.map(t => `<span class="tag tag-accent">${esc(t)}</span>`).join("")}</div>` : ""}
      </div>

      <div class="inv-eval-tiers" style="margin-bottom:10px">
        <div class="inv-eval-tier">
          <div class="muted" style="font-size:11px">Giro Expresso (3–7d • Eldorado)</div>
          <div class="num" style="font-size:17px;font-weight:700;color:var(--sem-profit)">${fmtUSD(fast.usd)}</div>
          <div class="muted num" style="font-size:11.5px">Nubank ${fmtBRL(fast.net_brl)}${fast.profit_brl != null ? ` • <strong>${fast.profit_brl >= 0 ? "+" : ""}${fmtBRL(fast.profit_brl)} (${fast.roi_pct}%)</strong>` : ""}</div>
        </div>
        <div class="inv-eval-tier best">
          <div class="muted" style="font-size:11px">Preço Justo (7–15d • Eldorado)</div>
          <div class="num" style="font-size:17px;font-weight:700;color:var(--sem-gold)">${fmtUSD(fair.usd)}</div>
          <div class="muted num" style="font-size:11.5px">Nubank ${fmtBRL(fair.net_brl)}${fair.profit_brl != null ? ` • <strong>${fair.profit_brl >= 0 ? "+" : ""}${fmtBRL(fair.profit_brl)} (${fair.roi_pct}%)</strong>` : ""}</div>
        </div>
        <div class="inv-eval-tier">
          <div class="muted" style="font-size:11px">Paciente (PlayerAuctions)</div>
          <div class="num" style="font-size:17px;font-weight:700">${fmtUSD(pat.usd)}</div>
          <div class="muted num" style="font-size:11.5px">Nubank ${fmtBRL(pat.net_brl)}${pat.profit_brl != null ? ` • <strong>${pat.profit_brl >= 0 ? "+" : ""}${fmtBRL(pat.profit_brl)} (${pat.roi_pct}%)</strong>` : ""}</div>
        </div>
      </div>

      ${liveComps.length ? `
        <div style="font-size:11.5px;font-weight:600;color:var(--text-secondary);margin-bottom:4px">Concorrentes Reais Encontrados Ao Vivo (${liveComps.length}):</div>
        <div class="watch-comps">
          ${liveComps.map(c => {
            const cu = safeUrl(c.url);
            return `
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
                <div style="min-width:0;flex:1">
                  <strong class="num">${fmtUSD(c.price_usd)}</strong> <span class="muted">${c.qtd_lds}LD • ${esc(c.seller || "")}</span>
                  <div class="muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(c.title || "")}</div>
                </div>
                ${cu ? `<a class="btn btn-sm" href="${esc(cu)}" target="_blank" rel="noopener">${ico("external", 11)} Ver</a>` : ""}
              </div>
            `;
          }).join("")}
        </div>
      ` : `<div class="muted" style="font-size:11.5px">Nenhum concorrente exato no mesmo servidor/faixa encontrado agora — cálculo ancorado no motor v4 + ajustes finos.</div>`}
    </div>
  `;
}

function renderEditForm(w) {
  return `
    <div class="inline-form" style="margin-top:10px;padding:12px">
      <div class="form-grid-4">
        <div class="field"><label>Servidor</label>
          <select id="we-srv-${w.id}">
            <option value="Global" ${w.servidor === "Global" ? "selected" : ""}>Global</option>
            <option value="Europa" ${w.servidor === "Europa" ? "selected" : ""}>Europa</option>
            <option value="Ásia" ${w.servidor === "Ásia" ? "selected" : ""}>Ásia</option>
          </select>
        </div>
        <div class="field"><label>Qtd LDs</label><input id="we-qtd-${w.id}" type="number" min="2" max="30" value="${w.qtd_lds ?? ""}"></div>
        <div class="field"><label>Preço Pedido (R$)</label><input id="we-pped-${w.id}" type="number" value="${w.preco_pedido_brl ?? ""}"></div>
        <div class="field"><label>Preço Negociado (R$)</label><input id="we-pneg-${w.id}" type="number" value="${w.preco_negociado_brl ?? ""}" placeholder="ex: 420"></div>
        <div class="field"><label>Rank Arena</label><input id="we-ra-${w.id}" type="text" value="${esc(w.rank_arena || "")}" placeholder="ex: P3, G1, G2"></div>
        <div class="field"><label>Rank RTA</label><input id="we-rr-${w.id}" type="text" value="${esc(w.rank_rta || "")}" placeholder="ex: C3, P1, G1"></div>
        <div class="field"><label>Rank Siege</label><input id="we-rs-${w.id}" type="text" value="${esc(w.rank_siege || "")}" placeholder="ex: G1, G2"></div>
        <div class="field"><label>Estágio</label>
          <select id="we-est-${w.id}">
            <option value="Starter" ${w.estagio === "Starter" ? "selected" : ""}>Starter</option>
            <option value="Mid" ${w.estagio === "Mid" ? "selected" : ""}>Mid</option>
            <option value="Endgame" ${w.estagio === "Endgame" ? "selected" : ""}>Endgame</option>
          </select>
        </div>
        <div class="field"><label>Swift Max (+)</label><input id="we-sw-${w.id}" type="number" value="${w.swift_max ?? ""}" placeholder="ex: 224"></div>
        <div class="field"><label>Vio Max (+)</label><input id="we-vio-${w.id}" type="number" value="${w.vio_max ?? ""}" placeholder="ex: 185"></div>
        <div class="field"><label>Despair Max (+)</label><input id="we-desp-${w.id}" type="number" value="${w.despair_max ?? ""}" placeholder="ex: 179"></div>
        <div class="field"><label>Devilmons</label><input id="we-dev-${w.id}" type="number" value="${w.devilmons ?? ""}" placeholder="ex: 115"></div>
        <div class="field"><label>Cristais</label><input id="we-xtal-${w.id}" type="number" value="${w.cristais ?? ""}" placeholder="ex: 11500"></div>
        <div class="field"><label>Status</label>
          <select id="we-st-${w.id}">
            <option value="avaliando" ${w.status === "avaliando" ? "selected" : ""}>Avaliando</option>
            <option value="negociando" ${w.status === "negociando" ? "selected" : ""}>Negociando</option>
            <option value="comprada" ${w.status === "comprada" ? "selected" : ""}>Comprada</option>
            <option value="descartada" ${w.status === "descartada" ? "selected" : ""}>Descartada</option>
          </select>
        </div>
        <div class="field"><label>Extras</label>
          <div style="display:flex;gap:10px;align-items:center;height:34px;font-size:12px">
            <label style="display:flex;gap:4px;align-items:center"><input id="we-leo-${w.id}" type="checkbox" ${w.tem_leo ? "checked" : ""}> Tem Leo</label>
            <label style="display:flex;gap:4px;align-items:center"><input id="we-mid-${w.id}" type="checkbox" ${w.mid_incluso ? "checked" : ""}> Mid incl.</label>
          </div>
        </div>
        <div class="field"><label>Motivo descarte</label><input id="we-mot-${w.id}" type="text" value="${esc(w.motivo_descarte || "")}" placeholder="ex: runas fracas"></div>
        <div class="field" style="grid-column:span 2"><label>LDs (texto)</label><input id="we-lds-${w.id}" type="text" value="${esc(w.lds_texto || "")}"></div>
        <div class="field" style="grid-column:span 2"><label>Notas privadas</label><input id="we-notas-${w.id}" type="text" value="${esc(w.notas || "")}"></div>
      </div>
      <div style="display:flex;gap:8px;margin-top:10px">
        <button class="btn btn-sm btn-primary" data-wsave="${w.id}" type="button">${ico("check", 13)} Salvar Alterações</button>
        <button class="btn btn-sm" data-wcancel="1" type="button">Cancelar</button>
      </div>
    </div>
  `;
}

export function renderWatchlistView(root, payload, st, handlers) {
  const all = Array.isArray(payload.watchlist) ? payload.watchlist : [];
  const bp = payload.buyer_profile || {};
  const fMode = st.filterStatus || "active";
  const rows = all.filter(w => {
    if (fMode === "active") return w.status === "avaliando" || w.status === "negociando";
    if (fMode === "negociando") return w.status === "negociando";
    if (fMode === "descartada") return w.status === "descartada";
    return true;
  });

  root.innerHTML = `
    <div class="view-head">
      <div>
        <h1 class="view-title">Em Análise</h1>
        <p class="view-sub">${all.filter(w => w.status === "avaliando" || w.status === "negociando").length} conta(s) ativa(s) em análise &bull; Varredura profunda ao vivo na Eldorado + DNA real do seu estoque</p>
      </div>
      <div class="toolbar-group">
        <button class="btn btn-primary" id="btn-watch-manual-toggle" type="button">${ico("plus", 14)} Colar Conta Manual</button>
      </div>
    </div>

    ${renderProfileCard(bp)}

    <div class="inline-form ${st.showManual ? "" : "hidden"}" id="watch-manual-form" style="margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <strong style="font-size:13.5px">Colar Conta do Zap / Facebook Privado</strong>
        <button class="btn btn-sm" id="btn-watch-manual-close" type="button">${ico("x", 13)} Fechar</button>
      </div>
      <textarea id="watch-manual-text" rows="5" style="width:100%;font-size:12.5px;padding:10px;border-radius:8px;border:1px solid var(--border);background:var(--bg-elevated);color:var(--text-primary)" placeholder="Cole aqui o texto completo do vendedor (ex: VENDO CONTA GLOBAL 4 LD, Lucifer + Laima + Kiara + Yennefer Dark, Arena J3, RTA J1, 115 Devilmons, Valor 450 + mid)..."></textarea>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;flex-wrap:wrap;gap:8px">
        <span class="muted" style="font-size:11.5px">Extrai automaticamente Servidor, LDs, Ranks (J→P), Runas, Leo, Devilmons, Cristais e Preço.</span>
        <button class="btn btn-primary btn-sm" id="btn-watch-manual-save" type="button">${ico("check", 13)} Criar Dossiê</button>
      </div>
    </div>

    <div class="toolbar" style="margin-bottom:12px">
      <div class="toolbar-group">
        <button class="pill ${fMode === "active" ? "active" : ""}" data-wfilt="active" type="button">Em andamento</button>
        <button class="pill ${fMode === "negociando" ? "active" : ""}" data-wfilt="negociando" type="button">Negociando</button>
        <button class="pill ${fMode === "descartada" ? "active" : ""}" data-wfilt="descartada" type="button">Descartadas</button>
        <button class="pill ${fMode === "all" ? "active" : ""}" data-wfilt="all" type="button">Todas (${all.length})</button>
      </div>
    </div>

    <div class="watch-list">
      ${rows.length ? rows.map(w => {
        const isEditing = st.editId === w.id;
        const isScanning = st.scanningId === w.id;
        const tbs = Array.isArray(w.tier_breakdown) ? w.tier_breakdown : [];
        const zap = wppOfferLink(w);
        const lnk = safeUrl(w.link);
        const ranksTxt = [w.rank_arena ? `Arena ${w.rank_arena}` : "", w.rank_rta ? `RTA ${w.rank_rta}` : "", w.rank_siege ? `Siege ${w.rank_siege}` : ""].filter(Boolean).join(" • ");
        const runesTxt = [w.swift_max ? `Swift +${w.swift_max}` : "", w.vio_max ? `Vio +${w.vio_max}` : "", w.despair_max ? `Desp +${w.despair_max}` : ""].filter(Boolean).join(" • ");
        const extrasTxt = [w.tem_leo ? "Leo" : "", w.devilmons ? `${w.devilmons} Dev` : "", w.cristais ? `${w.cristais} Xtals` : ""].filter(Boolean).join(" • ");
        const can = w.canela;

        return `
          <div class="surface-panel watch-card" data-wid="${w.id}">
            <div class="watch-card-head">
              <div style="min-width:0;flex:1">
                <div class="meta-row">
                  ${statusTag(w.status)}
                  <span class="tag ${w.tem_lucifer ? "tag-gold" : ""}">${w.qtd_lds ?? "?"} LDs</span>
                  <span class="tag">${esc(w.servidor || "Global")}</span>
                  <span class="tag">${esc(w.estagio || "Mid")}</span>
                  <span class="tag ${w.buyer_match >= 75 ? "tag-profit" : w.buyer_match >= 55 ? "tag-gold" : ""}">DNA ${w.buyer_match ?? 0}%</span>
                </div>
                <div style="font-size:14px;font-weight:600;margin-top:4px">${esc(w.lds_texto || w.titulo || "—")}</div>
                ${tbs.length ? `<div class="meta-row" style="margin-top:5px">${tbs.map(tb => `<span class="tag ${tierBadgeCls(tb.tier)}">${esc(tb.tier)} • ${esc(tb.ld)}</span>`).join("")}</div>` : ""}
                <div class="muted" style="font-size:11.5px;margin-top:5px">
                  ${ranksTxt ? `<span>${esc(ranksTxt)}</span> • ` : ""}
                  ${runesTxt ? `<span>${esc(runesTxt)}</span> • ` : ""}
                  ${extrasTxt ? `<span>${esc(extrasTxt)}</span> • ` : ""}
                  <span>Origem: ${esc(w.origem || "Manual")}${w.vendedor ? ` (${esc(w.vendedor)})` : ""}</span>
                </div>
              </div>
              <div style="text-align:right;flex-shrink:0">
                <div class="price-main">${w.preco_efetivo_brl != null ? fmtBRL(w.preco_efetivo_brl) : "A combinar"}</div>
                <div class="price-sub">${w.preco_negociado_brl ? `Pedido ${fmtBRL(w.preco_pedido_brl)} • Negociado` : (w.mid_incluso ? "Mid incluso" : (w.custo_total_brl ? `~${fmtBRL(w.custo_total_brl)} c/ mid` : ""))}</div>
              </div>
            </div>

            ${w.cannibalization_warn ? `<div class="watch-warn">${esc(w.cannibalization_warn)}</div>` : ""}

            ${can ? `
              <div class="watch-canela">
                <div>
                  <strong>Calculadora de Canela</strong> (alvo ${fmtUSD(can.target_usd)} Eldorado → ${fmtBRL(can.net_eld_brl)} Nubank):
                  Teto p/ 100% ROI: <strong>${fmtBRL(can.max_buy_100_roi_brl)} + mid</strong> &bull;
                  Teto p/ 150% ROI: <strong>${fmtBRL(can.max_buy_150_roi_brl)} + mid</strong>
                </div>
                <button class="btn btn-sm" data-wcopy="${w.id}" data-wmsg="${esc(can.zap_offer_msg)}" type="button">${ico("copy", 12)} Copiar Oferta Zap</button>
              </div>
            ` : ""}

            <div class="watch-actions">
              <button class="btn btn-sm btn-primary" data-wscan="${w.id}" type="button" ${isScanning ? "disabled" : ""}>${ico("target", 13)} ${isScanning ? "Varrendo Eldorado..." : "Varredura Profunda (Eldorado)"}</button>
              <button class="btn btn-sm" data-wedit="${w.id}" type="button">${ico("edit", 13)} ${isEditing ? "Fechar Edição" : "Editar Dados"}</button>
              <button class="btn btn-sm btn-profit" data-wbuy="${w.id}" type="button">${ico("briefcase", 13)} Comprei (Estoque)</button>
              ${zap ? `<a class="btn btn-sm" href="${esc(zap)}" target="_blank" rel="noopener">${ico("message", 13)} Zap</a>` : ""}
              ${lnk ? `<a class="btn btn-sm" href="${esc(lnk)}" target="_blank" rel="noopener">${ico("external", 13)} Post</a>` : ""}
              <button class="btn btn-sm" data-wdel="${w.id}" type="button" title="Remover">${ico("trash", 13)}</button>
            </div>

            ${isEditing ? renderEditForm(w) : ""}
            ${renderDeepScanBlock(w, w.deep_scan)}
          </div>
        `;
      }).join("") : `
        <div class="surface-panel"><div class="empty-state">
          Nenhuma conta nesta aba ainda.<br>
          Clique na <strong>estrela</strong> em qualquer linha de <strong>Oportunidades</strong> ou use <strong>+ Colar Conta Manual</strong> acima!
        </div></div>
      `}
    </div>
  `;

  root.querySelectorAll("[data-wfilt]").forEach(b => {
    b.onclick = () => { st.filterStatus = b.dataset.wfilt; handlers.rerender(); };
  });
  const btnManT = root.querySelector("#btn-watch-manual-toggle");
  if (btnManT) btnManT.onclick = () => { st.showManual = !st.showManual; handlers.rerender(); };
  const btnManC = root.querySelector("#btn-watch-manual-close");
  if (btnManC) btnManC.onclick = () => { st.showManual = false; handlers.rerender(); };
  const btnManS = root.querySelector("#btn-watch-manual-save");
  if (btnManS) {
    btnManS.onclick = async () => {
      const txt = (document.getElementById("watch-manual-text")?.value || "").trim();
      if (!txt) { showToast("Cole o texto do anúncio primeiro.", true); return; }
      btnManS.disabled = true;
      try {
        const res = await apiJson("/api/watchlist/save", "POST", { raw_text: txt });
        st.showManual = false;
        showToast("Dossiê criado em Em Análise!");
        if (handlers.onWatchlistSync) handlers.onWatchlistSync(res);
        else await handlers.refresh();
      } catch (err) {
        showToast(err.message, true);
        btnManS.disabled = false;
      }
    };
  }
  root.querySelectorAll("[data-wcopy]").forEach(b => {
    b.onclick = () => copyText(b.dataset.wmsg || "", "Oferta Zap");
  });
  root.querySelectorAll("[data-wedit]").forEach(b => {
    b.onclick = () => {
      const wid = Number(b.dataset.wedit);
      st.editId = st.editId === wid ? null : wid;
      handlers.rerender();
    };
  });
  root.querySelectorAll("[data-wcancel]").forEach(b => {
    b.onclick = () => { st.editId = null; handlers.rerender(); };
  });
  root.querySelectorAll("[data-wsave]").forEach(b => {
    b.onclick = async () => {
      const wid = Number(b.dataset.wsave);
      b.disabled = true;
      const g = id => document.getElementById(`${id}-${wid}`);
      try {
        const res = await apiJson("/api/watchlist/save", "POST", {
          id: wid,
          servidor: g("we-srv")?.value,
          qtd_lds: g("we-qtd")?.value,
          preco_pedido_brl: g("we-pped")?.value,
          preco_negociado_brl: g("we-pneg")?.value,
          rank_arena: g("we-ra")?.value,
          rank_rta: g("we-rr")?.value,
          rank_siege: g("we-rs")?.value,
          estagio: g("we-est")?.value,
          swift_max: g("we-sw")?.value,
          vio_max: g("we-vio")?.value,
          despair_max: g("we-desp")?.value,
          devilmons: g("we-dev")?.value,
          cristais: g("we-xtal")?.value,
          status: g("we-st")?.value,
          tem_leo: Boolean(g("we-leo")?.checked),
          mid_incluso: Boolean(g("we-mid")?.checked),
          motivo_descarte: g("we-mot")?.value,
          lds_texto: g("we-lds")?.value,
          notas: g("we-notas")?.value,
        });
        st.editId = null;
        showToast("Dossiê atualizado!");
        if (handlers.onWatchlistSync) handlers.onWatchlistSync(res);
        else await handlers.refresh();
      } catch (err) {
        showToast(err.message, true);
        b.disabled = false;
      }
    };
  });
  root.querySelectorAll("[data-wscan]").forEach(b => {
    b.onclick = async () => {
      const wid = Number(b.dataset.wscan);
      st.scanningId = wid;
      handlers.rerender();
      let scanRes = null;
      try {
        scanRes = await apiJson("/api/watchlist/deep-scan", "POST", { id: wid });
        showToast("Varredura profunda concluída!");
      } catch (err) {
        showToast("Erro na varredura: " + err.message, true);
      } finally {
        st.scanningId = null;
        if (scanRes && handlers.onWatchlistSync) handlers.onWatchlistSync(scanRes);
        else await handlers.refresh();
      }
    };
  });
  root.querySelectorAll("[data-wbuy]").forEach(b => {
    b.onclick = () => {
      const wid = Number(b.dataset.wbuy);
      const item = all.find(x => x.id === wid);
      if (item && handlers.onBuyFromWatchlist) handlers.onBuyFromWatchlist(item);
    };
  });
  root.querySelectorAll("[data-wdel]").forEach(b => {
    b.onclick = async () => {
      const wid = Number(b.dataset.wdel);
      b.disabled = true;
      try {
        const res = await apiJson("/api/watchlist/delete", "POST", { id: wid });
        showToast("Conta removida de Em Análise.");
        if (handlers.onWatchlistSync) handlers.onWatchlistSync(res);
        else await handlers.refresh();
      } catch (err) {
        showToast(err.message, true);
        b.disabled = false;
      }
    };
  });
}
