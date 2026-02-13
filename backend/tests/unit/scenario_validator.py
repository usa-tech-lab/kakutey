import asyncio
import os
import shutil
import sys
import subprocess
import time
import httpx
from datetime import date, datetime
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from openpyxl import load_workbook

# backendディレクトリをパスに追加
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import Base, Account, Company, Journal, JournalLine, ClosingStatus, OpeningBalance, FixedAsset
from app.core.seed_etax import seed_etax_accounts

TEST_DB_URL = "sqlite+aiosqlite:///./scenario_test.db"
BASE_URL = "http://localhost:8001" # テスト用ポート

class ScenarioValidator:
    def __init__(self):
        self.engine = create_async_engine(TEST_DB_URL)
        self.AsyncSessionLocal = sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)
        self.server_process = None

    async def start_server(self):
        print(f"[SERVER] Starting backend on {BASE_URL}...")
        env = os.environ.copy()
        env["DATABASE_URL"] = TEST_DB_URL
        # uvicornをサブプロセスで起動
        self.server_process = subprocess.Popen(
            ["uv", "run", "uvicorn", "main:app", "--port", "8001", "--log-level", "warning"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        # 起動待ち
        for i in range(10):
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.get(f"{BASE_URL}/")
                    if resp.status_code == 404 or resp.status_code == 200:
                        print("[SERVER] Server is up!")
                        return
            except:
                pass
            await asyncio.sleep(1)
        raise RuntimeError("Failed to start server")

    def stop_server(self):
        if self.server_process:
            print("[SERVER] Stopping backend...")
            self.server_process.terminate()
            self.server_process.wait()

    async def reset_db(self):
        await self.engine.dispose()
        db_file = "./scenario_test.db"
        if os.path.exists(db_file):
            os.remove(db_file)
        
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        
        async with self.AsyncSessionLocal() as session:
            await seed_etax_accounts(
                session, 
                "data/BScode10_2019.xlsx",
                "data/PLcode10_2019.xlsx"
            )
            session.add(Company(id=1, name="シナリオ検証株式会社", fiscal_year_start_month=1))
            await session.commit()
        print("\n[DB RESET] Database initialized.")

    async def get_account_id(self, name):
        # 勘定科目の取得はAPI経由で行う
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{BASE_URL}/api/accounts")
            accounts = resp.json()
            # 完全一致または部分一致で検索
            for acc in accounts:
                if name in acc['name'] and not acc['is_abstract']:
                    return acc['entity_id']
        raise ValueError(f"Account not found: {name}")

    async def add_journal(self, date_val, description, lines_data):
        payload = {
            "date": date_val.isoformat(),
            "description": description,
            "lines": []
        }
        for line in lines_data:
            acc_id = await self.get_account_id(line['account'])
            payload['lines'].append({
                "side": line['side'],
                "account_id": acc_id,
                "amount": line['amount']
            })
        
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{BASE_URL}/api/journals", json=payload)
            if resp.status_code != 200:
                print(f"Error adding journal: {resp.text}")
                resp.raise_for_status()
            return resp.json()['entity_id']

    async def verify_consistency(self, year, expected):
        # ANSI color codes
        GREEN = "\033[92m"
        RED = "\033[91m"
        RESET = "\033[0m"

        async with httpx.AsyncClient() as client:
            print(f"--- [CHECK API] Year {year} ---")
            pl_resp = await client.get(f"{BASE_URL}/api/financial-statements/pl/{year}")
            bs_resp = await client.get(f"{BASE_URL}/api/financial-statements/bs/{year}")
            
            pl = pl_resp.json()
            bs = bs_resp.json()
            
            errors = []

            def check(condition, label, actual, target, detail=""):
                if condition:
                    print(f"  {GREEN}✅ {label}: {actual} (Expected: {target}) - MATCH{RESET}")
                else:
                    msg = f"  {RED}❌ {label}: {actual} (Expected: {target}) - MISMATCH {detail}{RESET}"
                    print(msg)
                    errors.append(msg)

            # 1. Net Income Check
            if 'net_income' in expected:
                check(pl['net_income'] == expected['net_income'], "Net Income", pl['net_income'], expected['net_income'])
            
            # 2. BS Balance Check
            total_assets = 0
            total_liabilities = 0
            total_equity = 0
            for sec in bs['sections']:
                for item in sec['items']:
                    if item['is_total']:
                        if item['account_name'] == "資産の部": total_assets = item['amount']
                        elif item['account_name'] == "負債の部": total_liabilities = item['amount']
                        elif item['account_name'] == "純資産の部": total_equity = item['amount']
            
            check(bs['is_balanced'], "BS Balance", f"Assets({total_assets})", f"Liab+Eq({total_liabilities + total_equity})")
            
            # 3. Specific Balance Check
            if 'opening_balances' in expected:
                bal_resp = await client.get(f"{BASE_URL}/api/fiscal-year/{year}/balances")
                balances = bal_resp.json()['balances']
                for acc_name, target in expected['opening_balances'].items():
                    acc_id = await self.get_account_id(acc_name)
                    found = False
                    for b in balances:
                        if b['account_id'] == acc_id:
                            check(b['opening_balance'] == target, f"{acc_name} Balance", b['opening_balance'], target)
                            found = True
                            break
                    if not found:
                        msg = f"  {RED}❌ {acc_name}: Not found in balances{RESET}"
                        print(msg)
                        errors.append(msg)

            if errors:
                raise RuntimeError(f"API Verification failed for year {year}")

    async def verify_excel_consistency(self, year, expected):
        """エクセル出力結果の数値を直接検証する"""
        GREEN = "\033[92m"
        RED = "\033[91m"
        RESET = "\033[0m"
        
        print(f"--- [CHECK EXCEL] Year {year} ---")
        async with httpx.AsyncClient() as client:
            # 1. エクスポート実行
            resp = await client.post(f"{BASE_URL}/api/export/execute", json={"target_years": [year]})
            resp.raise_for_status()
            export_path = resp.json()["path"]
            
            # 2. ファイルの特定
            report_file = os.path.join(export_path, f"{year}年度", "帳票", f"財務諸表_{year}.xlsx")
            if not os.path.exists(report_file):
                raise RuntimeError(f"Excel report not found at {report_file}")
            
            # 3. エクセル読み込み
            wb = load_workbook(report_file, data_only=True)
            
            errors = []
            def check_val(actual, target, label):
                if actual == target:
                    print(f"  {GREEN}✅ [Excel] {label}: {actual} - MATCH{RESET}")
                else:
                    msg = f"  {RED}❌ [Excel] {label}: {actual} (Expected: {target}) - MISMATCH{RESET}"
                    print(msg)
                    errors.append(msg)

            def check_exists(path, label):
                if os.path.exists(path):
                    print(f"  {GREEN}✅ [File] {label} exists.{RESET}")
                    return True
                else:
                    msg = f"  {RED}❌ [File] {label} NOT FOUND at {path}{RESET}"
                    print(msg)
                    errors.append(msg)
                    return False

            def get_value_by_label(ws, label):
                last_val = None
                found = False
                for row in ws.iter_rows():
                    if row[0].value is None: continue
                    cell_val = str(row[0].value).strip()
                    if cell_val == label:
                        val = row[1].value
                        found = True
                        try:
                            last_val = int(val) if val is not None else 0
                        except:
                            last_val = val
                return last_val if found else None

            # --- PL検証 ---
            ws_pl = wb["損益計算書"]
            if "net_income" in expected:
                actual_ni = get_value_by_label(ws_pl, "当期純利益")
                # PLになければBSから探す (利益0の場合などにPLに項目が出ない場合があるため)
                if actual_ni is None:
                    actual_ni = get_value_by_label(wb["貸借対照表"], "当期純利益")
                check_val(actual_ni, expected["net_income"], "Net Income")

            # --- BS検証 ---
            ws_bs = wb["貸借対照表"]
            actual_assets = get_value_by_label(ws_bs, "資産合計")
            actual_liabilities = get_value_by_label(ws_bs, "負債合計")
            actual_equity = get_value_by_label(ws_bs, "純資産合計")
            
            # None対策
            actual_assets = actual_assets if actual_assets is not None else 0
            actual_liabilities = actual_liabilities if actual_liabilities is not None else 0
            actual_equity = actual_equity if actual_equity is not None else 0
            
            if "total_assets" in expected:
                check_val(actual_assets, expected["total_assets"], "Total Assets")
            
            # 貸借一致チェック
            if actual_assets != (actual_liabilities + actual_equity):
                msg = f"  {RED}❌ [Excel] BS Imbalance: Assets({actual_assets}) != Liab({actual_liabilities}) + Equity({actual_equity}){RESET}"
                print(msg)
                errors.append(msg)
            else:
                print(f"  {GREEN}✅ [Excel] BS Balance: {actual_assets} = {actual_liabilities + actual_equity}{RESET}")

            # --- 追加帳票の検証 ---
            reports_path = os.path.join(export_path, f"{year}年度", "帳票")
            
            # 1. 総勘定元帳
            gl_path = os.path.join(reports_path, f"総勘定元帳_{year}.xlsx")
            if check_exists(gl_path, "General Ledger"):
                wb_gl = load_workbook(gl_path)
                if "expected_gl_sheets" in expected:
                    for sheet_name in expected["expected_gl_sheets"]:
                        # プレフィックス(code_)が含まれているか部分一致で確認
                        found_sheet = any(sheet_name in s for s in wb_gl.sheetnames)
                        if found_sheet:
                            print(f"  {GREEN}✅ [GL] Sheet '{sheet_name}' found.{RESET}")
                        else:
                            msg = f"  {RED}❌ [GL] Sheet '{sheet_name}' NOT FOUND. (Sheets: {wb_gl.sheetnames}){RESET}"
                            print(msg)
                            errors.append(msg)

            # 2. 現金出納帳
            if expected.get("has_cash", False):
                cb_path = os.path.join(reports_path, f"現金出納帳_{year}.xlsx")
                check_exists(cb_path, "Cash Book")

            # 3. 経費帳
            if "expected_expense_sheets" in expected:
                eb_path = os.path.join(reports_path, f"経費帳_{year}.xlsx")
                if check_exists(eb_path, "Expense Book"):
                    wb_eb = load_workbook(eb_path)
                    for sheet_name in expected["expected_expense_sheets"]:
                        found_sheet = any(sheet_name in s for s in wb_eb.sheetnames)
                        if found_sheet:
                            print(f"  {GREEN}✅ [EB] Sheet '{sheet_name}' found.{RESET}")
                        else:
                            msg = f"  {RED}❌ [EB] Sheet '{sheet_name}' NOT FOUND. (Sheets: {wb_eb.sheetnames}){RESET}"
                            print(msg)
                            errors.append(msg)

            if errors:
                raise RuntimeError(f"Excel Verification failed for year {year}")

    async def execute_closing_api(self, year):
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{BASE_URL}/api/closing/{year}/execute")
            resp.raise_for_status()

    async def reopen_closing_api(self, year):
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{BASE_URL}/api/closing/{year}/reopen")
            resp.raise_for_status()

    async def run_scenario_a(self):
        print("\n=== Scenario A: Freelancer (Service) ===")
        await self.reset_db()
        year = 2026
        await self.add_journal(date(year, 1, 1), "期首", [{'side': 'debit', 'account': '現金', 'amount': 1000000}, {'side': 'credit', 'account': '元入金', 'amount': 1000000}])
        await self.add_journal(date(year, 2, 1), "売上", [{'side': 'debit', 'account': '普通預金', 'amount': 300000}, {'side': 'credit', 'account': '商品売上高', 'amount': 300000}])
        await self.add_journal(date(year, 3, 1), "経費", [{'side': 'debit', 'account': '消耗品費', 'amount': 10000}, {'side': 'credit', 'account': '現金', 'amount': 10000}])
        
        expected = {
            'net_income': 290000, 
            'total_assets': 1290000,
            'expected_gl_sheets': ['現金', '普通預金', '商品売上高', '消耗品費'],
            'has_cash': True,
            'expected_expense_sheets': ['消耗品費']
        }
        await self.verify_consistency(year, expected)
        await self.verify_excel_consistency(year, expected) # Excel検証追加
        
        await self.execute_closing_api(year)
        await self.verify_consistency(year + 1, {'opening_balances': {'現金': 990000, '普通預金': 300000}})

    async def run_scenario_b(self):
        print("\n=== Scenario B: Retail (Inventory) ===")
        await self.reset_db()
        year = 2026
        await self.add_journal(date(year, 1, 1), "開始", [{'side': 'debit', 'account': '現金', 'amount': 2000000}, {'side': 'credit', 'account': '元入金', 'amount': 2000000}])
        await self.add_journal(date(year, 2, 1), "仕入", [{'side': 'debit', 'account': '当期商品仕入高', 'amount': 1000000}, {'side': 'credit', 'account': '現金', 'amount': 1000000}])
        await self.add_journal(date(year, 3, 1), "売上", [{'side': 'debit', 'account': '現金', 'amount': 1500000}, {'side': 'credit', 'account': '商品売上高', 'amount': 1500000}])
        await self.add_journal(date(year, 12, 31), "期末棚卸", [{'side': 'debit', 'account': '商品', 'amount': 200000}, {'side': 'credit', 'account': '商品期末たな卸高', 'amount': 200000}])
        
        expected = {
            'net_income': 700000, 
            'total_assets': 2700000,
            'expected_gl_sheets': ['現金', '商品', '商品売上高', '当期商品仕入高'],
            'has_cash': True
        }
        await self.verify_consistency(year, expected)
        await self.verify_excel_consistency(year, expected) # Excel検証追加

    async def run_scenario_c(self):
        print("\n=== Scenario C: Fixed Assets (Depreciation) ===")
        await self.reset_db()
        year = 2026
        await self.add_journal(date(year, 1, 1), "開始", [{'side': 'debit', 'account': '現金', 'amount': 5000000}, {'side': 'credit', 'account': '元入金', 'amount': 5000000}])
        
        # 固定資産の登録はまだAPI化されていない（Journal登録時にDB直書きだった）
        # なのでJournalを登録し、そのeidを取得してFixedAssetを手動で登録（ここだけDBアクセス）
        pc_eid = await self.add_journal(date(year, 7, 1), "PC購入", [{'side': 'debit', 'account': '工具器具備品', 'amount': 240000}, {'side': 'credit', 'account': '現金', 'amount': 240000}])
        
        async with self.AsyncSessionLocal() as session:
            session.add(FixedAsset(
                entity_id=1, revision=1, name="PC", 
                acquisition_date=date(year, 7, 1), acquisition_cost=240000, 
                useful_life=4, depreciation_method="straight_line", 
                purchase_journal_entity_id=pc_eid
            ))
            await session.commit()
        
        await self.execute_closing_api(year)
        expected_closed = {
            'net_income': -30000,
            'expected_gl_sheets': ['工具器具備品', '減価償却費'],
            'expected_expense_sheets': ['減価償却費']
        }
        await self.verify_consistency(year, expected_closed)
        await self.verify_excel_consistency(year, expected_closed) # Excel検証追加
        
        await self.reopen_closing_api(year)
        expected_open = {'net_income': 0}
        await self.verify_consistency(year, expected_open)
        await self.verify_excel_consistency(year, expected_open) # Excel検証追加

    async def run_scenario_d(self):
        print("\n=== Scenario D: Multi-Year Closing (2 Years) ===")
        await self.reset_db()
        year1 = 2026
        await self.add_journal(date(year1, 1, 1), "1年目期首", [{'side': 'debit', 'account': '現金', 'amount': 1000000}, {'side': 'credit', 'account': '元入金', 'amount': 1000000}])
        await self.add_journal(date(year1, 6, 1), "1年目売上", [{'side': 'debit', 'account': '現金', 'amount': 500000}, {'side': 'credit', 'account': '商品売上高', 'amount': 500000}])
        await self.execute_closing_api(year1)

        year2 = 2027
        await self.verify_consistency(year2, {'opening_balances': {'元入金': 1500000}})
        await self.add_journal(date(year2, 5, 1), "2年目売上", [{'side': 'debit', 'account': '現金', 'amount': 400000}, {'side': 'credit', 'account': '商品売上高', 'amount': 400000}])
        await self.execute_closing_api(year2)

        year3 = 2028
        expected_y3 = {'opening_balances': {'現金': 1900000}}
        await self.verify_consistency(year3, expected_y3)
        # 3年目の期首残高が反映された状態のエクスポートをチェック
        # (BSの「資産合計」が1,900,000であることを確認)
        await self.verify_excel_consistency(year3, {'total_assets': 1900000})

    async def run_all(self):
        try:
            for run_func in [self.run_scenario_a, self.run_scenario_b, self.run_scenario_c, self.run_scenario_d]:
                await self.start_server()
                try:
                    await run_func()
                finally:
                    self.stop_server()
            
            print("\n" + "="*30)
            print("SCENARIO VALIDATION (API + EXCEL) COMPLETED.")
            print("="*30)
        finally:
            await self.engine.dispose()
            if os.path.exists("./scenario_test.db"):
                os.remove("./scenario_test.db")

if __name__ == "__main__":
    validator = ScenarioValidator()
    asyncio.run(validator.run_all())