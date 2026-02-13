import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Account, Journal, JournalLine, Company
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from datetime import date

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        # Create company
        session.add(Company(id=1, name="Test Co", fiscal_year_start_month=1))
        await session.commit()
        yield session
    await engine.dispose()

@pytest.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_financial_statements_api(client, db_session):
    # 1. Setup Accounts — BS階層ツリー
    bs_root = Account(entity_id=100, revision=1, code="SYS_BS", name="貸借対照表", category="asset", report_type="BS", is_abstract=1, parent_entity_id=None)
    asset_part = Account(entity_id=101, revision=1, code="SYS_A", name="資産の部", category="asset", report_type="BS", is_abstract=1, parent_entity_id=100)
    current_assets = Account(entity_id=102, revision=1, code="SYS_CA", name="流動資産", category="asset", report_type="BS", is_abstract=1, parent_entity_id=101)
    liab_equity = Account(entity_id=103, revision=1, code="SYS_LE", name="負債純資産", category="liability", report_type="BS", is_abstract=1, parent_entity_id=100)
    liability_part = Account(entity_id=104, revision=1, code="SYS_L", name="負債の部", category="liability", report_type="BS", is_abstract=1, parent_entity_id=103)
    equity_part = Account(entity_id=105, revision=1, code="SYS_E", name="純資産の部", category="equity", report_type="BS", is_abstract=1, parent_entity_id=103)

    # BS末端科目
    acc1 = Account(entity_id=1, revision=1, code="100", name="現金", category="asset", report_type="BS", report_category="流動資産", standard_code="10A100020", parent_entity_id=102)

    # PL階層ツリー
    pl_root = Account(entity_id=200, revision=1, code="SYS_PL", name="損益計算書", category="revenue", report_type="PL", is_abstract=1, parent_entity_id=None)
    revenue_section = Account(entity_id=201, revision=1, code="SYS_REV", name="売上高", category="revenue", report_type="PL", report_category="売上高", standard_code="10D100010", is_abstract=1, parent_entity_id=200)
    cogs_section = Account(entity_id=202, revision=1, code="SYS_COGS", name="売上原価", category="expense", report_type="PL", report_category="売上原価", standard_code="10E100010", is_abstract=1, parent_entity_id=200)

    # PL小計ノード（売上総利益）
    gross_profit = Account(entity_id=203, revision=1, code="SYS_GP", name="売上総利益", category="revenue", report_type="PL", standard_code="10F000010", is_abstract=0, parent_entity_id=200)

    # PL末端科目
    acc2 = Account(entity_id=2, revision=1, code="400", name="売上高", category="revenue", report_type="PL", report_category="売上高", standard_code="10D100030", parent_entity_id=201)
    acc3 = Account(entity_id=3, revision=1, code="500", name="仕入高", category="expense", report_type="PL", report_category="売上原価", standard_code="10D200030", parent_entity_id=202)

    db_session.add_all([bs_root, asset_part, current_assets, liab_equity, liability_part, equity_part, acc1, pl_root, revenue_section, cogs_section, gross_profit, acc2, acc3])
    await db_session.commit()

    # 2. Add Journals
    j1 = Journal(entity_id=1, revision=1, journal_date=date(2025, 1, 10), description="売上")
    db_session.add(j1)
    await db_session.flush()
    db_session.add_all([
        JournalLine(journal_entity_id=1, journal_revision=1, side="debit", account_id=1, amount=1000),
        JournalLine(journal_entity_id=1, journal_revision=1, side="credit", account_id=2, amount=1000)
    ])

    j2 = Journal(entity_id=2, revision=1, journal_date=date(2025, 1, 15), description="仕入")
    db_session.add(j2)
    await db_session.flush()
    db_session.add_all([
        JournalLine(journal_entity_id=2, journal_revision=1, side="debit", account_id=3, amount=400),
        JournalLine(journal_entity_id=2, journal_revision=1, side="credit", account_id=1, amount=400)
    ])
    await db_session.commit()

    # 3. Test PL API
    response = await client.get("/api/financial-statements/pl/2025")
    assert response.status_code == 200
    pl_data = response.json()
    assert pl_data["year"] == 2025
    assert pl_data["net_income"] == 600
    assert isinstance(pl_data["items"], list)
    assert len(pl_data["items"]) > 0

    # 小計（売上総利益）の検証
    gross_profit_item = next(i for i in pl_data["items"] if i.get("standard_code") == "10F000010")
    assert gross_profit_item["amount"] == 600
    assert gross_profit_item["is_total"] == True

    # 4. Test BS API
    response = await client.get("/api/financial-statements/bs/2025")
    assert response.status_code == 200
    bs_data = response.json()
    assert bs_data["year"] == 2025
    assert bs_data["is_balanced"] == True
    assert isinstance(bs_data["sections"], list)
    assert len(bs_data["sections"]) == 4

    # セクション構成の検証
    assert bs_data["sections"][0]["category"] == "資産の部"
    assert bs_data["sections"][1]["category"] == "負債の部"
    assert bs_data["sections"][2]["category"] == "純資産の部"
    assert bs_data["sections"][3]["category"] == "負債純資産の部"

    # 資産の部: 現金600 + 流動資産(is_abstract) + 資産の部(is_total)
    asset_items = bs_data["sections"][0]["items"]
    cash_item = next(i for i in asset_items if i["account_name"] == "現金")
    assert cash_item["amount"] == 600
    asset_total = next(i for i in asset_items if i["is_total"])
    assert asset_total["account_name"] == "資産の部"
    assert asset_total["amount"] == 600

    # 負債純資産 = 純利益600（負債0 + 純資産0 + 当期純利益600）
    liab_equity_item = bs_data["sections"][3]["items"][0]
    assert liab_equity_item["account_name"] == "負債純資産"
    assert liab_equity_item["amount"] == 600
