from io import BytesIO
from typing import List

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Frame, Table, TableStyle,
    Paragraph, Spacer, PageBreak, KeepTogether,
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from models import Account, Journal, JournalLine

from app.services.financial_statement import get_pl_data, get_bs_data
from app.services.export_manager import get_fiscal_period, fetch_ledger_lines, sanitize_filename
from app.services.fixed_asset import get_assets_list, calculate_depreciation

# --- Font registration ---
pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))
FONT = 'HeiseiKakuGo-W5'

# --- Styles ---
STYLE_TITLE = ParagraphStyle('Title', fontName=FONT, fontSize=14, alignment=TA_CENTER, spaceAfter=2 * mm)
STYLE_SUBTITLE = ParagraphStyle('Subtitle', fontName=FONT, fontSize=10, alignment=TA_CENTER, spaceAfter=6 * mm)
STYLE_CELL = ParagraphStyle('Cell', fontName=FONT, fontSize=8, leading=11)
STYLE_CELL_R = ParagraphStyle('CellR', fontName=FONT, fontSize=8, leading=11, alignment=TA_RIGHT)
STYLE_CELL_BOLD = ParagraphStyle('CellBold', fontName=FONT, fontSize=8, leading=11, fontWeight='bold')
STYLE_HEADER = ParagraphStyle('Header', fontName=FONT, fontSize=8, leading=11, alignment=TA_CENTER)

MARGIN = 15 * mm
AVAIL_WIDTH = A4[0] - 2 * MARGIN # approx 180mm
AVAIL_WIDTH = A4[0] - 2 * MARGIN # approx 180mm

GRAY_BG = colors.Color(0.95, 0.95, 0.95)
TOTAL_BG = colors.Color(0.94, 0.96, 0.97)
HEADER_BG = colors.Color(0.90, 0.90, 0.90)


def _fmt(amount) -> str:
    if amount is None or amount == '' or amount == 0:
        return ''
    if isinstance(amount, str):
        return amount
    if amount < 0:
        return f'\u25b3{abs(amount):,}'
    return f'{amount:,}'


def _p(text, style=STYLE_CELL):
    return Paragraph(str(text) if text is not None else '', style)


def _pr(amount):
    return Paragraph(_fmt(amount), STYLE_CELL_R)


def _base_style():
    return [
        ('FONTNAME', (0, 0), (-1, -1), FONT),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('GRID', (0, 0), (-1, -1), 0.3, colors.grey),
    ]


def _header_row_style(row=0):
    return [
        ('BACKGROUND', (0, row), (-1, row), HEADER_BG),
        ('FONTSIZE', (0, row), (-1, row), 8),
        ('ALIGN', (0, row), (-1, row), 'CENTER'),
    ]


def _section_title(title: str, year: int):
    return [
        Paragraph(title, STYLE_TITLE),
        Paragraph(f'\u7b2c{year}\u5e74\u5ea6', STYLE_SUBTITLE),
    ]


# ========== Section builders ==========

async def _build_pl_section(year, db) -> List:
    elements = _section_title('\u640d\u76ca\u8a08\u7b97\u66f8', year)
    pl = await get_pl_data(year, db)
    if not pl.items:
        elements.append(Paragraph('\u30c7\u30fc\u30bf\u306a\u3057', STYLE_CELL))
        return elements

    col_widths = [135 * mm, 45 * mm]
    data = [[_p('\u52d8\u5b9a\u79d1\u76ee', STYLE_HEADER), _p('\u91d1\u984d', STYLE_HEADER)]]
    style_cmds = _base_style() + _header_row_style(0)

    for i, item in enumerate(pl.items):
        row_idx = i + 1
        indent = '\u3000' * item.relative_depth
        name = f'{indent}{item.account_name}'

        if item.is_abstract and not item.is_total:
            data.append([_p(name, STYLE_CELL_BOLD), _p('')])
            style_cmds.append(('BACKGROUND', (0, row_idx), (-1, row_idx), GRAY_BG))
        elif item.is_total:
            data.append([_p(name, STYLE_CELL_BOLD), _pr(item.amount)])
            style_cmds.append(('BACKGROUND', (0, row_idx), (-1, row_idx), TOTAL_BG))
            style_cmds.append(('LINEABOVE', (0, row_idx), (-1, row_idx), 0.5, colors.black))
            style_cmds.append(('LINEBELOW', (0, row_idx), (-1, row_idx), 1, colors.black))
        else:
            data.append([_p(name), _pr(item.amount)])

    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(style_cmds))
    elements.append(t)
    return elements


async def _build_bs_section(year, db) -> List:
    elements = _section_title('\u8cb8\u501f\u5bfe\u7167\u8868', year)
    bs = await get_bs_data(year, db)

    col_widths = [135 * mm, 45 * mm]
    
    for section in bs.sections:
        elements.append(Spacer(1, 4 * mm))
        
        data = [[_p(section.category, STYLE_HEADER), _p('\u91d1\u984d', STYLE_HEADER)]]
        style_cmds = _base_style() + _header_row_style(0)
        
        for i, item in enumerate(section.items):
            row_idx = i + 1
            indent = '\u3000' * item.relative_depth
            name = f'{indent}{item.account_name}'
            is_bold = item.is_abstract or item.is_total
            s = STYLE_CELL_BOLD if is_bold else STYLE_CELL
            
            data.append([_p(name, s), _pr(item.amount)])
            
            if item.is_total:
                style_cmds.append(('BACKGROUND', (0, row_idx), (1, row_idx), TOTAL_BG))
                style_cmds.append(('LINEABOVE', (0, row_idx), (1, row_idx), 0.5, colors.black))
                style_cmds.append(('LINEBELOW', (0, row_idx), (1, row_idx), 1, colors.black))
            elif item.is_abstract:
                style_cmds.append(('BACKGROUND', (0, row_idx), (1, row_idx), GRAY_BG))

        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle(style_cmds))
        elements.append(t)

    return elements


async def _build_journal_section(year, db) -> List:
    elements = _section_title('\u4ed5\u8a33\u5e33', year)

    s_date, e_date = await get_fiscal_period(year, db)
    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    q = (
        select(Journal)
        .join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m))
        .options(selectinload(Journal.lines))
        .where(Journal.deleted_at == None)
        .where(Journal.journal_date >= s_date)
        .where(Journal.journal_date <= e_date)
        .order_by(Journal.journal_date, Journal.id)
    )
    js = (await db.execute(q)).scalars().all()

    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    accs = {
        a.entity_id: a.name
        for a in (await db.execute(
            select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m))
        )).scalars().all()
    }

    col_widths = [22 * mm, 34 * mm, 24 * mm, 34 * mm, 24 * mm, 42 * mm]
    headers = ['\u65e5\u4ed8', '\u501f\u65b9\u52d8\u5b9a', '\u501f\u65b9\u91d1\u984d', '\u8cb8\u65b9\u52d8\u5b9a', '\u8cb8\u65b9\u91d1\u984d', '\u6458\u8981']
    data = [[_p(h, STYLE_HEADER) for h in headers]]
    style_cmds = _base_style() + _header_row_style(0)

    for j in js:
        debits = [l for l in j.lines if l.side == "debit"]
        credits = [l for l in j.lines if l.side == "credit"]
        max_lines = max(len(debits), len(credits), 1)

        for i in range(max_lines):
            d_name = accs.get(debits[i].account_id, '') if i < len(debits) else ''
            d_amt = debits[i].amount if i < len(debits) else ''
            c_name = accs.get(credits[i].account_id, '') if i < len(credits) else ''
            c_amt = credits[i].amount if i < len(credits) else ''
            data.append([
                _p(str(j.journal_date) if i == 0 else ''),
                _p(d_name), _pr(d_amt),
                _p(c_name), _pr(c_amt),
                _p(j.description or '' if i == 0 else ''),
            ])
        # Separator line between journals
        last_row_idx = len(data) - 1
        style_cmds.append(('LINEBELOW', (0, last_row_idx), (-1, last_row_idx), 0.5, colors.grey))

    if len(data) == 1:
        elements.append(Paragraph('\u30c7\u30fc\u30bf\u306a\u3057', STYLE_CELL))
        return elements

    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(style_cmds))
    elements.append(t)
    return elements


async def _build_general_ledger_section(year, db) -> List:
    elements = _section_title('\u7dcf\u52d8\u5b9a\u5143\u5e33', year)

    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    accs = (await db.execute(
        select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m))
        .where(Account.deleted_at == None).where(Account.is_abstract == 0).order_by(Account.code)
    )).scalars().all()

    col_widths = [24 * mm, 60 * mm, 32 * mm, 32 * mm, 32 * mm]
    headers = ['\u65e5\u4ed8', '\u6458\u8981', '\u501f\u65b9', '\u8cb8\u65b9', '\u6b8b\u9ad8']

    any_data = False
    for acc in accs:
        lines, opening_balance = await fetch_ledger_lines(acc, year, db)
        if not lines and opening_balance == 0:
            continue
        any_data = True

        # Account name header
        elements.append(Spacer(1, 6 * mm))
        elements.append(Paragraph(f'{acc.code}\u3000{acc.name}', STYLE_CELL_BOLD))
        elements.append(Spacer(1, 2 * mm))

        data = [[_p(h, STYLE_HEADER) for h in headers]]
        data.append([_p(''), _p('\u671f\u9996\u6b8b\u9ad8'), _p(''), _p(''), _pr(opening_balance)])
        for l in lines:
            data.append([
                _p(str(l['date'])), _p(l['description'] or ''),
                _pr(l['debit'] if l['debit'] > 0 else ''),
                _pr(l['credit'] if l['credit'] > 0 else ''),
                _pr(l['balance']),
            ])

        style_cmds = _base_style() + _header_row_style(0)
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle(style_cmds))
        
        # Don't wrap the whole table in KeepTogether if it's large. 
        # Just use common table break logic.
        elements.append(t)

    if not any_data:
        elements.append(Paragraph('\u30c7\u30fc\u30bf\u306a\u3057', STYLE_CELL))
    return elements


async def _build_cash_book_section(year, db) -> List:
    elements = _section_title('\u73fe\u91d1\u51fa\u7d0d\u5e33', year)

    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    acc = (await db.execute(
        select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m))
        .where(Account.name == '\u73fe\u91d1').where(Account.deleted_at == None)
    )).scalar_one_or_none()

    if not acc:
        elements.append(Paragraph('\u73fe\u91d1\u79d1\u76ee\u304c\u898b\u3064\u304b\u308a\u307e\u305b\u3093', STYLE_CELL))
        return elements

    lines, opening_balance = await fetch_ledger_lines(acc, year, db)
    col_widths = [24 * mm, 60 * mm, 32 * mm, 32 * mm, 32 * mm]
    headers = ['\u65e5\u4ed8', '\u6458\u8981', '\u53ce\u5165', '\u652f\u51fa', '\u6b8b\u9ad8']
    data = [[_p(h, STYLE_HEADER) for h in headers]]
    data.append([_p(''), _p('\u671f\u9996\u6b8b\u9ad8'), _p(''), _p(''), _pr(opening_balance)])
    for l in lines:
        data.append([
            _p(str(l['date'])), _p(l['description'] or ''),
            _pr(l['debit'] if l['debit'] > 0 else ''),
            _pr(l['credit'] if l['credit'] > 0 else ''),
            _pr(l['balance']),
        ])

    style_cmds = _base_style() + _header_row_style(0)
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(style_cmds))
    elements.append(t)
    return elements


async def _build_expense_book_section(year, db) -> List:
    elements = _section_title('\u7d4c\u8cbb\u5e33', year)

    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    accs = (await db.execute(
        select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m))
        .where(Account.category == 'expense').where(Account.deleted_at == None).where(Account.is_abstract == 0)
        .order_by(Account.code)
    )).scalars().all()

    col_widths = [24 * mm, 91 * mm, 32 * mm, 33 * mm]
    headers = ['\u65e5\u4ed8', '\u6458\u8981', '\u91d1\u984d', '\u7d2f\u8a08']

    any_data = False
    grand_total = 0

    for acc in accs:
        lines, _ = await fetch_ledger_lines(acc, year, db)
        if not lines:
            continue
        any_data = True

        data = [[_p(h, STYLE_HEADER) for h in headers]]
        total = 0
        for l in lines:
            amt = l['debit'] if l['debit'] > 0 else l['credit']
            total += amt
            data.append([_p(str(l['date'])), _p(l['description'] or ''), _pr(amt), _pr(total)])

        grand_total += total

        style_cmds = _base_style() + _header_row_style(0)
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle(style_cmds))

        elements.extend([
            Spacer(1, 4 * mm),
            Paragraph(f'{acc.code} {acc.name}\u3000\u5408\u8a08: {_fmt(total)}', STYLE_CELL_BOLD),
            Spacer(1, 2 * mm),
            t,
        ])

    if any_data:
        elements.extend([
            Spacer(1, 4 * mm),
            Paragraph(f'\u7d4c\u8cbb\u5408\u8a08: {_fmt(grand_total)}', STYLE_CELL_BOLD),
        ])
    else:
        elements.append(Paragraph('\u30c7\u30fc\u30bf\u306a\u3057', STYLE_CELL))

    return elements


async def _build_fixed_asset_section(year, db) -> List:
    elements = _section_title('\u56fa\u5b9a\u8cc7\u7523\u53f0\u5e33', year)

    assets = await get_assets_list(db)
    if not assets:
        elements.append(Paragraph('\u30c7\u30fc\u30bf\u306a\u3057', STYLE_CELL))
        return elements

    # Narrower columns to fit Portrait (Total ~180mm)
    col_widths = [32 * mm, 20 * mm, 22 * mm, 12 * mm, 18 * mm, 18 * mm, 28 * mm, 30 * mm]
    headers = ['\u8cc7\u7523\u540d', '\u53d6\u5f97\u65e5', '\u53d6\u5f97\u4fa1\u984d', '\u8010\u7528', '\u6cd5',
               '\u511f\u5374\u8cbb', '\u7d2f\u8a08\u984d', '\u671f\u672b\u5e33\u7c3f\u4fa1\u984d']
    data = [[_p(h, STYLE_HEADER) for h in headers]]
    style_cmds = _base_style() + _header_row_style(0)

    METHOD_MAP = {'straight_line': '\u5b9a\u984d', 'declining_balance': '\u5b9a\u7387'}

    for a in assets:
        dep = await calculate_depreciation(a.entity_id, year, db)
        data.append([
            _p(a.name),
            _p(str(a.acquisition_date)),
            _pr(a.acquisition_cost),
            _p(str(a.useful_life)),
            _p(METHOD_MAP.get(a.depreciation_method, a.depreciation_method)),
            _pr(dep.depreciation_expense),
            _pr(dep.accumulated_depreciation),
            _pr(dep.book_value),
        ])

    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle(style_cmds))
    elements.append(t)
    return elements


# ========== Main entry point ==========

async def generate_all_reports(year: int, db) -> bytes:
    buf = BytesIO()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN, bottomMargin=MARGIN,
    )

    elements = []

    # 1. PL
    elements.extend(await _build_pl_section(year, db))
    elements.append(PageBreak())

    # 2. BS
    elements.extend(await _build_bs_section(year, db))
    elements.append(PageBreak())

    # 3. Journal
    elements.extend(await _build_journal_section(year, db))
    elements.append(PageBreak())

    # 4. General Ledger
    elements.extend(await _build_general_ledger_section(year, db))
    elements.append(PageBreak())

    # 5. Cash Book
    elements.extend(await _build_cash_book_section(year, db))
    elements.append(PageBreak())

    # 6. Expense Book
    elements.extend(await _build_expense_book_section(year, db))
    elements.append(PageBreak())

    # 7. Fixed Asset Ledger
    elements.extend(await _build_fixed_asset_section(year, db))

    doc.build(elements)
    return buf.getvalue()
