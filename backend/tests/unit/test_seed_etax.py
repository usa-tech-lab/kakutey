import pytest
import os
from sqlalchemy import select, func
from models import Base, Account
from app.core.seed_etax import seed_etax_accounts
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
    await engine.dispose()

@pytest.mark.asyncio
async def test_seed_etax_accounts(db_session):
    # Check if files exist (in test environment they should be at ../docs/...)
    bs_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/BScode10_2019.xlsx"))
    pl_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/PLcode10_2019.xlsx"))
    
    assert os.path.exists(bs_path), f"BS Excel not found at {bs_path}"
    assert os.path.exists(pl_path), f"PL Excel not found at {pl_path}"

    # Run seeder
    await seed_etax_accounts(db_session, bs_path, pl_path)
    
    # Verify BS account
    result = await db_session.execute(select(Account).where(Account.standard_code == "10A100020"))
    cash_acc = result.scalar_one_or_none()
    assert cash_acc is not None
    assert cash_acc.name == "現金及び預金"
    assert cash_acc.report_type == "BS"
    assert cash_acc.category == "asset"
    
    # Verify PL account
    result = await db_session.execute(select(Account).where(Account.standard_code == "10D100030"))
    sales_acc = result.scalar_one_or_none()
    assert sales_acc is not None
    assert sales_acc.name == "売上高"
    assert sales_acc.report_type == "PL"
    assert sales_acc.category == "revenue"

    # --- 注入成功の確認（修正前は未作成だった科目） ---
    # 旅費交通費 (code=821) が注入されていること
    result = await db_session.execute(
        select(Account).where(Account.code == "821", Account.is_abstract == 0)
    )
    travel_acc = result.scalar_one_or_none()
    assert travel_acc is not None, "旅費交通費 (821) が注入されていない"
    assert travel_acc.name == "旅費交通費"

    # 給料手当 (code=812) が注入されていること
    result = await db_session.execute(
        select(Account).where(Account.code == "812", Account.is_abstract == 0)
    )
    salary_acc = result.scalar_one_or_none()
    assert salary_acc is not None, "給料手当 (812) が注入されていない"
    assert salary_acc.name == "給料手当"

    # --- 同名単一子の非注入確認 ---
    # 通信費 (10E200180) は注入なしで leaf のまま
    result = await db_session.execute(
        select(Account).where(Account.standard_code == "10E200180")
    )
    comm_acc = result.scalar_one_or_none()
    assert comm_acc is not None, "通信費 (10E200180) が見つからない"
    assert comm_acc.is_abstract == 0, "通信費 (10E200180) が abstract 化されている"

    # 消耗品費 (10E200200) は注入なしで leaf のまま
    result = await db_session.execute(
        select(Account).where(Account.standard_code == "10E200200")
    )
    supply_acc = result.scalar_one_or_none()
    assert supply_acc is not None, "消耗品費 (10E200200) が見つからない"
    assert supply_acc.is_abstract == 0, "消耗品費 (10E200200) が abstract 化されている"

    # --- 既存 leaf の保持確認 ---
    # 旅費及び交通費 (10E201230) は leaf のまま
    result = await db_session.execute(
        select(Account).where(Account.standard_code == "10E201230")
    )
    travel_leaf = result.scalar_one_or_none()
    assert travel_leaf is not None, "旅費及び交通費 (10E201230) が見つからない"
    assert travel_leaf.is_abstract == 0, "旅費及び交通費 (10E201230) が abstract 化されている"
