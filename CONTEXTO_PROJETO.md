# Contexto Completo — Radar de Contas SW

Este arquivo concentra todas as decisões, regras de negócio, arquitetura e próximos passos definidos para o projeto **Radar de Contas SW**, permitindo continuar o desenvolvimento em qualquer máquina (ex.: notebook dedicado 24/7).

---

## 1. Objetivo do Usuário & Estratégia de Compra/Revenda

O usuário compra contas de **Summoners War** subprecificadas no Brasil (e futuramente na América Latina) para revender no mercado internacional (G2G, Eldorado, PlayerAuctions) com margem em dólar.

### Referência de Pisos Internacionais (Global, observado em 04/12/2026)
- **4 LDs Global:** **US\$ 41 – US\$ 68** (G2G / Eldorado — piso de *starter* pelada ~US\$ 41–44; mid inicial ~US\$ 68).
- **5 LDs Global:** **US\$ 75 – US\$ 127** (G2G / Eldorado).
- **6 LDs Global reais:** **US\$ 185 – US\$ 259** (G2G / Eldorado — maior salto de margem).
- **1 LD Lúcifer puro:** aparece por ~US\$ 25 na PlayerAuctions, por isso **1 LD solo nunca dispara alerta urgente**.

### Regras de Alerta (`@everyone` no Discord vs. Silencioso) — `sw_db.evaluate_alert`
- **1 LD:** sempre silencioso (mesmo Lúcifer).
- **2 LDs:** silencioso, **exceto** se tiver **Lúcifer** ou **2× Tier S / S+** (ex.: `Nephthys + Asima`, `Lora + Nicki`) → `duo_premium` (**`@everyone`**).
- **3+ LDs com Lúcifer:** **`jackpot` (`@everyone`)** quando `preco_brl <= R$ 1.000` (ou sem preço/"A combinar"). Acima de R\$ 1.000 entra silencioso.
- **Alvos Diretos (`target`, `@everyone`) por quantidade de LDs (sempre com teto de `R$ 1.000` para alertas gerais):**
  - `3 LDs`: `<= R$ 200` (ou `<= R$ 250` com pelo menos 1 Tier S)
  - `4 LDs`: `<= R$ 300` (ou `<= R$ 350` com pelo menos 1 Tier S)
  - `5 LDs`: `<= R$ 400`
  - `6 LDs`: `<= R$ 900`
  - `7+ LDs`: `<= R$ 1.000`
- **Pechinchas / Quedas (`bargain` / `drop`, `@everyone`):** contas de 3+ LDs (ou Duo Premium) até `R$ 1.000` com desconto relevante (`>= 30%` abaixo da mediana `P50` da faixa) ou queda significativa de preço.
- **Contas estrangeiras (USD / EUR):** sempre silenciosas (`foreign` / `lucifer_usd`).
- **Teto prático de compra em busca manual:** usar a coluna **P25 (Barato)** da tabela por Qtd de LDs em `radar_sw.html` (já corrigida com **Média Limpa via filtro `1,5× IQR` de Tukey**).

---

## 2. Fontes Monitoradas Atualmente

### WhatsApp Web (`sw_whatsapp.py`) — Somente os 4 grupos autorizados (nunca chats privados)
1. `SÓ VENDAS 1! MERCADO SWBR`
2. `SW - (Trocas e Vendas) 1`
3. `Trocas/Vendas SW SHOP - 2`
4. `MERCADO SWBR`

### Facebook BR (`sw_facebook.py`)
- Grupo principal BR: `https://www.facebook.com/groups/184067825291662?sorting_setting=CHRONOLOGICAL`

### Grupos LATAM Pesquisados (para futura expansão multi-grupos + moedas MXN/ARS/COP/CLP/USD)
1. `Summoners War : Trade - Sell - Buy : Español / English.` — ~9,5k membros, 90+ posts/dia, Público: `https://www.facebook.com/groups/396879707730210/`
2. `SUMMONERS WAR V/C LATINOS.` — ~5k membros, 20+ posts/dia, Público: `https://www.facebook.com/groups/1125436481123834/`
3. `C/V Summoners Wars Latino/ International` — ~24k membros, 10+ posts/dia, Privado: `https://www.facebook.com/groups/333070113553851/`
4. `Summoners war (venta, cambio/sell, trade)` — ~1,8k membros, 10 posts/dia, Público: `https://www.facebook.com/groups/1353859201455747/`
5. `Summoners War Gamers Hub | BTS` — 1,6k membros, Privado: `https://www.facebook.com/groups/SW.EspanolBST/`
6. `SUMMONERS WAR MÉXICO` — ~1,5k membros, 2 posts/dia, Público: `https://www.facebook.com/groups/1661879197404531/`
7. `Summoner Wars Colombia | Compra & Venta de Cuentas` — 936 membros, Público: `https://www.facebook.com/groups/1246525142071772/`
8. `summoners war compra venta de cuentas latinos` — 839 membros, Público: `https://www.facebook.com/groups/410894416570179/`
9. `Summoners War Chile: Compra/Venta/Intercambio` — 586 membros, Privado: `https://www.facebook.com/groups/335302830443421/`

---

## 3. Arquitetura dos Arquivos

| Arquivo | Função |
| :--- | :--- |
| `sw_run.py` | Orquestrador único com lock de processo (`dados/radar.lock`), execução incremental, cronometragem por etapa/grupo e alerta de sessão expirada. |
| `sw_whatsapp.py` | Coletor Playwright (Chrome local persistente em `dados/wpp_profile`). Incremental **elástico até 36h** (`wpp_last_scan_ts - 45 min`), ajuste automático de scrolls (`18/35/55`), limpeza segura de locks órfãos e cronometragem por grupo (`wpp_last_timings`). |
| `sw_facebook.py` | Coletor Playwright do Facebook (`dados/fb_profile`), parada antecipada ao encontrar **2 posts seguidos** já salvos no SQLite (`get_known_fb_links`), detecção passiva de login/checkpoint/CAPTCHA (nunca tenta burlar). |
| `sw_parser.py` | Divide listas multi-contas (`1°/2°`, `01-`, `OFERTA 1-`, `ACC 01.`, `*[1]*`), extrai preços (inclusive coloquiais `faço/passo/no pix/40R$`), evita chutar `qtd_lds` quando há `+ friends / e companhia / + 4 LDs` parcial, filtra compradores (`*COMPRO`) e envia vendas sem estrutura para **Quarentena**. |
| `sw_db.py` | Banco SQLite (`dados/sw_mercado.db`), dicionário de Tiers (`tiers_ld.json`), deduplicação por álbum/link/LDs e cross-vendedor, cálculo de mediana `P50`, `P25` e **Média Limpa (IQR `1,5×`)**, tabelas `quarentena` e `radar_meta`. |
| `sw_discord.py` | Despachante Webhook Discord em lotes, classificação `@everyone` / silencioso e `send_session_alert` (cooldown 12h se WhatsApp/Facebook pedir re-login). |
| `sw_fb_excel.py` | Importa JSON + quarentena no SQLite, gera `sw_contas_fb.xlsx` (3 abas), `radar_sw.html`, `tiers_ld.json` e dispara toasts Windows + Discord. Flags úteis: `--export-only` e `--dump-recent N`. |
| `sw_html.py` | Gera o dashboard offline autocontido `radar_sw.html` (tema **Midnight Bloom**, tabela fixa compacta, clique para expandir, filtros por Tier/LDs/Lúcifer/Faixa de preço, tabela de referência por LD com **Média Limpa** e seção **Quarentena** recolhida no rodapé). |
| `Conectar_WhatsApp.bat` / `Conectar_Facebook.bat` | Atalhos para autenticar uma única vez cada perfil local do Chrome. |

---

## 4. Decisões Técnicas Já Tomadas
- **Sem visão/OCR de imagens por enquanto:** não vale o custo de latência e falsos positivos com transmogs; casos incompletos com sinal de venda caem na tabela `quarentena` do SQLite para revisão no rodapé de `radar_sw.html`.
- **Estilo do código & preferência do usuário:** o usuário valoriza respostas diretas em PT-BR, postura **autônoma e propositiva** (opinar criticamente sobre melhorias com base em ROI para revenda), cronometragem real das varreduras e validação rigorosa de dados.
- **Segredos e dados fora do Git:** `.env`, `dados/` (sessões, `sw_mercado.db` com ~446 contas, dumps JSON), `radar_sw.html` e `sw_contas_fb.xlsx` estão no `.gitignore`.

---

## 5. Produção 24/7 no Notebook Dedicado (Ativo)
O servidor 24/7 está rodando em produção no **Samsung Galaxy Book4 (`750XGK`)** na rede Wi-Fi local (IP `192.168.15.49`), com energia configurada para nunca suspender/hibernar na tomada, tampa fechada = nada a fazer e Proteção de Bateria (80%) ativada:

1. **Agendador de Tarefas do Windows (execução oculta + rotação de logs em `dados/logs/`):**
   - **`RadarSW_WhatsApp` (Modo Ao Vivo ~35s):** daemon contínuo (`sw_wpp_live.py` via `pythonw.exe`, `AtLogOn`) mantendo 1 aba off-screen do WhatsApp Web aberta, checando a barra lateral a cada **35s** (só abre grupos com mensagem nova + varredura completa de segurança a cada 15 min) e reciclando o Chrome a cada 6h para poupar RAM.
   - **`RadarSW_Facebook`:** a cada **20 min** (`:10`, `:30`, `:50`) — multi-grupos configuráveis via `fb_groups.json` (BR Principal + 3 grupos públicos LATAM ativos), ordenação forçada em **"Novos posts"**, janela off-screen com passos curtos (`650px`), captura 100% de links diretos (`/posts/<id>`), texto até 12.000 chars e conversão de moedas LATAM (`MXN`, `COP`, `CLP`, `ARS`, `PEN`, `USD`).
   - **`RadarSW_Watchdog`:** a cada **2h** (`:05`) — `sw_watchdog.py` faz câmbio diário automático, backup online do SQLite (`dados/backups/`, 7 dias), verifica saúde do daemon WhatsApp Ao Vivo, do servidor Web e do Facebook, e só alerta no Discord se a auto-cura falhar.
   - **`RadarSW_Web`:** `sw_web.py` na porta `8080` (`AtLogOn`, somente leitura com allowlist bloqueando `.env` e `dados/`):
     - Painel: `http://192.168.15.49:8080/radar_sw.html`
     - Excel: `http://192.168.15.49:8080/excel`
     - Status: `http://192.168.15.49:8080/status`
2. **Parser Universal, Filtragem & Foco (`sw_parser.py` / `sw_db.py`):**
   - **Divisor universal multi-contas (3 camadas):** marcadores explícitos (inclusive emojis `1️⃣..9️⃣`), máquina de estados por âncoras repetidas (LD/preço/álbum) e rede de segurança na quarentena (`multi_conta_nao_dividida`). Proteção contra confundir `"20 LDs"` (pergaminhos) com monstros LD5.
   - **Desconsideradas:** `0 LD`, `1 LD` (qualquer monstro) e `2 LDs` sem Lúcifer. Contas de `2 LDs` **só entram se tiverem Lúcifer**.
   - **Foco Principal (`focus_5_8`, `@everyone`):** `5 LDs <= R$ 550`, `6 LDs <= R$ 950`, `7 LDs <= R$ 1.300`, `8+ LDs <= R$ 1.800` (com re-alerta automático `♻️ Repost` após 20h ou novo vendedor).
   - **Margem G2G/Eldorado calibrada** por servidor (`Global 1,0×`, `Europa 0,85×`, `Ásia 0,80×`), Tier S/Lúcifer, Swift 225+ e câmbio diário ao vivo — exibida nos cards do Discord e no `radar_sw.html` (com abas **🆕 Mais Recentes [Inéditas / Reposts]**, **🎯 Foco 5–8+ LDs** e **📊 Todas as Contas**).
