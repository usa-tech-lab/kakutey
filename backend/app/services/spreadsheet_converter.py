"""CSV/Excel -> PDF conversion for evidence preview."""

import csv
import io
from typing import List, Tuple

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak,
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))
FONT = 'HeiseiKakuGo-W5'

MARGIN = 15 * mm
LANDSCAPE_THRESHOLD = 7
MAX_ROWS = 1000

STYLE_CELL = ParagraphStyle('SC_Cell', fontName=FONT, fontSize=8, leading=11)
STYLE_HEADER = ParagraphStyle('SC_Header', fontName=FONT, fontSize=8, leading=11, alignment=TA_CENTER)
STYLE_SHEET_TITLE = ParagraphStyle('SC_SheetTitle', fontName=FONT, fontSize=11, alignment=TA_LEFT, spaceAfter=3 * mm)
HEADER_BG = colors.Color(0.90, 0.90, 0.90)


def _read_csv_rows(file_path: str) -> List[List[str]]:
    for enc in ('utf-8-sig', 'cp932', 'latin-1'):
        try:
            with open(file_path, 'r', encoding=enc, newline='') as f:
                return list(csv.reader(f))
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(file_path, 'r', encoding='utf-8', errors='replace', newline='') as f:
        return list(csv.reader(f))


def _build_table_pdf(sheets: List[Tuple[str, List[List[str]]]]) -> bytes:
    if not sheets or all(len(rows) == 0 for _, rows in sheets):
        max_cols = 0
    else:
        max_cols = max(max((len(r) for r in rows), default=0) for _, rows in sheets)

    use_landscape = max_cols > LANDSCAPE_THRESHOLD
    page_size = landscape(A4) if use_landscape else A4
    avail_width = page_size[0] - 2 * MARGIN

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=page_size,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN, bottomMargin=MARGIN,
    )

    elements = []

    for idx, (sheet_name, rows) in enumerate(sheets):
        if idx > 0:
            elements.append(PageBreak())

        if sheet_name:
            elements.append(Paragraph(sheet_name, STYLE_SHEET_TITLE))

        if not rows:
            elements.append(Paragraph("(empty)", STYLE_CELL))
            continue

        rows = rows[:MAX_ROWS]
        num_cols = max(len(r) for r in rows) if rows else 1
        col_width = avail_width / num_cols if num_cols > 0 else avail_width

        table_data = []
        for ri, row in enumerate(rows):
            padded = row + [''] * (num_cols - len(row))
            style = STYLE_HEADER if ri == 0 else STYLE_CELL
            table_data.append([Paragraph(str(c) if c is not None else '', style) for c in padded])

        col_widths = [col_width] * num_cols
        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ('FONT', (0, 0), (-1, -1), FONT, 8),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
            ('BACKGROUND', (0, 0), (-1, 0), HEADER_BG),
        ]))
        elements.append(t)

    if not elements:
        elements.append(Paragraph("(empty)", STYLE_CELL))

    doc.build(elements)
    return buf.getvalue()


def csv_to_pdf(file_path: str) -> bytes:
    rows = _read_csv_rows(file_path)
    return _build_table_pdf([("", rows)])


def xlsx_to_pdf(file_path: str) -> bytes:
    from openpyxl import load_workbook
    wb = load_workbook(file_path, read_only=True, data_only=True)
    sheets = []
    for name in wb.sheetnames:
        ws = wb[name]
        rows = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= MAX_ROWS:
                break
            rows.append([str(c) if c is not None else '' for c in row])
        sheets.append((name, rows))
    wb.close()
    return _build_table_pdf(sheets)
