# Plano de Evolução & Autonomia Total — Radar de Contas SW

Este roadmap orienta a evolução contínua do **Radar de Contas SW** com foco em **autonomia total 24/7 ("zero babá")** e **maior lucro real em contas de 5–8+ LDs**.

---

## Status Geral (Atualizado em 06/12/2026)

| Pacote | Itens | Status |
| :--- | :--- | :--- |
| **Pacote 1 — Auto-Cura 24/7** | `sw_watchdog.py` (auto-cura WPP/FB/Web + limpeza de zumbis), Backup diário SQLite (`dados/backups/`, 7 dias), Câmbio diário automático (`open.er-api.com`) | ✅ **Concluído em produção** |
| **Pacote 2 — Inteligência & Captura** | Links diretos clicáveis no Facebook (`100%` via `set=pcb/gm` + hover), Margem G2G calibrada (Servidor + Lúcifer/Tier S + Swift 225+), Multi-grupos BR + LATAM (`fb_groups.json`) + moedas ES/USD | ✅ **Concluído em produção** |
| **Upgrade Extra — Latência & Multi-Contas** | **WhatsApp Modo Ao Vivo (`sw_wpp_live.py`, ~35s)**, **Divisor universal multi-contas em 3 camadas (`sw_parser.py`)**, fim do grude de rajadas no WPP, re-alerta `♻️ Repost` e toggle **Inéditas / Reposts** no HTML | ✅ **Concluído em produção** |
| **Pacote 2.5 — Motor de ROI & Filtros HTML** | Calibração com **mid na compra + spread saque (`0,8536×`) + estágio**, faixas `2 LD Lúcifer / 3 LD / 9+ LD`, trava anti-ruído e aba/filtros **💰 Melhor ROI** no `radar_sw.html` | ✅ **Concluído (pronto p/ deploy no note)** |
| **Pacote 3 — Quarentena & ROI Real** | **Aba "Meu Estoque & ROI Real" (`meu_estoque` + `/api/inventory/*` + calibração por vendas reais)** ✅ **Concluído**; Alerta de "quase-perdidos" na Quarentena (`5+ LDs` / `Lúcifer`) + filtro de revendedores 🔜 **Próximo** |
| **Pacote 4 — Escala, Mobilidade & Deploy** | Auto-Deploy GitOps no notebook (`sw_autodeploy.py` + `Ativar_AutoDeploy.bat` + `POST /api/deploy`) ✅ **Concluído**; Tailscale (4G), grupos LATAM privados (`24k`), auditoria semanal da Quarentena e pisos G2G 📋 **Planejado** |

---

## Arquitetura Alvo de Autonomia (2 Camadas)

```mermaid
flowchart LR
    A["Camada 1: Python 24/7 (Custo Zero)"] --> B["WhatsApp Ao Vivo (~35s) + FB Multi-Grupos (20 min)"]
    A --> C["Watchdog & Auto-Cura (a cada 2h)"]
    A --> D["Câmbio Diário + Backup SQLite (7d)"]
    A --> E["Alertas Discord + Painel HTML (:8080)"]
    F["Camada 2: Auditoria Agêntica (Periódica)"] --> G["Lê logs + Quarentena"]
    F --> H["Detecta mudança de DOM / novos padrões"]
    F --> I["Corrige parser/coletores + testa + reporta"]
```

---

## O que Já Foi Implementado (Base Sólida em Produção)

- [x] **Watchdog & Auto-Cura (`sw_watchdog.py`, `RadarSW_Watchdog` a cada 2h):** monitora `wpp_live_heartbeat`, `RadarSW_Web`, atraso >2,5h ou anomalia silenciosa no Facebook (`<=1` post por 3 ciclos), limpa locks órfãos/Chromes zumbis e só alerta no Discord se a auto-cura falhar.
- [x] **Câmbio Automático Diário:** atualiza `USD`, `EUR`, `MXN`, `COP`, `CLP`, `ARS`, `PEN` 1×/dia em `radar_meta`.
- [x] **Backup Diário Seguro:** `sqlite3.backup()` em `dados/backups/sw_mercado_YYYY-MM-DD.db` (rotação de 7 dias).
- [x] **Links Diretos 100% no Facebook:** captura imediata de `/groups/<id>/posts/<post_id>` via `set=pcb/gm` + fallback `hover()`, acelerando o incremental (`known_posts`) e liberando botão **Abrir** em 1 clique.
- [x] **Margem G2G Calibrada:** ajusta piso por servidor (`Global 1,0×`, `Europa 0,85×`, `Ásia 0,80×`), bônus Lúcifer/Tier S/Swift 225+ e selo visual (`🔥 Margem Alta` / `💰 Boa Margem` / `⚖️ Margem Apertada`).
- [x] **WhatsApp Modo Ao Vivo (`sw_wpp_live.py`):** 1 aba off-screen aberta 24/7 checando a barra lateral a cada 35s + reciclagem de Chrome a cada 6h.
- [x] **Divisor Universal Multi-Contas (3 camadas):** marcadores explícitos (inclusive `1️⃣..9️⃣`), máquina de estados por âncoras repetidas e sinalização `multi_conta_nao_dividida` na Quarentena.
- [x] **Reposts & Aba Recentes:** re-alerta automático (`♻️ Repost`) para contas quentes após 20h ou novo vendedor + toggle **Inéditas vs. Últimas Postadas / Reposts** no `radar_sw.html`.
- [x] **Motor de ROI Realista & Aba `💰 Melhor ROI` (`sw_db.py` + `sw_html.py`):** estima lucro líquido descontando taxa G2G + spread de saque (`0,8536×`) e taxa estimada de mid quando não incluso, ajusta por estágio (`Starter/Mid/Endgame`), cobre `2 LD Lúcifer`, `3 LD` e `9+ LDs`, aplica trava anti-ruído e entrega aba dedicada + ordenações/filtros de ROI no `radar_sw.html`.
- [x] **Precisão Cirúrgica, Vendidas 1-Clique, Só Brasil + Base LATAM e Gatilhos ≤ R$ 1.000:** bloqueia `Vio +202` como preço, bloqueia `20 LDs` pergaminhos e `186 6*` LATAM, limpa `lds_texto`, calibra alerta rígido `<= R$ 1.000`, implementa `✅ Vendida`/`↩ Reabrir` (`sw_web.py` + detecção diária de posts apagados no Facebook via `sw_watchdog.py`), botões `Zap`/`📋` e aba **`🌎 LATAM / Gringo`** separada para estudo.
- [x] **GitOps Auto-Deploy Automático (`sw_autodeploy.py` + `Ativar_AutoDeploy.bat` + `POST /api/deploy`):** o notebook consulta `origin/main` a cada 5 min (`RadarSW_AutoDeploy`) ou sob demanda via HTTP (`POST /api/deploy`), aplica `git pull --ff-only`, valida todos os módulos com `py_compile` (fazendo `git reset --hard` automático se houver erro), executa limpeza legada one-shot (`cleanup_legacy_bad_rows`), re-exporta HTML/Excel, reinicia seletivamente `RadarSW_WhatsApp` / `RadarSW_Web` e reporta no Discord.
- [x] **Aba `💼 Meu Estoque & ROI Real` + Auditoria de Produção (`sw_db.py` + `sw_web.py` + `sw_html.py` + `sw_parser.py`):** tabela SQLite `meu_estoque` (sem senhas), CRUD completo via `/api/inventory/*`, botão `💼` nas contas do Radar, estimativa automática por plataforma (`PlayerAuctions 18%`, `Eldorado 10%`, `G2G 12%`), registro de venda real + dias de giro + recalibração automática de piso (`>= 2` vendas/LD), calibração de `is_price_suspect` (preservando 4 LDs R\$ 90–130), filtro de compra `combro`/`como acc`/`procurando` no `sw_parser.py` e correção do subprocesso `cleanup_legacy_v2`.
- [x] **Filtro de Tempo no Melhor ROI + Expiração `>72h` (`sw_db.py` + `sw_html.py` + `sw_watchdog.py` + `sw_facebook.py`):** janelas `1h / 3h / 6h / 12h / 24h / 48h / Todas` aplicadas em `💰 Melhor ROI` e demais abas ativas, expiração automática `>72h` (`⏳ Expiradas`) preservando `Vendidas (P50)` pura e ampliação do check diário de posts apagados no Facebook para `25/dia`.
- [x] **MID Real 10% (mín. R\$ 15) + Regra de Combo God-Tier com Lúcifer (`sw_db.py`):** taxa exata de middleman na compra e pisos dedicados + alertas `@everyone` para combos raros (ex.: `Lucifer + Nephthys / Zerath / Maximillian / Nicki`).
- [x] **Novo Frontend Modular `web/` (`DESIGN.md` + `sw_web.py` + `sw_db.py`):** UI em camadas **Midnight Bloom v2** com divulgação progressiva (4 visões: `Oportunidades` por Mais Recentes, `Meu Estoque`, `Inteligência` com gráfico comparativo, `Sistema & Quarentena`), auto-refresh 30s, `Ctrl+K`, Gaveta Lateral com histórico/vendedor/simulador **PA 18% × Eldorado 10% × G2G 12%** e **Gerador de Anúncio 1-Clique** (mantendo `/legacy` intacto).

---

## Próximos Passos Recomendados (Para Desenvolver no PC Principal)

### Pacote 3 — Zero Desperdício & Controle Real de Lucro
1. **Auditoria do grupo `MERCADO SWBR` + Quarentena inteligente:**
   - Investigar ao vivo por que o grupo `MERCADO SWBR` frequentemente retorna `0 blocos` (confirmar se está parado ou se há mensagens encaminhadas/mídia ignoradas pelo filtro de data).
   - Destacar/notificar itens da **Quarentena** que mencionem **`5+ LDs`**, **`Lúcifer`** ou **`multi_conta_nao_dividida`** para nunca deixar uma joia morrer escondida no rodapé.
2. **Aba "Meu Estoque / ROI Real" (`radar_sw.html` + `sw_web.py`):** ✅ **Implementado (`meu_estoque` + `/api/inventory/*` + calibração por vendas reais).**
3. **Filtro rápido de vendedores favoritos / revendedores (ex.: SOARA):**
   - Tag ou filtro dedicado para acompanhar revendedores recorrentes com alto volume de contas boas (`+55 75 8296-1323`, etc.) e comparar rapidamente o histórico de preços do mesmo vendedor.

### Pacote 4 — Escala, Mobilidade & Deploy Sem Atrito
4. **Ativar Auto-Deploy em 1 clique no Notebook (`Ativar_AutoDeploy.bat`):** ✅ **Implementado (`sw_autodeploy.py`) — falta apenas rodar 1× no notebook.**
5. **Ativar Grupos LATAM Privados (`fb_groups.json`):**
   - Assim que entrar no grupo privado de **24k membros** (`333070113553851`), trocar `"enabled": true` em `fb_groups.json` (e avaliar ligar México/Colômbia).
6. **Acesso Externo no 4G (Tailscale):**
   - Instalar **Tailscale** (gratuito) no notebook, PC principal e celular para abrir `http://<ip-tailscale>:8080/radar_sw.html` de qualquer lugar fora de casa sem expor portas na internet.
7. **Recalibração Semanal dos Pisos G2G/Eldorado + Auditoria Agêntica (`/automation`):**
   - Rotina periódica (diária/semanal) que lê `radar_wpp.log`, `radar_fb.log` e `quarentena`, identifica novos padrões de texto dos vendedores (novos collabs/abreviações), propõe/aplica melhorias com testes automatizados e manda um resumo executivo no Discord.
