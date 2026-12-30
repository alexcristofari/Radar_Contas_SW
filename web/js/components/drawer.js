/** Gaveta Lateral (Slide-over Drawer): dossiê completo da conta, simulador, vendedor e Gerador de Anúncio. */
import { apiJson, copyText, esc, fmtBRL, fmtUSD, safeUrl, shortOrigin, showToast, wppLink } from "../api.js";
import { generateAdBundle } from "../ad_generator.js";
import { ico } from "../icons.js";

let _onActionCallback = null;
let _adTab = "title";
let _currentBundle = null;

export function initDrawer(onActionCallback) {
  _onActionCallback = onActionCallback;
  const backdrop = document.getElementById("drawer-backdrop");
  if (backdrop) backdrop.onclick = closeDrawer;
  window.addEventListener("keydown", e => {
    if (e.key === "Escape") closeDrawer();
  });
}

export function closeDrawer() {
  const drawer = document.getElementById("account-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  if (drawer) {
    drawer.classList.remove("open");
    drawer.setAttribute("aria-hidden", "true");
  }
  if (backdrop) backdrop.classList.remove("open");
}

function openShell(html) {
  const drawer = document.getElementById("account-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  if (!drawer || !backdrop) return;
  drawer.innerHTML = html;
  backdrop.classList.add("open");
  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
  const closeBtn = document.getElementById("btn-close-drawer");
  if (closeBtn) closeBtn.onclick = closeDrawer;
}

function renderAdGeneratorSection(acc) {
  _currentBundle = generateAdBundle(acc);
  const tabs = [
    { k: "title", lbl: `Título (${_currentBundle.title.length}/140)` },
    { k: "titleEld", lbl: `Eldorado (${_currentBundle.titleEldorado.length}/160)` },
    { k: "titlePa", lbl: `PA (${_currentBundle.titlePa.length}/150)` },
    { k: "titleG2g", lbl: `G2G (${_currentBundle.titleG2g.length}/128)` },
    { k: "pa", lbl: "HTML PA" },
    { k: "plain", lbl: `Texto (${_currentBundle.plainDesc.length})` },
    { k: "delivery", lbl: "Msg Entrega" },
  ];
  const valMap = {
    title: _currentBundle.title,
    titleEld: _currentBundle.titleEldorado,
    titlePa: _currentBundle.titlePa,
    titleG2g: _currentBundle.titleG2g,
    pa: _currentBundle.paHtml,
    plain: _currentBundle.plainDesc,
    delivery: _currentBundle.deliveryGuide,
  };
  return `
    <div class="drawer-section">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px">
        <h3 class="drawer-sec-title" style="margin:0">Gerador de Anúncio (1 clique)</h3>
        <button class="btn btn-sm btn-primary" id="btn-copy-ad" type="button">${ico("copy", 13)} Copiar</button>
      </div>
      <div class="toolbar-group" style="margin-bottom:8px" id="ad-gen-tabs">
        ${tabs.map(t => `<button class="pill preset ${_adTab === t.k ? "active" : ""}" data-adtab="${t.k}" type="button">${esc(t.lbl)}</button>`).join("")}
      </div>
      <textarea class="code-box" id="ad-gen-text" readonly>${esc(valMap[_adTab] || _currentBundle.title)}</textarea>
    </div>
  `;
}

function bindAdGenerator() {
  const ta = document.getElementById("ad-gen-text");
  const copyBtn = document.getElementById("btn-copy-ad");
  document.querySelectorAll("#ad-gen-tabs .pill").forEach(btn => {
    btn.onclick = () => {
      _adTab = btn.dataset.adtab;
      document.querySelectorAll("#ad-gen-tabs .pill").forEach(x => x.classList.toggle("active", x === btn));
      const map = {
        title: _currentBundle.title,
        titleEld: _currentBundle.titleEldorado,
        titlePa: _currentBundle.titlePa,
        titleG2g: _currentBundle.titleG2g,
        pa: _currentBundle.paHtml,
        plain: _currentBundle.plainDesc,
        delivery: _currentBundle.deliveryGuide,
      };
      if (ta) ta.value = map[_adTab] || "";
    };
  });
  if (copyBtn && ta) {
    copyBtn.onclick = () => copyText(ta.value, "Texto do anúncio");
  }
}

export async function openAccountDrawer(anuncioId, opts = {}) {
  openShell(`
    <div class="drawer-head">
      <div><h2 class="drawer-title">Carregando conta #${anuncioId}...</h2></div>
      <button class="btn btn-icon btn-sm" id="btn-close-drawer" type="button">${ico("x")}</button>
    </div>
    <div class="drawer-body"><div class="muted">Buscando histórico e simulador de revenda...</div></div>
  `);

  try {
    const res = await apiJson(`/api/account/${anuncioId}`);
    const a = res.account;
    const g = a.g2g || {};
    const url = safeUrl(a.link);
    const zap = wppLink(a);
    const isSold = a.status === "vendido";
    const isExp = a.status === "expirado";
    let isWatch = Boolean(opts.isWatch);
    const isWpp = (a.origens || "").toLowerCase().includes("whatsapp");

    const comps = Array.isArray(g.matched_comps) ? g.matched_comps : [];
    const cheapestLinks = Array.isArray(g.cheapest_links) ? g.cheapest_links : [];
    const tierBreakdown = Array.isArray(g.ld_tier_breakdown) ? g.ld_tier_breakdown : [];
    const confLvl = g.confidence_level || "baixa";
    const confScore = g.confidence_score ?? 0;
    const confCls = confLvl === "alta" ? "tag-profit" : confLvl === "media" ? "tag-gold" : "";
    const statusLbl = st => {
      if (st === "sumiu_rapido") return '<span class="tag tag-profit">Vendeu rápido</span>';
      if (st === "sumiu") return '<span class="tag tag-info">Saiu do ar</span>';
      if (st === "encalhada") return '<span class="tag tag-danger">Encalhada</span>';
      return '<span class="tag">Ativa</span>';
    };
    const tierBadgeCls = t => {
      if (t === "SSS") return "tag-gold";
      if (t === "SS" || t === "S+") return "tag-profit";
      if (t === "S" || t === "A") return "tag-accent";
      return "";
    };
    const tierChipsHtml = tierBreakdown.length
      ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px">${tierBreakdown.map(tb => `<span class="tag ${tierBadgeCls(tb.tier)}">${esc(tb.tier)} • ${esc(tb.ld)}</span>`).join("")}</div>`
      : "";
    const cheapestHtml = cheapestLinks.length
      ? `<div style="margin-bottom:10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:rgba(255,255,255,0.02)">
          <div style="font-size:11.5px;font-weight:600;color:var(--text-secondary);margin-bottom:4px">
            Menores Preços Reais da Faixa (${g.qty_floor_usd != null ? fmtUSD(g.qty_floor_usd) : "—"} base • ${g.qty_floor_samples ?? 0} amostras)
          </div>
          ${cheapestLinks.map((c, idx) => {
            const cu = safeUrl(c.url);
            return `
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;${idx < cheapestLinks.length - 1 ? "border-bottom:1px solid var(--border);" : ""}font-size:11.5px">
                <div style="min-width:0;flex:1">
                  <strong class="num">${fmtUSD(c.price_usd)}</strong> <span class="muted">${esc(c.plataforma)} • ${c.qtd_lds}LD</span>
                  <div class="muted" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(c.title || "")}</div>
                </div>
                ${cu ? `<a class="btn btn-sm" href="${esc(cu)}" target="_blank" rel="noopener">${ico("external", 11)} Ver</a>` : ""}
              </div>`;
          }).join("")}
        </div>`
      : "";
    const compsHtml = comps.length
      ? comps.map(c => {
          const cu = safeUrl(c.url);
          return `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid var(--border);font-size:12px">
              <div style="min-width:0;flex:1">
                <div><strong class="num">${fmtUSD(c.price_usd)}</strong> <span class="muted">${esc(c.plataforma)} • ${c.qtd_lds}LD</span> ${statusLbl(c.status)}${c.days_alive ? ` <span class="muted">${Math.round(c.days_alive)}d</span>` : ""}</div>
                <div class="muted" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(c.title || "")}</div>
              </div>
              ${cu ? `<a class="btn btn-sm" href="${esc(cu)}" target="_blank" rel="noopener">${ico("external", 12)} Ver</a>` : ""}
            </div>`;
        }).join("")
      : `<div class="muted" style="font-size:12px">Aguardando primeira coleta v3 da Eldorado/PA para exibir concorrentes diretos.</div>`;

    const simHtml = (a.resale_sim && a.resale_sim.length)
      ? `<div class="sim-grid">${a.resale_sim.map(s => `
          <div class="sim-cell ${s.platform === "Eldorado" ? "best" : ""}">
            <div style="font-size:11.5px;color:var(--text-secondary)">${esc(s.platform)} (${s.fee_pct}%)</div>
            <div class="num" style="font-size:15px;font-weight:700;color:${(s.profit_brl ?? 0) >= 0 ? "var(--sem-profit)" : "var(--sem-danger)"};margin-top:2px">
              ${s.profit_brl != null ? ((s.profit_brl >= 0 ? "+" : "") + fmtBRL(s.profit_brl)) : fmtBRL(s.net_brl)}
            </div>
            <div class="muted num" style="font-size:11px">Líq. ${fmtBRL(s.net_brl)}${s.roi_pct != null ? ` (${s.roi_pct}%)` : ""}</div>
          </div>`).join("")}</div>`
      : `<div class="muted">Sem estimativa de revenda internacional para esta faixa.</div>`;

    const histHtml = (a.price_history && a.price_history.length)
      ? a.price_history.map(h => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px solid var(--border);font-size:12px">
            <span class="muted">${esc(h.registrado_em || "—")} • ${esc(shortOrigin(h.origem || ""))}</span>
            <strong class="num">${fmtBRL(h.preco_brl)}</strong>
          </div>`).join("")
      : `<div class="muted">Sem variações anteriores de preço.</div>`;

    const sellerHtml = (a.seller_accounts && a.seller_accounts.length)
      ? a.seller_accounts.map(s => `
          <div class="seller-acc-row" data-aid="${s.id}" style="display:flex;justify-content:space-between;gap:8px;padding:5px 6px;border-radius:6px;cursor:pointer;font-size:12px">
            <span><strong>${s.qtd_lds || "?"} LDs</strong> • ${esc((s.lds_texto || "").slice(0, 44))}</span>
            <span class="num" style="color:var(--text-secondary);white-space:nowrap">${fmtBRL(s.preco_brl)}</span>
          </div>`).join("")
      : `<div class="muted">Nenhuma outra oferta registrada desse vendedor.</div>`;

    const bodyHtml = `
      <div class="drawer-head">
        <div style="min-width:0">
          <div class="meta-row">
            <span class="tag ${a.tem_lucifer ? "tag-gold" : ""}">${a.qtd_lds != null ? a.qtd_lds + " LDs" : "LDs"}${a.tier_max ? " • " + esc(a.tier_max) : ""}</span>
            <span class="tag">${esc(a.servidor)}</span>
            <span class="tag">${esc(a.estagio)}</span>
            ${isSold ? `<span class="tag ${String(a.vendido_motivo || "").startsWith("sem_repost_") ? "tag-info" : "tag-profit"}">${String(a.vendido_motivo || "").startsWith("sem_repost_") ? "Vendida (sem repost)" : "Vendida"}</span>` : isExp ? '<span class="tag">Expirada (&gt;7d)</span>' : ""}
          </div>
          <h2 class="drawer-title">${fmtBRL(a.preco_brl)}${g.realistic_usd ? ` → ~${fmtUSD(g.realistic_usd)} G2G` : ""}</h2>
        </div>
        <button class="btn btn-icon btn-sm" id="btn-close-drawer" type="button">${ico("x")}</button>
      </div>

      <div class="drawer-body">
        <div class="drawer-actions">
          ${url ? `<a class="btn btn-primary btn-sm" href="${esc(url)}" target="_blank" rel="noopener">${ico("external")} Abrir Post</a>` : ""}
          ${zap ? `<a class="btn btn-profit btn-sm" href="${esc(zap)}" target="_blank" rel="noopener">${ico("message")} Chamar Zap</a>` : ""}
          ${isWpp ? `<button class="btn btn-sm" id="btn-drw-lupa" type="button">${ico("copy")} Copiar Lupa</button>` : ""}
          ${!isSold ? `<button class="btn btn-sm ${isWatch ? "btn-primary" : ""}" id="btn-drw-watch" type="button">${ico(isWatch ? "starFill" : "star", 13)} ${isWatch ? "Em Análise" : "Adicionar em Análise"}</button>` : ""}
          ${!isSold ? `<button class="btn btn-sm" id="btn-drw-buy" type="button">${ico("briefcase")} Comprei (Estoque)</button>` : ""}
          ${isSold
            ? `<button class="btn btn-sm" id="btn-drw-reopen" type="button">${ico("history")} Reabrir</button>`
            : `<button class="btn btn-profit btn-sm" id="btn-drw-sold" type="button">${ico("check")} Marcar Vendida</button>`}
        </div>

        <div class="drawer-section">
          <h3 class="drawer-sec-title">LDs &amp; Runas</h3>
          <div style="font-size:13.5px;font-weight:500;margin-bottom:6px">${esc(a.lds_texto || "—")}</div>
          <div class="muted" style="font-size:12px">
            ${a.swift_max ? `<strong>Swift Max ${a.swift_max}</strong> • ` : ""}${esc(a.runas_speed || "Sem runas informadas")}
            ${a.pvp_extras ? `<br>${esc(a.pvp_extras)}` : ""}
          </div>
        </div>

        <div class="drawer-section">
          <h3 class="drawer-sec-title">Simulador Líquido Real Nubank (US$ ${Number(a.fx_usd || 5.6).toFixed(2)})</h3>
          ${a.cost_total_brl != null ? `<div class="muted" style="font-size:12px;margin-bottom:8px">Custo estimado na compra: <strong>${fmtBRL(a.cost_total_brl)}</strong> (${a.mid_incluso ? "mid incluso" : `inclui ${fmtBRL(a.mid_fee_brl)} mid`}) • Ref. BR: ${esc(a.vs_mercado || "—")}</div>` : ""}
          ${simHtml}
        </div>

        <div class="drawer-section" id="drawer-v3-comps">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
            <h3 class="drawer-sec-title" style="margin:0">Concorrentes Reais (Eldorado + PA)</h3>
            <span class="tag ${confCls}">Confiança ${confLvl.toUpperCase()} (${confScore}%)</span>
          </div>
          <div class="muted" style="font-size:11.5px;margin-bottom:8px">
            Score LDs: <strong style="color:var(--text-primary)">${g.ld_quality_score != null ? Number(g.ld_quality_score).toFixed(2) : "—"}</strong>
            ${g.qty_floor_usd != null ? ` &bull; Menor faixa: <strong style="color:var(--sem-gold)">${fmtUSD(g.qty_floor_usd)}</strong>` : ""}
            ${g.swift_base100 != null ? ` &bull; Swift Base 100: <strong style="color:var(--text-primary)">+${g.swift_base100}</strong>` : ""}
            ${g.collab_orig_count ? ` &bull; Collabs orig.: <strong style="color:var(--sem-gold)">${g.collab_orig_count}</strong>` : ""}
            &bull; Amostras: <strong style="color:var(--text-primary)">${g.comps_count ?? 0}</strong>
          </div>
          ${tierChipsHtml}
          ${cheapestHtml}
          ${compsHtml}
        </div>

        <div class="drawer-section">
          <h3 class="drawer-sec-title">Vendedor (${esc(a.vendedores || "—")}) • ${esc(shortOrigin(a.origens || ""))}</h3>
          <div class="muted" style="font-size:11.5px;margin-bottom:8px">Visto ${a.vezes_visto}× • 1ª vez: ${esc(a.primeira_vez_visto)} • Última: ${esc(a.ultima_vez_visto)}</div>
          <div style="font-size:12px;font-weight:600;color:var(--text-secondary);margin-bottom:4px">Outras contas deste vendedor:</div>
          ${sellerHtml}
        </div>

        <div class="drawer-section">
          <h3 class="drawer-sec-title">Histórico de Preços</h3>
          ${histHtml}
        </div>

        ${renderAdGeneratorSection(a)}
      </div>
    `;
    openShell(bodyHtml);
    bindAdGenerator();

    document.querySelectorAll(".seller-acc-row").forEach(el => {
      el.onmouseenter = () => { el.style.background = "var(--bg-hover)"; };
      el.onmouseleave = () => { el.style.background = "transparent"; };
      el.onclick = () => openAccountDrawer(Number(el.dataset.aid), opts);
    });

    const lupaBtn = document.getElementById("btn-drw-lupa");
    if (lupaBtn) {
      const q = (a.lds_texto && !a.lds_texto.includes("ver album")) ? a.lds_texto.split("+")[0].trim().slice(0, 40) : (a.vendedores || "");
      lupaBtn.onclick = () => copyText(q, "Trecho p/ lupa");
    }

    const soldBtn = document.getElementById("btn-drw-sold");
    if (soldBtn) {
      soldBtn.onclick = async () => {
        soldBtn.disabled = true;
        try {
          await apiJson("/api/mark-sold", "POST", { id: a.id, motivo: "manual" });
          showToast("Conta marcada como vendida!");
          closeDrawer();
          if (_onActionCallback) await _onActionCallback({ type: "refresh" });
        } catch (err) {
          showToast("Erro: " + err.message, true);
          soldBtn.disabled = false;
        }
      };
    }

    const reopenBtn = document.getElementById("btn-drw-reopen");
    if (reopenBtn) {
      reopenBtn.onclick = async () => {
        reopenBtn.disabled = true;
        try {
          await apiJson("/api/reopen", "POST", { id: a.id });
          showToast("Conta reaberta!");
          closeDrawer();
          if (_onActionCallback) await _onActionCallback({ type: "refresh" });
        } catch (err) {
          showToast("Erro: " + err.message, true);
          reopenBtn.disabled = false;
        }
      };
    }

    const watchBtn = document.getElementById("btn-drw-watch");
    if (watchBtn) {
      watchBtn.onclick = async () => {
        watchBtn.disabled = true;
        try {
          if (_onActionCallback) {
            const res = await _onActionCallback({ type: "toggle_watchlist", id: a.id });
            if (typeof res === "boolean") {
              isWatch = res;
              watchBtn.classList.toggle("btn-primary", isWatch);
              watchBtn.innerHTML = `${ico(isWatch ? "starFill" : "star", 13)} ${isWatch ? "Em Análise" : "Adicionar em Análise"}`;
            }
          }
        } finally {
          watchBtn.disabled = false;
        }
      };
    }

    const buyBtn = document.getElementById("btn-drw-buy");
    if (buyBtn) {
      buyBtn.onclick = async () => {
        closeDrawer();
        if (_onActionCallback) await _onActionCallback({ type: "prefill_inventory", account: a });
      };
    }
  } catch (err) {
    openShell(`
      <div class="drawer-head">
        <h2 class="drawer-title">Erro ao carregar conta #${anuncioId}</h2>
        <button class="btn btn-icon btn-sm" id="btn-close-drawer" type="button">${ico("x")}</button>
      </div>
      <div class="drawer-body"><div class="tag tag-danger">${esc(err.message)}</div></div>
    `);
  }
}

export function openAdGeneratorDrawer(invItem) {
  openShell(`
    <div class="drawer-head">
      <div>
        <div class="meta-row">
          <span class="tag tag-gold">${invItem.qtd_lds || "?"} LDs</span>
          <span class="tag">${esc(invItem.servidor || "Global")}</span>
        </div>
        <h2 class="drawer-title">Anúncios Prontos — ${esc(invItem.lds_texto || invItem.titulo || "")}</h2>
      </div>
      <button class="btn btn-icon btn-sm" id="btn-close-drawer" type="button">${ico("x")}</button>
    </div>
    <div class="drawer-body">
      <div class="drawer-section">
        <div class="muted" style="font-size:12px">
          Preços listados: PA <strong>${fmtUSD(invItem.preco_pa_usd)}</strong> • Eldorado <strong>${fmtUSD(invItem.preco_eldorado_usd)}</strong> • G2G <strong>${fmtUSD(invItem.preco_g2g_usd)}</strong><br>
          E-mail dedicado: <strong>${esc(invItem.email_dedicado || "não informado")}</strong>
        </div>
      </div>
      ${renderAdGeneratorSection(invItem)}
    </div>
  `);
  bindAdGenerator();
}
