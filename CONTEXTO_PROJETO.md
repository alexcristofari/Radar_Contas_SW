# Contexto Completo — Radar de Contas SW

Este arquivo concentra todas as decisões, regras de negócio, arquitetura atual em produção e fluxo de trabalho entre o **PC principal (desenvolvimento/análise)** e o **notebook dedicado 24/7 (produção)** para o projeto **Radar de Contas SW**.

> Veja também [PLANO_EVOLUCAO_AUTONOMIA.md](./PLANO_EVOLUCAO_AUTONOMIA.md) para o roadmap de melhorias futuras e status do que já foi concluído.

---

## 1. Objetivo do Usuário & Estratégia de Compra/Revenda

O usuário compra contas de **Summoners War** subprecificadas no **Brasil e América Latina (LATAM)** para revender no mercado internacional (**G2G, Eldorado, PlayerAuctions**) com margem em dólar.

### Referência de Pisos Internacionais (Global, G2G / Eldorado — `sw_db.G2G_FLOOR_USD`)
- **2 LDs Lúcifer:** **US\$ 45 – US\$ 75** (`2 LDs` sem Lúcifer não calcula ROI)
- **3 LDs Global:** **US\$ 30 – US\$ 52**
- **4 LDs Global:** **US\$ 41 – US\$ 68**
- **5 LDs Global:** **US\$ 75 – US\$ 127**
- **6 LDs Global:** **US\$ 185 – US\$ 259**
- **7 LDs Global:** **US\$ 260 – US\$ 360**
- **8 LDs Global:** **US\$ 350 – US\$ 500** (`9+ LDs`: incremento progressivo de +US\$ 38/+US\$ 55 por LD extra)
- **Calibração realista de lucro & ROI (`sw_db.estimate_resale_margin`):**
  - Fator por servidor: `Global = 1,00×` • `Europa = 0,85×` • `Ásia = 0,80×` • `N/I = 0,90×`.
  - Bônus (teto `+40%`): Lúcifer (`+20%` em 3+ LDs / `+10%` em 2 LDs) • `+8%` por Tier S/S+ (até `+16%`) • Swift (`+10%` se `225+`, `+5%` se `215..224`).
  - Posicionamento realista por **`estagio`**: `Starter` (`10%` da faixa), `Mid` (`40%`), `Endgame` (`72%`).
  - **Custos reais descontados:** `G2G_NET_FACTOR = 0,8536` (`0,88×` taxa G2G/Eldorado × `0,97×` spread saque USD→BRL) + **taxa exata de middleman na compra** (`max(R$ 15, 10% do valor)` quando `mid_incluso = 0`), usando o **câmbio diário ao vivo** (`radar_meta["fx_rates_json"]`).
  - **Regra de Combo God-Tier (`sw_db.detect_lucifer_combo`):** combos **Lúcifer + Mega S** (`Nephthys`, `Zerath`, `Maximillian`, `Ragdoll`, `Lora`, `Tian Lang`, `Giana`) e **Lúcifer + High S** (`Nicki`, `Veronica`, `Asima`, `Yeonhong`, `Kovarci`, etc.) recebem pisos internacionais próprios em 2–5 LDs (ex.: 3 LDs Mega `US$ 240–390`).
  - **Trava anti-ruído (`sw_db.is_price_suspect`):** sinaliza como `⚠️ Conferir preço` valores irreais por faixa (`4 LDs < R$ 15/LD`, `5 LDs < R$ 20/LD`, `6–7 LDs < R$ 45/LD`, `8+ LDs < R$ 70/LD`) deixando-os fora do ranking de ROI sem esconder pechinchas reais de 4 LDs no Brasil.
  - **Painel HTML (`sw_html.py`):** abas **`🆕 Mais Recentes`**, **`💰 Melhor ROI`**, **`🎯 Foco 5–8+ LDs`**, **`📊 Todas as Contas`**, **`✅ Vendidas`**, **`⏳ Expiradas (>3d)`** e **`💼 Meu Estoque`** (substituindo o `.txt`, com cálculo real de taxas por plataforma, dias de giro e calibração automática do piso G2G quando houver `>= 2` vendas reais na mesma faixa de LD). Filtro de período **`1h / 3h / 6h / 12h / 24h / 48h / Todas`** e toggle Inéditas/Reposts funcionam diretamente em **`💰 Melhor ROI`** e demais abas ativas.
  - **Expiração automática (`sw_db.expire_stale_accounts`):** anúncios que não reaparecem há `> 72h` vão para `status='expirado'` (`⏳ Expiradas`) para manter o painel limpo sem contaminar `Vendidas (P50)`, sendo checados pelo Watchdog (`--check-sold --max-checks 25` no FB) e reativados automaticamente em caso de repost.

### Regras de Elegibilidade & Alerta (`sw_db.is_eligible_account` + `sw_db.evaluate_alert`)
- **Filtro rígido de entrada (não catalogam nem notificam):**
  - **0 LD e 1 LD (qualquer monstro, mesmo Lúcifer):** ignoradas.
  - **2 LDs:** **só entram se tiverem Lúcifer**; qualquer 2 LDs sem Lúcifer é ignorada.
  - Contas antigas fora dessa regra no SQLite foram arquivadas com `status = 'ignorado'`.
- **Teto rígido de orçamento para `@everyone`: `R$ 1.000`** (contas acima de R\$ 1.000 ou `A combinar` entram silenciosamente no banco, sem pingar). Preços suspeitos (`is_price_suspect`) e grupos LATAM/gringos também ficam **silenciosos** no Discord por enquanto.
- **Gatilhos de Alerta (`@everyone` no Discord, `preco_brl <= R$ 1.000`):**
  - **Com Lúcifer:** `Combo God-Tier Mega` (`2 LDs <= R$ 600` • `3 LDs <= R$ 850` • `4+ LDs <= R$ 1.000`), `Combo High S` (`2 LDs <= R$ 250` • `3 LDs <= R$ 500`), e padrão geral (`2 LDs <= R$ 150` • `3 LDs <= R$ 300` • `4 LDs <= R$ 700` • `5+ LDs <= R$ 1.000`).
  - **Sem Lúcifer:** `4 LDs <= R$ 200` (`<= R$ 320` c/ 2+ S) • `5 LDs <= R$ 400` (`<= R$ 550` c/ 2+ S) • `6 LDs <= R$ 600` (`<= R$ 800` c/ 2+ S) • `7 LDs <= R$ 900` (`<= R$ 1.000` c/ 2+ S) • `8+ LDs <= R$ 1.000`.
  - **Pechincha / Queda:** `>= 4 LDs` (ou `3 LDs + Lúcifer <= R$ 450`) com desconto `<= -30%` vs Mediana ou queda `>= 15%`, dentro de `R$ 1.000`.
- **Contas Vendidas (`status = 'vendido'`):** nunca são apagadas; preservam `preco_vendido_brl`, alimentam a coluna `Vendidas (P50)` na referência por LD e aparecem na aba **`✅ Vendidas`**. Podem ser marcadas em 1 clique pelo painel (`POST /api/mark-sold`) ou automaticamente 1×/dia pelo `sw_watchdog.py` (`sw_facebook.py --check-sold`).
- **Re-alerta inteligente de Repost:** contas urgentes dentro do range repostadas após **`>= 20h`** ou por um **vendedor diferente** disparam novamente no Discord com tag **`♻️ Repost`**.
- **Moedas LATAM vs. BR no painel:** os grupos LATAM continuam coletando normalmente em segundo plano e têm aba própria **`🌎 LATAM / Gringo`** na Base de Preços por Qtd de LDs; na lista de contas, o padrão mostra **apenas Brasil** (com botão **`🌎 Mostrar LATAM / Gringo`** para visualizar quando quiser).

---

## 2. Fontes Monitoradas em Produção

### WhatsApp Web — Modo Ao Vivo (`sw_wpp_live.py` + `sw_whatsapp.py`)
Somente os 4 grupos autorizados (nunca chats privados):
1. `SÓ VENDAS 1! MERCADO SWBR`
2. `SW - (Trocas e Vendas) 1`
3. `Trocas/Vendas SW SHOP - 2`
4. `MERCADO SWBR`

### Facebook Multi-Grupos (`fb_groups.json` + `sw_facebook.py`)
Configurável sem mexer em código via `fb_groups.json` (sempre forçando ordenação **"Novos posts"**):
- **Ativos (`enabled: true`):**
  1. `FB BR Principal` (`184067825291662`, BR)
  2. `FB LATAM ES/EN (9.5k)` (`396879707730210`, LATAM, Público)
  3. `FB LATAM V/C Latinos (5k)` (`1125436481123834`, LATAM, Público)
  4. `FB LATAM Venta/Cambio (1.8k)` (`1353859201455747`, LATAM, Público)
- **Pré-cadastrados para ativar quando desejar (`enabled: false`):**
  - `FB LATAM México (1.5k)` (`1661879197404531`)
  - `FB LATAM Colombia (936)` (`1246525142071772`)
  - `FB LATAM Privado 24k` (`333070113553851` — ativar após entrar no grupo)

---

## 3. Arquitetura Completa dos Arquivos

| Arquivo | Função |
| :--- | :--- |
| `sw_wpp_live.py` | **Daemon WhatsApp Ao Vivo (produção):** mantém 1 aba off-screen do Chrome aberta 24/7 (`dados/wpp_profile`), checa a barra lateral a cada **35s**, entra só em grupos com mensagem nova (+ varredura completa a cada 15 min), recicla o Chrome a cada 6h (8 GB RAM) e cede prioridade ao Facebook via `dados/radar.lock`. |
| `sw_whatsapp.py` | Funções base do WhatsApp Web (`--login`, `_open_group`, `_dismiss_blocking_dialogs`, extração de mensagens e agrupamento inteligente que não gruda rajadas de contas de revendedores). |
| `sw_facebook.py` | Coletor multi-grupos BR/LATAM (`fb_groups.json`, `dados/fb_profile`). Janela off-screen (`--window-position=-2400,-2400`) + passos curtos (`650px`) para o feed virtualizado, ordenação forçada em **"Novos posts"**, texto até `12.000` chars, **100% de links diretos (`/posts/<id>`)** via `set=pcb/gm` + fallback `hover()`, parada incremental por `known_posts` / `hours_cutoff`. |
| `sw_parser.py` | **Divisor universal multi-contas em 3 camadas:** (1) marcadores explícitos (`1️⃣`, `#1`, `1)`, `CONTA 1`, divisores, emojis), (2) máquina de estados por âncoras repetidas (LD/preço/álbum), (3) sinalização `multi_conta_nao_dividida` na Quarentena. Suporta moedas LATAM/USD com câmbio ao vivo, `"6 lnd"`, `"700 pix"`, preços soltos em listas, proteção contra `"20 LDs"` (pergaminhos) e filtro `is_eligible_account`. |
| `sw_db.py` | Banco SQLite (`dados/sw_mercado.db`), filtro de elegibilidade, `FOCUS_5_8_MAX_BRL`, re-alerta de repost (`>= 20h` ou novo vendedor), câmbio diário (`refresh_fx_rates`), margem G2G calibrada (`estimate_resale_margin`), mediana `P50`/`P25` + Média Limpa (`1,5× IQR`), `quarentena` e `radar_meta`. |
| `sw_discord.py` | Despachante Webhook Discord em lotes, classificação `@everyone` / silencioso, campo **`💰 Revenda G2G (est.)`** nos embeds e alertas de sessão expirada (cooldown 12h). |
| `sw_html.py` | Gera `radar_sw.html` (tema **Midnight Bloom**) com abas **🆕 Mais Recentes** (toggle **Inéditas** vs **Últimas Postadas / Reposts** + janela 6h/24h/48h), **🎯 Foco 5–8+ LDs** e **📊 Todas as Contas**, coluna **Piso G2G (US\$)**, margem por linha, câmbio atual no cabeçalho e Quarentena recolhida no rodapé. |
| `sw_fb_excel.py` | Orquestra importação SQLite + exportação de `sw_contas_fb.xlsx` (apenas `status='ativo'`), `radar_sw.html`, `tiers_ld.json` e despacho Discord/Toast. Flags: `--export-only`, `--dump-recent N`. |
| `sw_run.py` | Orquestrador CLI (`--mode fb/wpp/all --incremental/--full`) com `dados/radar.lock` e resumo de cronometragem por grupo. |
| `sw_web.py` | Servidor HTTP local (`0.0.0.0:8080`) com **allowlist estrita**: serve `/` e `/app` (`web/index.html` — frontend modular Midnight Bloom v2, `DESIGN.md`), `/web/*` (CSS tokens/JS ES modular), `/legacy` e `/radar_sw.html` (HTML legado), `/excel`, `/status`, `/api/dashboard`, `/api/account/<id>`, `/api/inventory` (`GET`/`save`/`sell`/`delete`), `POST /api/mark-sold`, `POST /api/reopen` e `POST /api/deploy`. Bloqueia `.env`, `dados/` e `.py` (`404`). |
| `sw_watchdog.py` | Watchdog 24/7 com auto-cura: atualiza câmbio diário (`open.er-api.com`), faz backup online do SQLite (`dados/backups/`, 7 dias), monitora heartbeat do `sw_wpp_live.py`, vigia `RadarSW_Web`, detecta atrasos/anomalias no Facebook, limpa locks/zumbis e só alerta no Discord se a auto-cura falhar. |
| `sw_autodeploy.py` | **GitOps Auto-Deploy seguro:** faz `git fetch` + `git pull --ff-only origin main` respeitando `dados/radar.lock`, executa `py_compile` antes de reiniciar (com **rollback automático** via `git reset --hard` se houver erro), roda limpeza one-shot legada, re-exporta HTML/Excel e reinicia seletivamente `RadarSW_WhatsApp` / `RadarSW_Web` + resumo silencioso no Discord. |
| `fb_groups.json` | Lista editável de grupos do Facebook (BR e LATAM) com `enabled`, `region`, `default_currency` e `max_scrolls`. |
| `rodar_radar_247.ps1` / `rodar_radar_oculto.vbs` | Wrappers ocultos com UTF-8 e rotação de logs (`dados/logs/radar_*.log`, máx 1 MB), incluindo modo `autodeploy`. |
| `Ativar_AutoDeploy.bat` / `Ver_Status_Servidor.bat` / `Liberar_Firewall_Porta8080_Admin.bat` / `Conectar_*.bat` | Atalhos operacionais no Windows (ativação única do `RadarSW_AutoDeploy`, status das tarefas/logs, liberação de porta 8080 para `LocalSubnet` e autenticação de sessões). |

---

## 4. Produção 24/7 no Notebook & Fluxo PC Principal ↔ Notebook

- **Servidor de produção:** **Samsung Galaxy Book4 (`750XGK`)**, Windows 11, 8 GB RAM, IP Wi-Fi **`192.168.15.49`**, na tomada com tampa fechada (suspender/hibernar = Nunca, fechar tampa = Nada a fazer, Proteção de Bateria 80% ativa).
- **5 Tarefas no Agendador do Windows (todas ativas no notebook):**
  1. **`RadarSW_WhatsApp`** (`AtLogOn`, contínuo): `pythonw.exe sw_wpp_live.py --poll-seconds 35 --full-sweep-minutes 15 --recycle-hours 6`
  2. **`RadarSW_Facebook`** (a cada **20 min** em `:10`, `:30`, `:50`): `wscript.exe rodar_radar_oculto.vbs fb`
  3. **`RadarSW_Watchdog`** (a cada **2h** em `:05`): `wscript.exe rodar_radar_oculto.vbs watchdog`
  4. **`RadarSW_Web`** (`AtLogOn`, contínuo): `pythonw.exe sw_web.py --host 0.0.0.0 --port 8080`
  5. **`RadarSW_AutoDeploy`** (a cada **5 min** + `AtLogOn`): `wscript.exe rodar_radar_oculto.vbs autodeploy` (`sw_autodeploy.py --trigger scheduled`)
- **Acesso pelo PC principal (na rede Wi-Fi):**
  - Painel: `http://192.168.15.49:8080/radar_sw.html`
  - Excel: `http://192.168.15.49:8080/excel`
  - Status JSON: `http://192.168.15.49:8080/status`
  - Gatilho instantâneo de Auto-Deploy: `POST http://192.168.15.49:8080/api/deploy`
- **Papel de cada máquina:**
  - **Notebook:** roda 100% da coleta 24/7, alertas Discord, painel web e GitOps Auto-Deploy automático (não rodar coleta agendada no PC principal para evitar duplicidade).
  - **PC principal:** usado para desenvolvimento rápido, melhorias de código/parser/UI e consulta. Fluxo automático: `git pull` no PC → editar e testar → `git push origin main` → o notebook sincroniza sozinho em até **5 minutos** via `RadarSW_AutoDeploy` (ou em poucos segundos disparando `POST http://192.168.15.49:8080/api/deploy`), com validação `py_compile`, rollback automático se quebrar e reload seletivo dos serviços.
- **Preferência do usuário & postura esperada do LLM:** respostas diretas em PT-BR, **autonomia máxima** para diagnosticar problemas, opinar criticamente com base em ROI real de revenda (foco em 5–8+ LDs) e decidir a melhor solução técnica (avisando antes de aplicar mudanças estruturais).
- **Segredos e dados fora do Git:** `.env`, `dados/` (SQLite, backups, logs, perfis Chrome, dumps JSON), `radar_sw.html` e `sw_contas_fb.xlsx` permanecem no `.gitignore`.
