import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Account, Company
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
async def test_cash_book(client):
    # Setup: Create accounts
    await client.post("/api/accounts", json={"code": "100", "name": "現金", "category": "asset"})
    await client.post("/api/accounts", json={"code": "400", "name": "売上高", "category": "revenue"})
    await client.post("/api/accounts", json={"code": "500", "name": "消耗品費", "category": "expense"})

    # Create journal: Debit Cash 1000, Credit Revenue 1000
    await client.post("/api/journals", json={
        "date": "2026-01-01",
        "description": "売上",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1000},
            {"side": "credit", "account_id": 2, "amount": 1000}
        ]
    })
    # Create journal: Debit Expense 200, Credit Cash 200
    await client.post("/api/journals", json={
        "date": "2026-01-02",
        "description": "消耗品",
        "lines": [
            {"side": "debit", "account_id": 3, "amount": 200},
            {"side": "credit", "account_id": 1, "amount": 200}
        ]
    })
    
    response = await client.get("/api/ledgers/cash?account_id=1")
    assert response.status_code == 200
    data = response.json()
    assert len(data["lines"]) == 2
    assert data["total_debit"] == 1000
    assert data["total_credit"] == 200
    assert data["balance"] == 800

@pytest.mark.asyncio
async def test_fixed_assets(client):
    asset_data = {
        "name": "PC",
        "acquisition_date": "2026-01-01",
        "acquisition_cost": 120000,
        "useful_life": 4,
        "depreciation_method": "straight_line"
    }
    response = await client.post("/api/fixed-assets", json=asset_data)
    assert response.status_code == 200
    
    response = await client.get("/api/fixed-assets")
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "PC"

@pytest.mark.asyncio
async def test_expense_book(client):
    # Setup: Create Expense accounts
    await client.post("/api/accounts", json={"code": "510", "name": "旅費交通費", "category": "expense"})
    await client.post("/api/accounts", json={"code": "520", "name": "通信費", "category": "expense"})
    
    # Create journals
    await client.post("/api/journals", json={
        "date": "2026-01-10",
        "lines": [{"side": "debit", "account_id": 2, "amount": 500}, {"side": "credit", "account_id": 1, "amount": 500}]
    })
    await client.post("/api/journals", json={
        "date": "2026-01-11",
        "lines": [{"side": "debit", "account_id": 3, "amount": 300}, {"side": "credit", "account_id": 1, "amount": 300}]
    })
    
    response = await client.get("/api/ledgers/expense")
    assert response.status_code == 200
    data = response.json()
    # Expect grouped by account
    assert len(data["groups"]) >= 2
    
@pytest.mark.asyncio
async def test_depreciation_calc(client):
    # Setup: Create Fixed Asset
    asset_data = {
        "name": "PC",
        "acquisition_date": "2026-01-01",
        "acquisition_cost": 120000,
        "useful_life": 4,
        "depreciation_method": "straight_line"
    }
    res = await client.post("/api/fixed-assets", json=asset_data)
    entity_id = res.json()["entity_id"]
    
    response = await client.get(f"/api/fixed-assets/{entity_id}/depreciation?target_year=2026")
    assert response.status_code == 200
    data = response.json()
    # 120,000 / 4 = 30,000 per year
    assert data["depreciation_expense"] == 30000
    assert data["book_value"] == 90000
