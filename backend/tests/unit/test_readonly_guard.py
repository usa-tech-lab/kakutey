import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Company, ClosingStatus, Journal, Account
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
        # 2025 is closed, 2026 is open
        session.add(Company(id=1, name="Test Co", fiscal_year_start_month=1))
        session.add(ClosingStatus(year=2025, status="closed"))
        session.add(Account(entity_id=1, revision=1, code="100", name="Cash", category="asset", is_system=0))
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
async def test_journal_guard_closed_year(client):
    # Try to create journal in 2025 (closed)
    response = await client.post("/api/journals", json={
        "date": "2025-06-01",
        "description": "Closed Year Entry",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 100},
            {"side": "credit", "account_id": 1, "amount": 100}
        ]
    })
    assert response.status_code == 400
    assert "2025年度は決算済み" in response.json()["detail"]

    # Try to create journal in 2026 (open)
    response = await client.post("/api/journals", json={
        "date": "2026-01-01",
        "description": "Open Year Entry",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 100},
            {"side": "credit", "account_id": 1, "amount": 100}
        ]
    })
    assert response.status_code == 200

@pytest.mark.asyncio
async def test_fixed_asset_guard_closed_year(client):
    # Try to register asset in 2025 (closed)
    response = await client.post("/api/fixed-assets", json={
        "name": "Old PC",
        "acquisition_date": "2025-12-31",
        "acquisition_cost": 150000,
        "useful_life": 4,
        "depreciation_method": "straight_line"
    })
    assert response.status_code == 400
    assert "2025年度は決算済み" in response.json()["detail"]

@pytest.mark.asyncio
async def test_account_guard_when_today_is_closed(client, db_session):
    # Assume today's year is determined by date.today().
    # For testing, we can't easily mock date.today() here without more complex setup,
    # but we can check if the logic works by closing the year corresponding to today.
    import datetime
    today = datetime.date.today()
    comp = (await db_session.execute(select(Company).where(Company.id == 1))).scalar_one()
    sm = comp.fiscal_year_start_month
    today_fy = today.year if today.month >= sm else today.year - 1
    
    # Close today's fy
    db_session.add(ClosingStatus(year=today_fy, status="closed"))
    await db_session.commit()
    
    response = await client.post("/api/accounts", json={
        "code": "999", "name": "New Acc", "category": "expense", "display_order": 0
    })
    assert response.status_code == 400
    assert "決算済み" in response.json()["detail"]

from sqlalchemy import select
