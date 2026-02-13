import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Account, Journal, JournalLine, Company, ClosingStatus, OpeningBalance
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from datetime import date
from app.core.seed_etax import seed_etax_accounts
import os

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        session.add(Company(id=1, name="Test Co", fiscal_year_start_month=1))
        
        # Seed standard accounts
        bs_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/BScode10_2019.xlsx"))
        pl_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/PLcode10_2019.xlsx"))
        await seed_etax_accounts(session, bs_path, pl_path)
        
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
async def test_complex_balancing(client, db_session):
    from sqlalchemy import select

    # 1. Get non-abstract account IDs for testing
    # Cash (non-abstract leaf account)
    res = await db_session.execute(select(Account).where(Account.name == "現金").where(Account.is_abstract == 0).where(Account.report_type == "BS"))
    cash_acc = res.scalars().first()
    assert cash_acc is not None, "No non-abstract cash account found"
    cash_id = cash_acc.entity_id

    # Sales (non-abstract)
    res = await db_session.execute(select(Account).where(Account.name == "売上高").where(Account.is_abstract == 0).where(Account.report_type == "PL"))
    sales_acc = res.scalars().first()
    assert sales_acc is not None, "No non-abstract sales account found"
    sales_id = sales_acc.entity_id

    # Purchases (non-abstract leaf in 売上原価)
    res = await db_session.execute(select(Account).where(Account.name == "当期商品仕入高").where(Account.is_abstract == 0).where(Account.report_type == "PL"))
    purchases_acc = res.scalars().first()
    assert purchases_acc is not None, "No non-abstract purchases account found"
    purchases_id = purchases_acc.entity_id

    # Communication expense (non-abstract leaf in 販売費及び一般管理費)
    res = await db_session.execute(select(Account).where(Account.name == "通信費").where(Account.is_abstract == 0).where(Account.report_type == "PL"))
    travel_acc = res.scalars().first()
    assert travel_acc is not None, "No non-abstract communication expense account found"
    travel_id = travel_acc.entity_id

    # 2. Add Journals
    # Sales: 5000
    j1 = Journal(entity_id=1, revision=1, journal_date=date(2025, 2, 1), description="売上")
    db_session.add(j1)
    await db_session.flush()
    db_session.add_all([
        JournalLine(journal_entity_id=1, journal_revision=1, side="debit", account_id=cash_id, amount=5000),
        JournalLine(journal_entity_id=1, journal_revision=1, side="credit", account_id=sales_id, amount=5000)
    ])
    
    # Purchase: 2000
    j2 = Journal(entity_id=2, revision=1, journal_date=date(2025, 3, 1), description="仕入")
    db_session.add(j2)
    await db_session.flush()
    db_session.add_all([
        JournalLine(journal_entity_id=2, journal_revision=1, side="debit", account_id=purchases_id, amount=2000),
        JournalLine(journal_entity_id=2, journal_revision=1, side="credit", account_id=cash_id, amount=2000)
    ])

    # Travel: 500
    j3 = Journal(entity_id=3, revision=1, journal_date=date(2025, 4, 1), description="交通費")
    db_session.add(j3)
    await db_session.flush()
    db_session.add_all([
        JournalLine(journal_entity_id=3, journal_revision=1, side="debit", account_id=travel_id, amount=500),
        JournalLine(journal_entity_id=3, journal_revision=1, side="credit", account_id=cash_id, amount=500)
    ])
    
    await db_session.commit()
    
    # 3. Verify PL
    # Net Income = 5000 - 2000 - 500 = 2500
    response = await client.get("/api/financial-statements/pl/2025")
    pl_data = response.json()
    assert pl_data["net_income"] == 2500
    
    # 4. Verify BS
    # Assets: Cash = 5000 - 2000 - 500 = 2500
    # Liabilities: 0
    # Equity: Net Income = 2500
    # Total Assets = 2500, Total Liab + Equity = 2500 -> Balanced
    response = await client.get("/api/financial-statements/bs/2025")
    bs_data = response.json()
    assert bs_data["is_balanced"] == True
    assert bs_data["net_income"] == 2500
