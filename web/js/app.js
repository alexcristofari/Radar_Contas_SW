/** Ponto de entrada do frontend modular (roteador, atalhos Ctrl+K, sidebar e auto-refresh 30s). */
import { apiJson, esc, showToast } from "./api.js";
import { ico } from "./icons.js";
import { closeDrawer, initDrawer, openAccountDrawer, openAdGeneratorDrawer } from "./components/drawer.js";
import { createOppState, renderOpportunities } from "./views/opportunities.js";
import { renderWatchlistView } from "./views/watchlist.js";
import { renderInventoryView } from "./views/inventory.js";
import { renderMarketView } from "./views/market.js";
import { renderSystemView } from "./views/system.js";

const appState = {
  view: "opportunities",
  search: "",
  payload: null,
  opp: createOppState(),
  watch: { showManual: false, editId: null, scanningId: null, filterStatus: "active" },
  inv: { showForm: false, editId: null, sellId: null, preset: null, expandedCompsId: null },
  market: { subTab: "ld", srvTab: "Global", floorSrv: "Global", metaSort: "valor_score", metaFilter: "all", expandedFloorKey: null, showManualPa: false },
};
let dashboardInFlight = false;
let mutationSeq = 0;
const inFlightStars = new Set();

function applyWatchlistResponse(res) {
  if (!appState.payload || !res) return;
  mutationSeq += 1;
  appState.payload.watchlist = res.items || [];
  appState.payload.watchlist_ids = res.watchlist_ids || [];
  if (res.buyer_profile) appState.payload.buyer_profile = res.buyer_profile;
  const idSet = new Set(appState.payload.watchlist_ids);
  for (const a of (appState.payload.accounts || [])) {
    a.in_watchlist = idSet.has(a.id);
  }
}

async function toggleWatchlist(aid) {
  const numAid = Number(aid);
  if (!numAid || inFlightStars.has(numAid)) return null;
  inFlightStars.add(numAid);
  mutationSeq += 1;

  const acc = (appState.payload?.accounts || []).find(x => x.id === numAid);
  const prevWatch = Boolean(acc?.in_watchlist);
  const nextWatch = !prevWatch;
  if (appState.payload) {
    if (acc) acc.in_watchlist = nextWatch;
    const prevIds = new Set(appState.payload.watchlist_ids || []);
    if (nextWatch) prevIds.add(numAid);
    else prevIds.delete(numAid);
    appState.payload.watchlist_ids = Array.from(prevIds);
  }
  renderActiveView();

  try {
    const res = await apiJson("/api/watchlist/toggle", "POST", { anuncio_id: numAid });
    applyWatchlistResponse(res);
    const label = (res.item?.titulo || acc?.lds_texto || `#${numAid}`).slice(0, 48);
    showToast(res.action === "added" ? `Adicionada em Em Análise: ${label}` : `Removida de Em Análise: ${label}`);
    return res.action === "added";
  } catch (err) {
    mutationSeq += 1;
    if (appState.payload) {
      if (acc) acc.in_watchlist = prevWatch;
      const revIds = new Set(appState.payload.watchlist_ids || []);
      if (prevWatch) revIds.add(numAid);
      else revIds.delete(numAid);
      appState.payload.watchlist_ids = Array.from(revIds);
    }
    showToast("Erro: " + err.message, true);
    return prevWatch;
  } finally {
    inFlightStars.delete(numAid);
    renderActiveView();
  }
}

function mountStaticIcons() {
  document.getElementById("brand-icon").innerHTML = ico("bolt", 17);
  document.getElementById("btn-collapse-sidebar").innerHTML = ico("sidebar", 15);
  document.getElementById("btn-mobile-menu").innerHTML = ico("menu", 17);
  document.getElementById("search-icon-slot").innerHTML = ico("search", 15);
  document.getElementById("btn-refresh-now").innerHTML = `${ico("refresh", 14)} Atualizar`;
  document.querySelectorAll("[data-ico]").forEach(el => {
    el.innerHTML = ico(el.dataset.ico, 16);
  });
}

function updateChrome() {
  const p = appState.payload;
  if (!p) return;
  const k = p.kpis || {};
  const inv = p.inventory_summary || {};
  const watchActive = (p.watchlist || []).filter(w => w.status === "avaliando" || w.status === "negociando").length;
  document.getElementById("nav-cnt-opp").textContent = String(k.total ?? 0);
  const wBadge = document.getElementById("nav-cnt-watch");
  if (wBadge) wBadge.textContent = String(watchActive);
  document.getElementById("nav-cnt-inv").textContent = String(inv.em_estoque ?? 0);
  document.getElementById("nav-cnt-sold").textContent = String(k.vendidas ?? 0);
  document.getElementById("nav-cnt-quar").textContent = String((p.quarantine || []).length);
  document.getElementById("fx-usd").textContent = `R$ ${Number(p.fx_usd || 5.6).toFixed(2).replace(".", ",")}`;
  const tsShort = String(p.generated_at || "").split(" ").pop() || "--:--";
  document.getElementById("live-text").textContent = `Ao vivo • ${tsShort}`;

  document.querySelectorAll("#nav-list .nav-item").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.nav === appState.view);
  });
}

function renderActiveView() {
  const root = document.getElementById("view-root");
  if (!appState.payload) {
    root.innerHTML = '<div class="empty-state">Carregando dados do Radar SW...</div>';
    return;
  }
  updateChrome();

  const handlers = {
    rerender: () => renderActiveView(),
    refresh: () => loadDashboard(false),
    onOpenAccount: id => openAccountDrawer(id, { isWatch: (appState.payload?.watchlist_ids || []).includes(id) }),
    onOpenAdGen: item => openAdGeneratorDrawer(item),
    onToggleWatchlist: aid => toggleWatchlist(aid),
    onWatchlistSync: res => {
      applyWatchlistResponse(res);
      renderActiveView();
    },
    onBuyFromWatchlist: w => {
      appState.inv = {
        showForm: true,
        editId: null,
        sellId: null,
        preset: {
          anuncio_id: w.anuncio_id || null,
          qtd_lds: w.qtd_lds,
          servidor: w.servidor || "Global",
          lds_texto: w.lds_texto || "",
          custo_compra_brl: w.preco_efetivo_brl || "",
          custo_mid_brl: w.mid_fee_brl || 0,
        },
      };
      appState.view = "inventory";
      renderActiveView();
    },
    onFilterOppFromMarket: (ldVal, srvOrLatam) => {
      appState.opp.lds = ldVal;
      if (srvOrLatam === "LATAM") {
        appState.opp.showLatam = true;
        appState.opp.orig = "LATAM";
        appState.opp.srv = "";
      } else {
        appState.opp.srv = srvOrLatam === "Todos" ? "" : srvOrLatam;
      }
      appState.view = "opportunities";
      renderActiveView();
    },
    onFilterVendor: vendedor => {
      appState.search = String(vendedor || "");
      const inp = document.getElementById("global-search");
      if (inp) inp.value = appState.search;
      appState.view = "opportunities";
      renderActiveView();
    },
    onFilterLdFromMeta: ldName => {
      appState.search = String(ldName || "");
      const inp = document.getElementById("global-search");
      if (inp) inp.value = appState.search;
      appState.view = "opportunities";
      renderActiveView();
    },
  };

  if (appState.view === "opportunities") {
    renderOpportunities(root, appState.payload, appState.opp, appState.search, handlers);
  } else if (appState.view === "watchlist") {
    renderWatchlistView(root, appState.payload, appState.watch, handlers);
  } else if (appState.view === "inventory") {
    renderInventoryView(root, appState.payload, appState.inv, handlers);
  } else if (appState.view === "market") {
    renderMarketView(root, appState.payload, appState.market, handlers);
  } else {
    renderSystemView(root, appState.payload, handlers);
  }
}

function isFormBusy() {
  return Boolean(
    appState.inv.showForm ||
    appState.inv.sellId ||
    appState.opp.popoverOpen ||
    appState.market.showManualPa ||
    appState.watch.showManual ||
    appState.watch.editId ||
    appState.watch.scanningId ||
    inFlightStars.size > 0 ||
    document.querySelector(".opp-table:hover")
  );
}

async function loadDashboard(silent = false) {
  if (dashboardInFlight) return;
  dashboardInFlight = true;
  const seqAtStart = mutationSeq;
  try {
    const data = await apiJson("/api/dashboard");
    if (mutationSeq !== seqAtStart) return;
    appState.payload = data;
    document.getElementById("live-dot")?.classList.remove("stale");
    if (!silent || !isFormBusy()) {
      renderActiveView();
    } else {
      updateChrome();
    }
  } catch (err) {
    document.getElementById("live-dot")?.classList.add("stale");
    if (!silent) showToast("Falha ao carregar dashboard: " + err.message, true);
  } finally {
    dashboardInFlight = false;
  }
}

function boot() {
  mountStaticIcons();

  initDrawer(async action => {
    if (action.type === "refresh") {
      await loadDashboard(false);
    } else if (action.type === "toggle_watchlist") {
      return await toggleWatchlist(action.id);
    } else if (action.type === "prefill_inventory" && action.account) {
      const a = action.account;
      appState.inv = {
        showForm: true,
        editId: null,
        sellId: null,
        preset: {
          anuncio_id: a.id,
          qtd_lds: a.qtd_lds,
          servidor: a.servidor,
          lds_texto: a.lds_texto,
          custo_compra_brl: a.preco_brl || "",
          custo_mid_brl: a.mid_fee_brl || 0,
        },
      };
      appState.view = "inventory";
      renderActiveView();
    }
  });

  document.querySelectorAll("#nav-list .nav-item").forEach(btn => {
    btn.onclick = () => {
      appState.view = btn.dataset.nav;
      document.getElementById("app-shell").classList.remove("mobile-nav-open");
      renderActiveView();
    };
  });

  document.getElementById("btn-collapse-sidebar").onclick = () => {
    document.getElementById("app-shell").classList.toggle("sidebar-collapsed");
  };
  document.getElementById("btn-mobile-menu").onclick = () => {
    document.getElementById("app-shell").classList.toggle("mobile-nav-open");
  };
  document.getElementById("btn-refresh-now").onclick = () => {
    loadDashboard(false);
    showToast("Painel atualizado.");
  };

  const searchInp = document.getElementById("global-search");
  searchInp.oninput = e => {
    appState.search = e.target.value;
    if (appState.view !== "opportunities") appState.view = "opportunities";
    renderActiveView();
  };

  window.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      searchInp.focus();
      searchInp.select();
    } else if (e.key === "Escape") {
      if (appState.opp.popoverOpen) {
        appState.opp.popoverOpen = false;
        renderActiveView();
      }
      closeDrawer();
    }
  });

  document.addEventListener("click", e => {
    if (appState.opp.popoverOpen && !e.target.closest("#opp-popover") && !e.target.closest("#btn-adv-filters")) {
      appState.opp.popoverOpen = false;
      renderActiveView();
    }
  });

  renderActiveView();
  loadDashboard(false);
  setInterval(() => loadDashboard(true), 60000);
}

boot();
