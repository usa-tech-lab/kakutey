import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base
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
async def test_create_account(client):
    account_data = {
        "code": "100",
        "name": "現金",
        "category": "asset",
        "display_order": 1
    }
    response = await client.post("/api/accounts", json=account_data)
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "現金"
    assert data["entity_id"] == 1
    assert data["revision"] == 1

@pytest.mark.asyncio
async def test_get_accounts(client):
    # Create one first
    await client.post("/api/accounts", json={
        "code": "100", "name": "現金", "category": "asset"
    })
    response = await client.get("/api/accounts")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert any(a["name"] == "現金" for a in data)
