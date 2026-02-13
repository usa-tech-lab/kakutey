import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Company, Journal
from sqlalchemy import select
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
async def test_get_fiscal_year_info(client, db_session):
    # Setup company info
    company = Company(id=1, name="Test Company", fiscal_year_start_month=1)
    db_session.add(company)
    
    # Setup some journal data in 2024 to check "has_data"
    journal = Journal(entity_id=1, revision=1, journal_date=date(2024, 5, 10))
    db_session.add(journal)
    
    await db_session.commit()
    
    response = await client.get("/api/fiscal-year")
    assert response.status_code == 200
    data = response.json()
    
    assert data["start_month"] == 1
    assert "current_year" in data
    
    years = data["available_years"]
    available_years_vals = [y["year"] for y in years]
    assert 2024 in available_years_vals
    
    y2024 = next(y for y in years if y["year"] == 2024)
    assert y2024["has_data"] is True
    assert y2024["start_date"] == "2024-01-01"
    assert y2024["end_date"] == "2024-12-31"
    assert y2024["status"] == "open"

@pytest.mark.asyncio
async def test_get_balances_not_closed(client, db_session):
    # Setup account
    from models import Account
    acc = Account(entity_id=1, revision=1, code="100", name="現金", category="asset")
    db_session.add(acc)
    await db_session.commit()
    
    response = await client.get("/api/fiscal-year/2025/balances")
    assert response.status_code == 200
    data = response.json()
    assert data["year"] == 2025
    # Should have no opening balance because previous year is not closed
    assert len(data["balances"]) > 0
    bal = next(b for b in data["balances"] if b["account_id"] == 1)
    assert bal["opening_balance"] == 0

@pytest.mark.asyncio
async def test_get_balances_closed(client, db_session):
    from models import Account, OpeningBalance, ClosingStatus
    acc = Account(entity_id=1, revision=1, code="100", name="現金", category="asset")
    db_session.add(acc)
    
    # 2024 is closed, setting opening balance for 2025
    ob = OpeningBalance(year=2025, account_id=1, balance=1000)
    db_session.add(ob)
    cs = ClosingStatus(year=2024, status="closed")
    db_session.add(cs)
    
    await db_session.commit()
    
    response = await client.get("/api/fiscal-year/2025/balances")
    assert response.status_code == 200
    data = response.json()
    bal = next(b for b in data["balances"] if b["account_id"] == 1)
    assert bal["opening_balance"] == 1000

@pytest.mark.asyncio
async def test_execute_closing(client, db_session):
    from models import Account, Journal, JournalLine, ClosingStatus, OpeningBalance
    acc = Account(entity_id=1, revision=1, code="100", name="現金", category="asset")
    db_session.add(acc)
    
    # Add journal in 2024
    j = Journal(entity_id=1, revision=1, journal_date=date(2024, 5, 10))
    db_session.add(j)
    jl = JournalLine(journal_entity_id=1, journal_revision=1, side="debit", account_id=1, amount=1000)
    db_session.add(jl)
    
    await db_session.commit()
    
    response = await client.post("/api/closing/2024/execute")
    assert response.status_code == 200
    
    # Check status
    res = await db_session.execute(select(ClosingStatus).where(ClosingStatus.year == 2024))
    cs = res.scalar_one()
    assert cs.status == "closed"
    
    # Check opening balance for 2025
    res = await db_session.execute(select(OpeningBalance).where(OpeningBalance.year == 2025).where(OpeningBalance.account_id == 1))
    ob = res.scalar_one()
    assert ob.balance == 1000

@pytest.mark.asyncio
async def test_reopen_closing(client, db_session):
    from models import ClosingStatus
    cs = ClosingStatus(year=2024, status="closed")
    db_session.add(cs)
    await db_session.commit()
    
    response = await client.post("/api/closing/2024/reopen")
    assert response.status_code == 200
    
    # Check status
    res = await db_session.execute(select(ClosingStatus).where(ClosingStatus.year == 2024))
    cs = res.scalar_one()
    assert cs.status == "open"
