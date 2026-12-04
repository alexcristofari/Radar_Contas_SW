# Radar de Contas SW

Coletor automático e radar de oportunidades de contas de **Summoners War** (WhatsApp Web + Facebook), com histórico de preços em SQLite, cálculo de mediana e média limpa (IQR), dashboard HTML offline e alertas no Discord.

## Instalação em nova máquina (Notebook / Servidor)

```bash
git clone https://github.com/alexcristofari/Radar_Contas_SW.git
cd Radar_Contas_SW
pip install -r requirements.txt
playwright install chromium
```

## Configuração

1. Copie `.env.example` para `.env` e preencha `DISCORD_WEBHOOK_URL`.
2. *(Opcional)* Copie a pasta `dados/sw_mercado.db` da máquina anterior para preservar o histórico de preços e contas já coletadas.
3. Conecte as sessões locais uma única vez:
   - `Conectar_WhatsApp.bat` (escanear QR Code)
   - `Conectar_Facebook.bat` (fazer login na conta)

## Execução

```bash
python sw_run.py --mode all --incremental
```

Opções úteis:
- `--mode wpp` ou `--mode fb` para rodar apenas uma origem.
- `--full --wpp-hours 16` para varredura estendida.
- `python sw_fb_excel.py --output sw_contas_fb.xlsx --export-only` para apenas regerar `radar_sw.html` e `sw_contas_fb.xlsx`.
