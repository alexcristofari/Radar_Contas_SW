/** Visão 4: Sistema & Quarentena (Saúde do notebook 24/7, Auto-Deploy e Quarentena priorizada). */
import { apiJson, esc, safeUrl, shortOrigin, showToast } from "../api.js";
import { ico } from "../icons.js";

function quarantinePriority(q) {
  const hay = `${q.texto_bruto || ""} ${q.motivo || ""}`.toLowerCase();
  if (/lucif/.test(hay)) return 0;
  if (/multi_conta/.test(hay)) return 1;
  if (/\b(?:[5-9]|1\d)\s*lds?\b/.test(hay)) return 2;
  return 3;
}

export function renderSystemView(root, payload, handlers) {
  const st = payload.server_status || {};
  const ad = st.autodeploy_last_run || {};
  const qList = (payload.quarantine || []).slice().sort((a, b) => quarantinePriority(a) - quarantinePriority(b) || b.id - a.id);
  const is24hRunning = Boolean(st.wpp_sweep_24h_requested_at) || String(st.wpp_live_status || "").startsWith("sweep_24h");

  root.innerHTML = `
    <div class="view-head">
      <div>
        <h1 class="view-title">Sistema &amp; Quarentena</h1>
        <p class="view-sub">Telemetria do servidor 24/7 e triagem de posts fora do padrão</p>
      </div>
      <div class="toolbar-group">
        <a class="btn" href="/excel" download="sw_contas_fb.xlsx">${ico("download")} Baixar Excel</a>
        <button class="btn" id="btn-sys-sweep24" type="button" ${is24hRunning ? "disabled" : ""}>${ico("refresh")} ${is24hRunning ? "Auditoria 24h na fila..." : "Varredura 24h Agora"}</button>
        <button class="btn btn-primary" id="btn-sys-deploy" type="button">${ico("refresh")} Forçar Auto-Deploy</button>
      </div>
    </div>

    <div class="stat-strip cols-4">
      <div class="stat-card">
        <div class="stat-label">WhatsApp Ao Vivo</div>
        <div class="stat-value" style="font-size:15px;color:var(--sem-profit)">${esc(st.wpp_live_heartbeat || "—")}</div>
        <div class="stat-note">Última coleta: ${esc(st.wpp_last_scan || "—")}</div>
        <div class="stat-note" style="margin-top:3px">Auditoria 24h: ${is24hRunning ? "Em andamento / na fila..." : esc(st.wpp_last_24h_sweep_ts || "Diária às 03:30")}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Facebook Multi-Grupos</div>
        <div class="stat-value" style="font-size:15px">${esc(st.fb_last_scan || "—")}</div>
        <div class="stat-note">Ciclo incremental a cada 20 min</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Último Auto-Deploy</div>
        <div class="stat-value" style="font-size:15px;color:${ad.status === "rollback" ? "var(--sem-danger)" : "var(--sem-info)"}">${esc((ad.new_sha || ad.old_sha || "—").slice(0, 7))} (${esc(ad.status || "—")})</div>
        <div class="stat-note">${esc(ad.ts || "—")}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Base no Banco &amp; IA</div>
        <div class="stat-value">${st.total_contas ?? payload.kpis?.total ?? 0}</div>
        <div class="stat-note">${st.total_vendidas ?? 0} vendidas • ${st.total_expiradas ?? 0} expiradas</div>
        <div class="stat-note" style="margin-top:4px;color:${st.gemini_configured ? "var(--sem-profit)" : "var(--text-muted)"}">${st.gemini_configured ? `IA Gemini: Ativa (${esc(st.gemini_model || "gemini-3.5-flash-lite")})${st.ai_parser_stats ? ` • ${st.ai_parser_stats.api_calls || 0} chamadas / ${st.ai_parser_stats.cache_hits || 0} cache` : ""}` : "IA Gemini: Inativa"}</div>
      </div>
    </div>

    <div class="surface-panel" id="sys-discord-panel" style="margin-bottom:16px;padding:14px 16px">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px">
        <div style="min-width:240px;flex:1">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <strong style="font-size:14px">Discord &bull; Modo Sniper Puro</strong>
            <span class="tag ${st.discord_configured ? "tag-profit" : "tag-danger"}">${st.discord_configured ? "Webhook ativo" : "Webhook não configurado"}</span>
          </div>
          <div class="muted" style="font-size:12px;margin-top:4px">
            Só notifica com <code>@everyone</code> quando for Sniper real (Global/EU, &le; R$ 1.000, post &le; 24h, lucro líquido real Nubank &ge; R$ 500–600). Contas comuns ficam em silêncio.
          </div>
          <div class="muted" style="font-size:11.5px;margin-top:6px">
            Último envio: <strong style="color:var(--text-primary)">${esc(st.discord_last_sent_ts || "Nenhum ainda")}</strong> &bull;
            Snipers enviados: <strong style="color:var(--text-primary)">${st.discord_sniper_sent_total ?? 0}</strong>
            ${st.discord_last_error ? `<div style="color:var(--sem-danger);margin-top:4px">Último erro: ${esc(st.discord_last_error)}</div>` : ""}
          </div>
        </div>
        <div class="toolbar-group">
          <button class="btn btn-sm" id="btn-discord-cfg-toggle" type="button">${ico("sliders", 13)} Configurar Webhook</button>
          <button class="btn btn-sm btn-profit" id="btn-discord-test" type="button" ${st.discord_configured ? "" : "disabled"}>${ico("message", 13)} Testar Discord Agora</button>
        </div>
      </div>
      <div id="discord-cfg-box" class="hidden" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--border);display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end">
        <div class="field" style="flex:1;min-width:260px">
          <label>URL do Webhook do Discord (salvo no .env do notebook)</label>
          <input id="f-discord-webhook" type="password" placeholder="https://discord.com/api/webhooks/..." autocomplete="off">
        </div>
        <button class="btn btn-sm btn-primary" id="btn-discord-save" type="button">${ico("check", 13)} Salvar Webhook</button>
      </div>
    </div>

    <div class="surface-panel">
      <div style="padding:12px 14px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center">
        <strong>Quarentena Priorizada (${qList.length})</strong>
        <span class="muted" style="font-size:12px">Itens com Lúcifer, multi-conta ou 5+ LDs aparecem no topo</span>
      </div>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>Prioridade / Motivo</th><th>Origem &amp; Vendedor</th><th>Texto Bruto</th><th class="num">Link</th></tr>
          </thead>
          <tbody>
            ${qList.length ? qList.map(q => {
              const prio = quarantinePriority(q);
              const prioTag = prio === 0
                ? '<span class="tag tag-gold">Lúcifer</span>'
                : prio === 1
                ? '<span class="tag tag-accent">Multi-conta</span>'
                : prio === 2
                ? '<span class="tag tag-info">5+ LDs</span>'
                : '<span class="tag">Normal</span>';
              const link = safeUrl(q.link_post);
              return `
                <tr>
                  <td>${prioTag}<div class="price-sub">${esc(q.motivo || "—")}</div></td>
                  <td><div>${esc(q.vendedor || "—")}</div><div class="price-sub">${esc(shortOrigin(q.origem || ""))} • ${esc(q.data_post || q.coletado_em || "")}</div></td>
                  <td><div class="ld-line" title="${esc(q.texto_bruto)}">${esc(q.texto_bruto)}</div></td>
                  <td class="num">${link ? `<a class="btn btn-sm" href="${esc(link)}" target="_blank" rel="noopener">${ico("external", 12)} Abrir</a>` : '<span class="muted">—</span>'}</td>
                </tr>`;
            }).join("") : `<tr><td colspan="4"><div class="empty-state">Quarentena vazia!</div></td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btn-sys-sweep24").onclick = async () => {
    const btn = document.getElementById("btn-sys-sweep24");
    btn.disabled = true;
    try {
      await apiJson("/api/wpp-sweep-24h", "POST", {});
      showToast("Varredura 24h agendada! O coletor inicia em até ~35s.");
      handlers.refresh();
    } catch (err) {
      showToast("Erro: " + err.message, true);
      btn.disabled = false;
    }
  };

  document.getElementById("btn-sys-deploy").onclick = async () => {
    const btn = document.getElementById("btn-sys-deploy");
    btn.disabled = true;
    try {
      await apiJson("/api/deploy", "POST", {});
      showToast("Auto-Deploy iniciado em segundo plano!");
      setTimeout(() => handlers.refresh(), 5000);
    } catch (err) {
      showToast("Erro: " + err.message, true);
      btn.disabled = false;
    }
  };

  const btnCfgToggle = document.getElementById("btn-discord-cfg-toggle");
  const cfgBox = document.getElementById("discord-cfg-box");
  if (btnCfgToggle && cfgBox) {
    btnCfgToggle.onclick = () => {
      cfgBox.classList.toggle("hidden");
    };
  }
  const btnDiscSave = document.getElementById("btn-discord-save");
  if (btnDiscSave) {
    btnDiscSave.onclick = async () => {
      const val = (document.getElementById("f-discord-webhook")?.value || "").trim();
      if (!val) return showToast("Cole a URL do Webhook do Discord.", true);
      btnDiscSave.disabled = true;
      try {
        await apiJson("/api/config/discord", "POST", { webhook_url: val });
        showToast("Webhook do Discord salvo no notebook!");
        await handlers.refresh();
      } catch (err) {
        showToast("Erro ao salvar webhook: " + err.message, true);
        btnDiscSave.disabled = false;
      }
    };
  }
  const btnDiscTest = document.getElementById("btn-discord-test");
  if (btnDiscTest) {
    btnDiscTest.onclick = async () => {
      btnDiscTest.disabled = true;
      try {
        const res = await apiJson("/api/discord/test", "POST", {});
        showToast(`Teste enviado ao Discord (HTTP ${res.http_status})!`);
        await handlers.refresh();
      } catch (err) {
        showToast("Erro no teste Discord: " + err.message, true);
        btnDiscTest.disabled = false;
        await handlers.refresh();
      }
    };
  }
}
