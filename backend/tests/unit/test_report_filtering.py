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
        # Setup company and account
        session.add(Company(id=1, name="Test Company", fiscal_year_start_month=1))
        session.add(Account(entity_id=1, revision=1, code="501", name="消耗品費", category="expense"))
        
        # Journal in 2024
        j24 = Journal(entity_id=1, revision=1, journal_date=date(2024, 5, 1))
        session.add(j24)
        session.add(JournalLine(journal_entity_id=1, journal_revision=1, side="debit", account_id=1, amount=100))
        session.add(JournalLine(journal_entity_id=1, journal_revision=1, side="credit", account_id=99, amount=100)) # Dummy offset
        
        # Journal in 2025
        j25 = Journal(entity_id=2, revision=1, journal_date=date(2025, 5, 1))
        session.add(j25)
        session.add(JournalLine(journal_entity_id=2, journal_revision=1, side="debit", account_id=1, amount=200))
        session.add(JournalLine(journal_entity_id=2, journal_revision=1, side="credit", account_id=99, amount=200))
        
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
async def test_general_ledger_filtering(client):
    # Request for 2024
    resp = await client.get("/api/ledgers/general", params={"start_date": "2024-01-01", "end_date": "2024-12-31"})
    assert resp.status_code == 200
    data = resp.json()
    # Find group for "消耗品費"
    group = next((g for g in data["groups"] if g["account_name"] == "消耗品費"), None)
    assert group is not None
    assert group["total_amount"] == 100
    assert len(group["lines"]) == 1
    assert group["lines"][0]["date"] == "2024-05-01"

    # Request for 2025
    resp = await client.get("/api/ledgers/general", params={"start_date": "2025-01-01", "end_date": "2025-12-31"})
    assert resp.status_code == 200
    data = resp.json()
    group = next((g for g in data["groups"] if g["account_name"] == "消耗品費"), None)
    assert group["total_amount"] == 200
    assert len(group["lines"]) == 1
    assert group["lines"][0]["date"] == "2025-05-01"
