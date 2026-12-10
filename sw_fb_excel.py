"""Integração da planilha Excel (3 abas) com o banco SQLite e alertas Windows."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

import sw_db
import sw_discord
import sw_html

CONTAS_HEADERS = [
    "Prioridade",
    "Origem",
    "Data Post",
    "Vendedor(es)",
    "Servidor",
    "Qtd LDs",
    "Tier Max",
    "LDs",
    "Preço (R$)",
    "R$/LD",
    "vs. Mercado",
    "Obs. Preço",
    "Swift Max",
    "Runas (Speed)",
    "PvP / Extras & Links",
    "Vezes Visto",
    "Última Coleta",
]
CONTAS_WIDTHS = [24, 18, 13, 22, 12, 10, 10, 42, 14, 12, 28, 26, 12, 36, 44, 12, 18]

MERCADO_HEADERS = ["Servidor", "Faixa LDs", "Faixa Swift", "Amostras", "Mínimo (R$)", "P25 (R$)", "Mediana P50 (R$)", "Máximo (R$)", "Status"]
MERCADO_WIDTHS = [14, 12, 14, 11, 14, 14, 18, 14, 20]

TIERS_HEADERS = ["LD Canônico", "Tier (S+/S/A/B)", "Aliases (separados por vírgula)"]
TIERS_WIDTHS = [22, 18, 52]

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")
FILL_LUCIFER_BR = PatternFill(start_color="FFE699", end_color="FFE699", fill_type="solid")
FILL_LUCIFER_USD = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
FILL_SWIFT_HIGH = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
FILL_BARGAIN = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
FONT_BOLD = Font(bold=True)
FONT_GREY = Font(color="7F7F7F")
FONT_GREEN_BOLD = Font(bold=True, color="006100")
FONT_SWIFT_HIGH = Font(bold=True, color="1F4E78")
FONT_LINK = Font(color="0563C1", underline="single")

PRIORITY_LABELS = {
    1: "1A - 👑 JACKPOT LÚCIFER (3+)",
    2: "1B - 🎯 FOCO 5–8+ LDs",
    3: "1C - 🔥 DUO LÚCIFER / ALVO",
    4: "2 - 🟢 NORMAL (R$)",
    5: "3 - ⚪ GRINGO / USD",
}
PS_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"


def _row_rank(row, is_bargain: bool = False) -> int:
    tier = sw_db.evaluate_alert(dict(row), is_bargain=is_bargain)["tier"]
    if tier == "jackpot":
        return 1
    if tier == "focus_5_8":
        return 2
    if tier in ("duo_premium", "target", "bargain", "drop"):
        return 3
    if tier in ("lucifer_usd", "foreign"):
        return 5
    return 4


def _style_header(ws, headers: list[str], widths: list[int]) -> None:
    ws.append(headers)
    for col_idx, width in enumerate(widths, start=1):
        c = ws.cell(1, col_idx)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[c.column_letter].width = width
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"


def read_tiers_tab(xlsx_path: Path) -> list[tuple[str, str, str]]:
    if not xlsx_path.exists():
        return []
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    if "Tiers_LD" not in wb.sheetnames:
        wb.close()
        return []
    ws = wb["Tiers_LD"]
    rows = []
    for row in ws.iter_rows(min_row=2, max_col=3, values_only=True):
        if row[0]:
            rows.append((str(row[0]), str(row[1] or "B"), str(row[2] or "")))
    wb.close()
    return rows


def export_workbook(conn, output_path: Path) -> None:
    wb = Workbook()
    ws_contas = wb.active
    ws_contas.title = "Contas"
    _style_header(ws_contas, CONTAS_HEADERS, CONTAS_WIDTHS)

    summary_rows, evals = sw_db.compute_market_stats(conn)
    anuncios = conn.execute("SELECT * FROM anuncios WHERE status='ativo'").fetchall()
    decorated = []
    for row in anuncios:
        _, is_bargain = evals.get(row["id"], ("", False))
        rank = _row_rank(row, is_bargain=is_bargain)
        p_num = sw_db.to_num(row["preco_brl"])
        decorated.append((rank, p_num if p_num is not None else 999999999, (row["vendedores"] or "").lower(), row))
    decorated.sort(key=lambda x: (x[0], x[1], x[2]))

    for rank, _, _, row in decorated:
        p_num = sw_db.to_num(row["preco_brl"])
        qtd = row["qtd_lds"]
        r_por_ld = round(p_num / qtd) if (p_num and p_num > 0 and qtd and qtd >= 1) else None
        vs_msg, is_bargain = evals.get(row["id"], ("", False))
        obs = row["obs_preco"] or ""
        ws_contas.append([
            PRIORITY_LABELS[rank],
            row["origens"],
            row["data_post"],
            row["vendedores"],
            row["servidor"],
            qtd,
            row["tier_max"] or "",
            row["lds_texto"],
            p_num,
            r_por_ld,
            vs_msg,
            obs,
            row["swift_max"],
            row["runas_speed"],
            row["pvp_extras"],
            row["vezes_visto"],
            row["ultima_vez_visto"],
        ])
        r = ws_contas.max_row
        row_fill = FILL_LUCIFER_BR if rank == 1 else FILL_LUCIFER_USD if rank == 2 else FILL_BARGAIN if rank == 3 else None
        row_font = FONT_BOLD if rank in (1, 2, 3) else FONT_GREY if rank == 5 else None
        for col in range(1, 18):
            c = ws_contas.cell(r, col)
            if row_fill:
                c.fill = row_fill
            if row_font:
                c.font = row_font

        ws_contas.cell(r, 3).alignment = Alignment(horizontal="center", vertical="center")
        if row["link_post"]:
            ws_contas.cell(r, 3).hyperlink = row["link_post"]
            ws_contas.cell(r, 3).font = FONT_LINK
        ws_contas.cell(r, 6).alignment = Alignment(horizontal="center", vertical="center")
        ws_contas.cell(r, 7).alignment = Alignment(horizontal="center", vertical="center")
        ws_contas.cell(r, 8).alignment = Alignment(wrap_text=True, vertical="center")
        ws_contas.cell(r, 9).number_format = '"R$ "#,##0'
        ws_contas.cell(r, 10).number_format = '"R$ "#,##0'
        if is_bargain:
            ws_contas.cell(r, 11).fill = FILL_BARGAIN
            ws_contas.cell(r, 11).font = FONT_GREEN_BOLD
        if row["mid_incluso"] or "Baixou de" in obs:
            ws_contas.cell(r, 12).font = FONT_GREEN_BOLD
        ws_contas.cell(r, 13).alignment = Alignment(horizontal="center", vertical="center")
        if row["swift_max"] is not None and row["swift_max"] >= 225:
            ws_contas.cell(r, 13).fill = FILL_SWIFT_HIGH
            ws_contas.cell(r, 13).font = FONT_SWIFT_HIGH
        ws_contas.cell(r, 14).alignment = Alignment(wrap_text=True, vertical="center")
        ws_contas.cell(r, 15).alignment = Alignment(wrap_text=True, vertical="center")
        ws_contas.cell(r, 16).alignment = Alignment(horizontal="center", vertical="center")
        ws_contas.cell(r, 17).alignment = Alignment(horizontal="center", vertical="center")

    ws_contas.auto_filter.ref = f"A1:Q{max(1, ws_contas.max_row)}"

    ws_merc = wb.create_sheet("Mercado (Resumo)")
    _style_header(ws_merc, MERCADO_HEADERS, MERCADO_WIDTHS)
    for st in summary_rows:
        ws_merc.append([
            st["servidor"], st["faixa_lds"], st["faixa_swift"], st["amostras"],
            st["min"], st["p25"], st["p50"], st["max"], st["status"],
        ])
        r = ws_merc.max_row
        for c_idx in (2, 3, 4, 9):
            ws_merc.cell(r, c_idx).alignment = Alignment(horizontal="center", vertical="center")
        for c_idx in (5, 6, 7, 8):
            ws_merc.cell(r, c_idx).number_format = '"R$ "#,##0'
    ws_merc.auto_filter.ref = f"A1:I{max(1, ws_merc.max_row)}"

    ws_tiers = wb.create_sheet("Tiers_LD")
    _style_header(ws_tiers, TIERS_HEADERS, TIERS_WIDTHS)
    ws_tiers.cell(1, 5, "Dica: edite Tier (S+/S/A/B) ou Aliases (por vírgula) e salve para atualizar o banco.").font = FONT_GREY
    for trow in sw_db.list_tiers(conn):
        ws_tiers.append([trow["ld_canonico"], trow["tier"], trow["aliases"]])
        r = ws_tiers.max_row
        ws_tiers.cell(r, 2).alignment = Alignment(horizontal="center", vertical="center")
        if trow["tier"] == "S+":
            ws_tiers.cell(r, 2).fill = FILL_LUCIFER_BR
            ws_tiers.cell(r, 2).font = FONT_BOLD
        elif trow["tier"] == "S":
            ws_tiers.cell(r, 2).fill = FILL_LUCIFER_USD
            ws_tiers.cell(r, 2).font = FONT_BOLD
    ws_tiers.auto_filter.ref = f"A1:C{max(1, ws_tiers.max_row)}"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(output_path)
    except PermissionError:
        print(f"ERRO: Feche a planilha '{output_path}' no Excel antes de atualizar.", file=sys.stderr)
        sys.exit(1)


def send_toast(title: str, body: str) -> bool:
    ps_script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null; "
        f"$xmlStr = @'\n<toast><visual><binding template=\"ToastGeneric\"><text>{xml_escape(title)}</text><text>{xml_escape(body)}</text></binding></visual>"
        "<audio src=\"ms-winsoundevent:Notification.Reminder\"/></toast>\n'@; "
        "$doc = New-Object Windows.Data.Xml.Dom.XmlDocument; $doc.LoadXml($xmlStr); "
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{PS_APP_ID}').Show([Windows.UI.Notifications.ToastNotification]::new($doc))"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, timeout=15)
    if res.returncode != 0:
        print(f"AVISO: Falha ao enviar notificação Windows: {res.stderr.strip()}", file=sys.stderr)
        return False
    return True


def notify_alerts(new_lucifers: list[dict], new_bargains: list[dict]) -> None:
    if new_lucifers:
        lines = []
        for r in new_lucifers[:3]:
            p = sw_db.to_num(r["preco_brl"])
            preco = f"R$ {int(p):,}".replace(",", ".") if p is not None else (r["obs_preco"] or "A combinar")
            lines.append(f"{r['vendedor_principal']} ({r['servidor']}) - {preco} | {r['lds_texto']}")
        if len(new_lucifers) > 3:
            lines.append(f"+ {len(new_lucifers) - 3} conta(s) na planilha")
        if send_toast("🔥 LÚCIFER encontrado!", "\n".join(lines)):
            print(f"ALERTA LUCIFER: {len(new_lucifers)} conta(s) — notificação enviada.")

    if new_bargains:
        lines = []
        for r in new_bargains[:3]:
            p = sw_db.to_num(r["preco_brl"])
            preco = f"R$ {int(p):,}".replace(",", ".") if p is not None else (r["obs_preco"] or "A combinar")
            lines.append(f"{r['vendedor_principal']} ({r['servidor']}, {r.get('qtd_lds') or '?'} LDs) - {preco} | {r['lds_texto']}")
        if len(new_bargains) > 3:
            lines.append(f"+ {len(new_bargains) - 3} conta(s) na planilha")
        if send_toast("💎 ALVO DE COMPRA / OPORTUNIDADE!", "\n".join(lines)):
            print(f"ALERTA ALVO: {len(new_bargains)} conta(s) — notificação enviada.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Planilha + banco SQLite de contas SW.")
    parser.add_argument("--input", help="JSON de contas coletadas.")
    parser.add_argument("--output", required=True, help="Caminho da planilha .xlsx.")
    parser.add_argument("--db", help="Caminho do banco SQLite (padrão: <output_dir>/dados/sw_mercado.db).")
    parser.add_argument("--origem", default="Facebook", help="Origem padrão desta coleta.")
    parser.add_argument("--no-notify", action="store_true", help="Desativa alertas toast no Windows.")
    parser.add_argument("--export-only", action="store_true", help="Apenas regenera a planilha e o radar_sw.html do banco atual.")
    parser.add_argument("--quarantine", help="JSON opcional de quarentena a importar no banco.")
    parser.add_argument("--dump-recent", type=int, help="Imprime N contas recentes já salvas e sai.")
    args = parser.parse_args()

    out_path = Path(args.output)
    db_path = Path(args.db) if args.db else (out_path.parent / "dados" / "sw_mercado.db")

    if args.dump_recent is not None:
        if not db_path.exists():
            print("[]")
            return
        conn = sw_db.get_connection(db_path)
        print(json.dumps(sw_db.dump_recent(conn, args.dump_recent), ensure_ascii=False))
        conn.close()
        return

    if args.export_only:
        conn = sw_db.get_connection(db_path)
        sw_db.expire_stale_accounts(conn, stale_hours=168)
        export_workbook(conn, out_path)
        sw_html.export_html(conn, out_path.parent / "radar_sw.html")
        conn.close()
        print("EXPORT_ONLY_OK")
        return

    if not args.input:
        parser.error("--input é obrigatório quando --dump-recent ou --export-only não é usado.")

    payload = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    posts = payload.get("posts", []) if isinstance(payload, dict) else payload
    if not isinstance(posts, list):
        raise ValueError("JSON de entrada deve ser uma lista de anúncios.")

    conn = sw_db.get_connection(db_path)
    tiers_json_path = out_path.parent / "tiers_ld.json"
    tier_rows = read_tiers_tab(out_path)
    if tiers_json_path.exists() and (not out_path.exists() or not tier_rows or tiers_json_path.stat().st_mtime >= out_path.stat().st_mtime):
        sw_db.sync_tiers_from_json(conn, tiers_json_path)
    elif tier_rows:
        sw_db.sync_tiers_from_rows(conn, tier_rows)

    res = sw_db.upsert_posts(conn, posts, default_origem=args.origem)
    sw_db.expire_stale_accounts(conn, stale_hours=168)
    q_added = 0
    if args.quarantine and Path(args.quarantine).exists():
        q_items = json.loads(Path(args.quarantine).read_text(encoding="utf-8-sig"))
        if isinstance(q_items, list) and q_items:
            q_added = sw_db.upsert_quarentena(conn, q_items)
    sw_db.export_tiers_json(conn, tiers_json_path)
    export_workbook(conn, out_path)
    sw_html.export_html(conn, out_path.parent / "radar_sw.html")

    print(
        f"Adicionados: {res['added']} | Fundidos (repetidos/cross-platform): {res['merged']} | "
        f"Quedas de preço: {res['price_drops']} | Quarentena +{q_added} | Total no banco: {res['total']}"
    )
    if not args.no_notify:
        notify_alerts(res["new_lucifers"], res["new_bargains"])
        webhook_url = sw_discord.load_webhook_url(out_path.parent / ".env")
        if webhook_url:
            dres = sw_discord.dispatch_pending(conn, webhook_url)
            print(
                f"Discord: Enviadas={dres['sent']} | Lotes={dres['batches']} "
                f"(Urgentes={dres['urgent']}, Silenciosas={dres['silent']})"
            )
        else:
            print("Discord: DISCORD_WEBHOOK_URL vazio no .env — envio pulado.")
    conn.close()


if __name__ == "__main__":
    main()
