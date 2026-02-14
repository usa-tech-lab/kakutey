import asyncio
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from models import Base, Company
from app.core.seed_etax import seed_etax_accounts

TEST_PORT = 8001
BASE_URL = f"http://localhost:{TEST_PORT}"
BACKEND_DIR = Path(__file__).parent.parent.parent

# ANSI color codes
GREEN = "\033[92m"
RED = "\033[91m"
CYAN = "\033[96m"
DIM = "\033[2m"
RESET = "\033[0m"


def _log(msg: str):
    """テストログ出力（pytest -s で表示）"""
    print(msg, flush=True)


def _init_test_db(data_dir: Path):
    """DB初期化: テーブル作成 + e-tax科目シード + Company作成"""
    db_path = data_dir / "kakutey.db"
    db_url = f"sqlite+aiosqlite:///{db_path.as_posix()}"

    bs_path = str(BACKEND_DIR / "data" / "BScode10_2019.xlsx")
    pl_path = str(BACKEND_DIR / "data" / "PLcode10_2019.xlsx")

    async def _init():
        engine = create_async_engine(db_url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            await seed_etax_accounts(session, bs_path, pl_path)
            session.add(Company(id=1, name="統合テスト株式会社", fiscal_year_start_month=1))
            await session.commit()
        await engine.dispose()

    asyncio.run(_init())


def _wait_for_server(timeout: int = 15):
    """サーバーのヘルスチェック（同期）"""
    for _ in range(timeout):
        try:
            resp = httpx.get(f"{BASE_URL}/", timeout=2.0)
            if resp.status_code in (200, 404):
                return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError(f"Server failed to start within {timeout}s")


@pytest.fixture
def server(tmp_path):
    """テストごとにDB初期化 + uvicornサーバー起動/停止"""
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    _init_test_db(data_dir)

    env = os.environ.copy()
    env["KAKUTEY_DATA_DIR"] = str(data_dir)

    # -s (no capture) が有効ならサーバーログを stderr に流す
    capturing = not sys.stdout.isatty()
    server_stderr = None if not capturing else subprocess.PIPE

    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", str(TEST_PORT), "--log-level", "warning"],
        env=env,
        cwd=str(BACKEND_DIR),
        stdout=subprocess.PIPE,
        stderr=server_stderr,
    )

    try:
        _wait_for_server()
    except RuntimeError:
        process.terminate()
        process.wait(timeout=10)
        raise

    yield process

    process.terminate()
    process.wait(timeout=10)


@pytest.fixture
async def api(server):
    """httpx AsyncClient（テストサーバー接続済み）"""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        yield client


class ApiHelper:
    """統合テスト用APIヘルパー"""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._account_cache: dict[str, int] = {}

    async def get_account_id(self, name: str) -> int:
        """科目名からentity_idを取得（キャッシュ付き）"""
        if name in self._account_cache:
            return self._account_cache[name]

        resp = await self.client.get("/api/accounts")
        resp.raise_for_status()
        for acc in resp.json():
            if not acc["is_abstract"]:
                self._account_cache[acc["name"]] = acc["entity_id"]

        if name in self._account_cache:
            return self._account_cache[name]
        raise ValueError(f"Account not found: {name}")

    async def add_journal(
        self,
        date_val: date,
        description: str,
        lines: list[dict],
    ) -> int:
        """仕訳登録。lines: [{"side": "debit", "account": "現金", "amount": 1000}]"""
        payload = {
            "date": date_val.isoformat(),
            "description": description,
            "lines": [],
        }
        for line in lines:
            acc_id = await self.get_account_id(line["account"])
            payload["lines"].append({
                "side": line["side"],
                "account_id": acc_id,
                "amount": line["amount"],
            })

        resp = await self.client.post("/api/journals", json=payload)
        assert resp.status_code == 200, f"Journal creation failed: {resp.text}"
        eid = resp.json()["entity_id"]
        lines_str = " / ".join(f"{l['account']}({l['side']}) {l['amount']:,}" for l in lines)
        _log(f"  {DIM}[journal] {date_val} {description}: {lines_str}{RESET}")
        return eid

    async def update_journal(
        self,
        entity_id: int,
        date_val: date,
        description: str,
        lines: list[dict],
        expected_revision: int,
    ) -> dict:
        """仕訳修正"""
        payload = {
            "date": date_val.isoformat(),
            "description": description,
            "expected_revision": expected_revision,
            "lines": [],
            "evidence_ids": [],
        }
        for line in lines:
            acc_id = await self.get_account_id(line["account"])
            payload["lines"].append({
                "side": line["side"],
                "account_id": acc_id,
                "amount": line["amount"],
            })

        resp = await self.client.put(f"/api/journals/{entity_id}", json=payload)
        assert resp.status_code == 200, f"Journal update failed: {resp.text}"
        _log(f"  {DIM}[update] eid={entity_id} rev{expected_revision}→rev{expected_revision+1}: {description}{RESET}")
        return resp.json()

    async def delete_journal(self, entity_id: int) -> None:
        """仕訳削除（論理削除）"""
        resp = await self.client.delete(f"/api/journals/{entity_id}")
        assert resp.status_code == 200, f"Journal delete failed: {resp.text}"
        _log(f"  {DIM}[delete] eid={entity_id}{RESET}")

    async def execute_closing(self, year: int) -> None:
        """決算実行"""
        resp = await self.client.post(f"/api/closing/{year}/execute")
        assert resp.status_code == 200, f"Closing failed: {resp.text}"
        _log(f"  {CYAN}[closing] {year}年度 決算実行{RESET}")

    async def reopen_closing(self, year: int) -> None:
        """決算取消"""
        resp = await self.client.post(f"/api/closing/{year}/reopen")
        assert resp.status_code == 200, f"Reopen failed: {resp.text}"
        _log(f"  {CYAN}[reopen] {year}年度 決算取消{RESET}")

    async def create_fixed_asset(
        self,
        name: str,
        acquisition_date: date,
        acquisition_cost: int,
        useful_life: int,
        depreciation_method: str = "straight_line",
        purchase_journal_entity_id: int | None = None,
    ) -> dict:
        """固定資産登録"""
        payload = {
            "name": name,
            "acquisition_date": acquisition_date.isoformat(),
            "acquisition_cost": acquisition_cost,
            "useful_life": useful_life,
            "depreciation_method": depreciation_method,
        }
        if purchase_journal_entity_id is not None:
            payload["purchase_journal_entity_id"] = purchase_journal_entity_id

        resp = await self.client.post("/api/fixed-assets", json=payload)
        assert resp.status_code == 200, f"Fixed asset creation failed: {resp.text}"
        _log(f"  {DIM}[asset] {name}: {acquisition_cost:,}円 ({depreciation_method}, {useful_life}年){RESET}")
        return resp.json()

    async def link_depreciation_journal(
        self, asset_entity_id: int, journal_entity_id: int
    ) -> None:
        """固定資産に償却仕訳を紐づけ"""
        resp = await self.client.post(
            f"/api/fixed-assets/{asset_entity_id}/depreciation-links",
            json={"journal_entity_id": journal_entity_id},
        )
        assert resp.status_code == 200, f"Depreciation link failed: {resp.text}"
        _log(f"  {DIM}[dep-link] asset={asset_entity_id} ← journal={journal_entity_id}{RESET}")

    async def get_fixed_assets(self) -> list[dict]:
        """固定資産一覧取得"""
        resp = await self.client.get("/api/fixed-assets")
        resp.raise_for_status()
        return resp.json()

    async def get_pl(self, year: int) -> dict:
        resp = await self.client.get(f"/api/financial-statements/pl/{year}")
        resp.raise_for_status()
        return resp.json()

    async def get_bs(self, year: int) -> dict:
        resp = await self.client.get(f"/api/financial-statements/bs/{year}")
        resp.raise_for_status()
        return resp.json()

    async def get_balances(self, year: int) -> dict:
        resp = await self.client.get(f"/api/fiscal-year/{year}/balances")
        resp.raise_for_status()
        return resp.json()

    async def verify_pl_net_income(self, year: int, expected: int) -> None:
        """当期純利益を検証"""
        pl = await self.get_pl(year)
        actual = pl["net_income"]
        if actual == expected:
            _log(f"  {GREEN}✓ PL {year}: net_income = {actual:,} (expected: {expected:,}){RESET}")
        else:
            _log(f"  {RED}✗ PL {year}: net_income = {actual:,} (expected: {expected:,}){RESET}")
        assert actual == expected, (
            f"PL net_income mismatch for year {year}: "
            f"got {actual}, expected {expected}"
        )

    async def verify_bs_balanced(self, year: int) -> None:
        """貸借一致を検証"""
        bs = await self.get_bs(year)
        balanced = bs["is_balanced"]

        # BS合計値を取得
        total_assets = total_liabilities = total_equity = 0
        for sec in bs.get("sections", []):
            for item in sec.get("items", []):
                if item.get("is_total"):
                    name = item["account_name"]
                    if name == "資産の部":
                        total_assets = item["amount"]
                    elif name == "負債の部":
                        total_liabilities = item["amount"]
                    elif name == "純資産の部":
                        total_equity = item["amount"]

        if balanced:
            _log(
                f"  {GREEN}✓ BS {year}: balanced "
                f"(資産={total_assets:,} / 負債+純資産={total_liabilities + total_equity:,}){RESET}"
            )
        else:
            _log(
                f"  {RED}✗ BS {year}: NOT balanced "
                f"(資産={total_assets:,} / 負債+純資産={total_liabilities + total_equity:,}){RESET}"
            )
        assert balanced is True, f"BS is not balanced for year {year}"

    async def verify_opening_balances(
        self, year: int, expected: dict[str, int]
    ) -> None:
        """翌年度の開始残高を検証"""
        balances_data = await self.get_balances(year)
        balances = balances_data["balances"]
        for acc_name, target in expected.items():
            acc_id = await self.get_account_id(acc_name)
            found = False
            for b in balances:
                if b["account_id"] == acc_id:
                    actual = b["opening_balance"]
                    if actual == target:
                        _log(f"  {GREEN}✓ {year} opening: {acc_name} = {actual:,} (expected: {target:,}){RESET}")
                    else:
                        _log(f"  {RED}✗ {year} opening: {acc_name} = {actual:,} (expected: {target:,}){RESET}")
                    assert actual == target, (
                        f"Opening balance mismatch for {acc_name} in year {year}: "
                        f"got {actual}, expected {target}"
                    )
                    found = True
                    break
            assert found, f"Account {acc_name} not found in balances for year {year}"


@pytest.fixture
async def helper(api) -> ApiHelper:
    """ApiHelper インスタンス"""
    return ApiHelper(api)
