import os
import shutil
import asyncio
import re
import calendar
from datetime import datetime, date
from typing import Tuple
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side
from models import Account, Company, Journal, JournalLine, Evidence, JournalEvidenceLink, ClosingStatus, OpeningBalance
from app.services.fiscal_year import calculate_balances
from app.services.financial_statement import calculate_hierarchical_balances, get_pl_data, get_bs_data
from app.core.database import AsyncSessionLocal

def sanitize_filename(filename):
    return re.sub(r'[\\/*?:\"<>|]', "_", filename)


async def get_fiscal_period(year, db) -> Tuple[date, date]:
    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    sm = comp.fiscal_year_start_month if comp else 1
    s_date = date(year, sm, 1)
    ey = year if sm == 1 else year + 1
    em = 12 if sm == 1 else sm - 1
    _, last_day = calendar.monthrange(ey, em)
    e_date = date(ey, em, last_day)
    return s_date, e_date


async def fetch_ledger_lines(acc, year, db) -> Tuple[list, int]:
    s_date, e_date = await get_fiscal_period(year, db)

    # 期首残高の取得
    opening_balance = 0
    prev_st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year - 1))).scalar_one_or_none()
    if prev_st and prev_st.status == "closed":
        ob_res = (await db.execute(select(OpeningBalance).where(OpeningBalance.year == year).where(OpeningBalance.account_id == acc.entity_id))).scalar_one_or_none()
        if ob_res:
            opening_balance = ob_res.balance

    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    q = select(JournalLine, Journal.journal_date, Journal.description).join(Journal, (JournalLine.journal_entity_id == Journal.entity_id) & (JournalLine.journal_revision == Journal.revision)).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(JournalLine.account_id == acc.entity_id).where(Journal.deleted_at == None).where(Journal.journal_date >= s_date).where(Journal.journal_date <= e_date)

    rows = (await db.execute(q.order_by(Journal.journal_date, Journal.id))).all()

    lines = []
    bal = opening_balance
    for r in rows:
        d = r.JournalLine.amount if r.JournalLine.side == "debit" else 0
        c = r.JournalLine.amount if r.JournalLine.side == "credit" else 0
        if acc.category in ["asset", "expense"]: bal += (d - c)
        else: bal += (c - d)
        lines.append({"date": r.journal_date, "description": r.description, "debit": d, "credit": c, "balance": bal})

    return lines, opening_balance


class ExportManager:
    def __init__(self, output_base_dir, session_factory=None):
        self.output_base_dir = output_base_dir
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.export_dir = os.path.join(output_base_dir, f"export_{self.timestamp}")
        self.upload_dir = os.getenv("UPLOAD_DIR", "./uploads")
        self.session_factory = session_factory or AsyncSessionLocal

    async def run_export(self, target_years=None):
        os.makedirs(self.export_dir, exist_ok=True)
        async with self.session_factory() as db:
            years = target_years
            if not years:
                # 全年度を取得
                years = (await db.execute(select(ClosingStatus.year))).scalars().all()
                if not years:
                    # ClosingStatusにない場合はJournalから取得
                    min_date = (await db.execute(select(func.min(Journal.journal_date)))).scalar()
                    if min_date:
                        years = [min_date.year] # 簡易的に。実際は会計期間に合わせる必要があるが、一旦現在の実装に合わせる
                    else:
                        print("エクスポート対象のデータがありません。")
                        return

            for year in years:
                await self.export_year(year, db)
        
        print(f"エクスポート完了: {self.export_dir}")
        return self.export_dir

    async def export_year(self, year, db):
        year_dir = os.path.join(self.export_dir, f"{year}年度")
        reports_dir = os.path.join(year_dir, "帳票")
        evidence_dir = os.path.join(year_dir, "証跡")
        os.makedirs(reports_dir, exist_ok=True)
        os.makedirs(evidence_dir, exist_ok=True)

        # 1. 財務諸表エクセルの生成
        await self.generate_financial_statements(year, reports_dir, db)

        # 2. 仕訳帳エクセルの生成
        await self.generate_journal_book(year, reports_dir, db)

        # 3. 総勘定元帳エクセルの生成
        await self.generate_general_ledger(year, reports_dir, db)

        # 4. 現金出納帳エクセルの生成
        await self.generate_cash_book(year, reports_dir, db)

        # 5. 経費帳エクセルの生成
        await self.generate_expense_book(year, reports_dir, db)

        # 6. 帳票PDF生成
        try:
            from app.services.pdf_generator import generate_all_reports
            pdf_bytes = await generate_all_reports(year, db)
            pdf_path = os.path.join(reports_dir, f"帳票_{year}.pdf")
            with open(pdf_path, 'wb') as f:
                f.write(pdf_bytes)
        except Exception as e:
            print(f"PDF生成エラー: {e}")

        # 7. 証跡ファイルのエクスポート
        await self.copy_evidences(year, evidence_dir, db)

    async def get_fiscal_period(self, year, db):
        return await get_fiscal_period(year, db)

    async def generate_general_ledger(self, year, output_dir, db):
        sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
        accs = (await db.execute(select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.deleted_at == None).order_by(Account.code))).scalars().all()
        
        wb = Workbook()
        # デフォルトのシートを削除するために後で最初のシートを調整
        first = True
        
        for acc in accs:
            lines, opening_balance = await self.fetch_ledger_lines(acc, year, db)
            if not lines and opening_balance == 0:
                continue
            
            ws = wb.active if first else wb.create_sheet()
            ws.title = sanitize_filename(f"{acc.code}_{acc.name}")[:31] # Excelシート名制限
            first = False
            
            ws.append(["日付", "摘要", "借方金額", "貸方金額", "差引残高"])
            # 期首残高
            ws.append(["", "期首残高", "", "", opening_balance])
            
            for l in lines:
                ws.append([l["date"], l["description"], l["debit"], l["credit"], l["balance"]])

        if first: # データが一つもなかった場合
            wb.active.title = "データなし"

        file_path = os.path.join(output_dir, f"総勘定元帳_{year}.xlsx")
        wb.save(file_path)

    async def generate_cash_book(self, year, output_dir, db):
        sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
        acc = (await db.execute(select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.name == "現金").where(Account.deleted_at == None))).scalar_one_or_none()
        
        if not acc:
            return

        wb = Workbook()
        ws = wb.active
        ws.title = "現金出納帳"
        
        lines, opening_balance = await self.fetch_ledger_lines(acc, year, db)
        ws.append(["日付", "摘要", "借方金額", "貸方金額", "差引残高"])
        ws.append(["", "期首残高", "", "", opening_balance])
        for l in lines:
            ws.append([l["date"], l["description"], l["debit"], l["credit"], l["balance"]])

        file_path = os.path.join(output_dir, f"現金出納帳_{year}.xlsx")
        wb.save(file_path)

    async def generate_expense_book(self, year, output_dir, db):
        sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
        accs = (await db.execute(select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.category == "expense").where(Account.deleted_at == None).order_by(Account.code))).scalars().all()
        
        wb = Workbook()
        first = True
        
        for acc in accs:
            lines, _ = await self.fetch_ledger_lines(acc, year, db)
            if not lines:
                continue
            
            ws = wb.active if first else wb.create_sheet()
            ws.title = sanitize_filename(f"{acc.code}_{acc.name}")[:31]
            first = False
            
            ws.append(["日付", "摘要", "金額", "累計"])
            total = 0
            for l in lines:
                amt = l["debit"] if l["debit"] > 0 else l["credit"]
                total += amt
                ws.append([l["date"], l["description"], amt, total])

        if first:
            wb.active.title = "データなし"

        file_path = os.path.join(output_dir, f"経費帳_{year}.xlsx")
        wb.save(file_path)

    async def fetch_ledger_lines(self, acc, year, db):
        return await fetch_ledger_lines(acc, year, db)

    async def generate_financial_statements(self, year, output_dir, db):
        wb = Workbook()
        
        # --- 合計残高試算表 (TB) ---
        ws_tb = wb.active
        ws_tb.title = "合計残高試算表"
        balances = await calculate_balances(year, db)
        headers = ["勘定科目", "期首残高", "当期残高"]
        ws_tb.append(headers)
        for b in balances:
            ws_tb.append([b.account_name, b.opening_balance, b.current_balance])

        # --- 損益計算書 (PL) ---
        ws_pl = wb.create_sheet("損益計算書")
        pl_data = await get_pl_data(year, db)
        ws_pl.append(["項目", "金額"])
        for item in pl_data.items:
            indent = "  " * item.relative_depth
            if item.is_abstract and not item.is_total:
                ws_pl.append([f"{indent}{item.account_name}", ""])
            else:
                ws_pl.append([f"{indent}{item.account_name}", item.amount])

        # --- 貸借対照表 (BS) ---
        ws_bs = wb.create_sheet("貸借対照表")
        bs_data = await get_bs_data(year, db)
        ws_bs.append(["項目", "金額"])
        for section in bs_data.sections:
            ws_bs.append([f"[{section.category}]", ""])
            for item in section.items:
                indent = "  " * item.relative_depth
                ws_bs.append([f"{indent}{item.account_name}", item.amount])

        # --- 固定資産台帳 ---
        from app.services.fixed_asset import get_assets_list as get_assets, calculate_depreciation as get_dep
        assets = await get_assets(db)
        if assets:
            ws_fa = wb.create_sheet("固定資産台帳")
            ws_fa.append(["資産名", "取得日", "取得価額", "耐用年数", "償却方法", "当期償却額", "当期末帳簿価額"])
            for a in assets:
                dep = await get_dep(a.entity_id, year, db)
                ws_fa.append([
                    a.name, a.acquisition_date, a.acquisition_cost, 
                    a.useful_life, a.depreciation_method, 
                    dep.depreciation_expense, dep.book_value
                ])

        file_path = os.path.join(output_dir, f"財務諸表_{year}.xlsx")
        wb.save(file_path)

    async def generate_journal_book(self, year, output_dir, db):
        wb = Workbook()
        ws = wb.active
        ws.title = "仕訳帳"
        
        # 会計期間の開始・終了日を取得
        s_date, e_date = await self.get_fiscal_period(year, db)

        # 最新の仕訳を取得
        sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
        q = select(Journal).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m))\
            .options(selectinload(Journal.lines)).where(Journal.deleted_at == None)\
            .where(Journal.journal_date >= s_date).where(Journal.journal_date <= e_date)\
            .order_by(Journal.journal_date, Journal.id) 
        
        js = (await db.execute(q)).scalars().all()
        
        # 科目名取得用マップ
        sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
        accs = {a.entity_id: a.name for a in (await db.execute(select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)))).scalars().all()}

        ws.append(["日付", "借方勘定", "借方金額", "貸方勘定", "貸方金額", "摘要"])
        for j in js:
            max_lines = max(len([l for l in j.lines if l.side == "debit"]), len([l for l in j.lines if l.side == "credit"]))
            debits = [l for l in j.lines if l.side == "debit"]
            credits = [l for l in j.lines if l.side == "credit"]
            
            for i in range(max_lines):
                d_acc = accs.get(debits[i].account_id, "") if i < len(debits) else ""
                d_amt = debits[i].amount if i < len(debits) else ""
                c_acc = accs.get(credits[i].account_id, "") if i < len(credits) else ""
                c_amt = credits[i].amount if i < len(credits) else ""
                
                row = [
                    j.journal_date if i == 0 else "",
                    d_acc, d_amt,
                    c_acc, c_amt,
                    j.description if i == 0 else ""
                ]
                ws.append(row)

        file_path = os.path.join(output_dir, f"仕訳帳_{year}.xlsx")
        wb.save(file_path)

    async def copy_evidences(self, year, output_dir, db):
        # 年度に紐づく証跡を特定
        s_date, e_date = await self.get_fiscal_period(year, db)

        # 仕訳に紐づく証跡を取得
        sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
        q = (
            select(Evidence, Journal.journal_date, Journal.description)
            .join(JournalEvidenceLink, Evidence.entity_id == JournalEvidenceLink.evidence_entity_id)
            .join(Journal, (JournalEvidenceLink.journal_entity_id == Journal.entity_id) & (JournalEvidenceLink.journal_revision == Journal.revision))
            .join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m))
            .where(Journal.journal_date >= s_date)
            .where(Journal.journal_date <= e_date)
            .where(Evidence.deleted_at == None)
        )
        
        results = (await db.execute(q)).all()
        
        for ev, j_date, j_desc in results:
            src_path = os.path.join(self.upload_dir, ev.file_id)
            if not os.path.exists(src_path):
                continue
            
            ext = os.path.splitext(ev.file_id)[1]
            safe_desc = sanitize_filename(j_desc or "摘要なし")
            # ファイル名: 2024-01-01_内容_ID.ext
            new_name = f"{j_date}_{safe_desc}_{ev.entity_id}{ext}"
            dest_path = os.path.join(output_dir, new_name)
            
            shutil.copy2(src_path, dest_path)

if __name__ == "__main__":
    from pathlib import Path
    downloads_path = Path.home() / "Downloads"
    output_dir = str(downloads_path) if downloads_path.exists() else "./"
    manager = ExportManager(output_dir)
    asyncio.run(manager.run_export())
