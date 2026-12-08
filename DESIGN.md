# DESIGN.md — Midnight Bloom v2 (Operate Mode)

Diretrizes visuais e estruturais do novo frontend modular (`web/`) do **Radar de Contas SW**.

## 1. Princípio de Operação (Operate Mode)
- **Propósito:** ferramenta de decisão rápida de arbitragem em contas de Summoners War (compra BR → revenda G2G / Eldorado / PlayerAuctions).
- **Divulgação progressiva:** a tela inicial exibe apenas o necessário para decidir em segundos (3 indicadores de fluxo + presets de busca + janela de tempo + tabela limpa de 5 colunas). Todo o peso histórico, simuladores multi-plataforma e gerador de anúncios abrem sob demanda na **Gaveta Lateral** ou nas áreas dedicadas (**Inteligência**, **Meu Estoque**, **Sistema**).
- **Ordem inicial padrão:** tela **Oportunidades** ordenada por **Mais Recentes (descobertas)**.
- **Consistência de ícones e superfícies:** ícones SVG inline uniformes (`16px` / `18px`, `stroke-width: 1.75`) sem emojis como decoração de UI; sem *kickers/eyebrows* acima de títulos; sem cards aninhados; elevação primária via camadas de superfície + bordas hairline `1px` (sombra apenas em superfícies flutuantes como Gaveta Lateral e Popover de filtros).

## 2. Paleta & Profundidade em Camadas (`web/styles/tokens.css`)
| Token | Valor | Uso |
| :--- | :--- | :--- |
| `--bg-canvas` | `#000000` | Fundo base preto puro |
| `--bg-sidebar` | `#0A0208` | Navegação lateral e barra superior |
| `--bg-surface` | `#13040F` | Painéis, tabelas e cards primários |
| `--bg-elevated` | `#26051D` | Gaveta lateral, popovers, estado hover/input (roxo-vinho profundo) |
| `--border` | `rgba(186, 68, 146, 0.22)` | Separadores e contornos sutis |
| `--border-strong` | `rgba(217, 70, 155, 0.50)` | Foco ativo e superfícies flutuantes |
| `--text-primary` | `#F7EEF4` | Títulos, nomes de LDs, valores principais (`>= 12:1`) |
| `--text-secondary` | `#C9AFC0` | Subtextos e cabeçalhos (`>= 7:1`) |
| `--text-muted` | `#97798E` | Metadados de apoio e timestamps (`>= 4.6:1`) |
| `--accent-grad` | `linear-gradient(135deg, #5E1148 0%, #B8297A 100%)` | Exclusivo para item ativo na sidebar e CTA primário |
| `--accent-solid` | `#D9469B` | Links e marcadores sutis |
| `--sem-profit` | `#34D399` | ROI positivo, lucro líquido, conta confirmada |
| `--sem-gold` | `#F5B942` | Lúcifer, Jackpot e Combo God-Tier |
| `--sem-info` | `#7DD3FC` | Swift 225+ e telemetria técnica |
| `--sem-danger` | `#FB7185` | Preço suspeito, erro ou ação destrutiva |

## 3. Tipografia & Alinhamento
- **Família única:** `Inter, "Segoe UI", system-ui, -apple-system, sans-serif` (sem display fonts em labels operacionais).
- **Números tabulares:** `font-variant-numeric: tabular-nums` em preços, ROI, P50, amostras e contadores.
- **Superfícies do navegador:** `::selection`, `caret-color`, `:focus-visible` e scrollbars estilizados diretamente a partir da paleta.

## 4. Arquitetura das 4 Visões + Gaveta Lateral
1. **Oportunidades** (`web/js/views/opportunities.js`): 3 indicadores de topo, presets + janela (`1h / 3h / 6h / 24h / 48h / Todas`), popover de filtros avançados, tabela de 5 colunas (`Conta & LDs`, `Preço BR`, `Lucro & ROI Est.`, `Quando & Fonte`, `Ação`).
2. **Meu Estoque** (`web/js/views/inventory.js`): 4 indicadores financeiros reais, formulário inline adicionar/editar e registrar venda, gráfico SVG de lucro realizado, botão **`Gerar Anúncio`** abrindo na Gaveta Lateral com o Imgur + `@alezmail.com` do item.
3. **Inteligência** (`web/js/views/market.js`): seletor de servidor (`Global`, `Todos`, `Europa`, `Ásia`, `LATAM / Gringo`), gráfico comparativo SVG (`Mediana BR` vs `Líquido Est. G2G` vs `Vendidas P50`), tabela por LD clicável e sub-abas `Vendidas` e `Expiradas (>3d)`.
4. **Sistema & Quarentena** (`web/js/views/system.js`): saúde 24/7 (`WPP Ao Vivo`, `Facebook`, `Auto-Deploy`), ações `Forçar Auto-Deploy` e `Baixar Excel`, além da Quarentena priorizando `Lúcifer`, `5+ LDs` e `multi_conta_nao_dividida`.
5. **Gaveta Lateral** (`web/js/components/drawer.js`): dossiê sob demanda ao clicar em qualquer conta (histórico de quedas, outras contas do mesmo vendedor, simulador **PA 18% vs Eldorado 10% vs G2G 12%**, ações 1-clique e **Gerador de Anúncio** com HTML PlayerAuctions, texto puro sem emojis para Eldorado/G2G e guia de entrega `//inbox.purelymail.com`).
