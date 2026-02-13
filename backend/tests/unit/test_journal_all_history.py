import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Account, Company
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
        session.add(Company(id=1, name="Test Co", fiscal_year_start_month=1))
        session.add(Account(entity_id=1, revision=1, code="100", name="現金", category="asset"))
        session.add(Account(entity_id=2, revision=1, code="200", name="売上高", category="revenue"))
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
async def test_get_all_journals_history(client):
    # 1. Create a journal
    res = await client.post("/api/journals", json={
        "date": "2026-01-25",
        "description": "Initial",
        "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
    })
    entity_id = res.json()["entity_id"]
    
    # 2. Update it
    await client.put(f"/api/journals/{entity_id}", json={
        "expected_revision": 1,
        "date": "2026-01-25",
        "description": "Updated",
        "lines": [{"side": "debit", "account_id": 1, "amount": 200}, {"side": "credit", "account_id": 2, "amount": 200}]
    })
    
    # 3. Delete it
    await client.delete(f"/api/journals/{entity_id}")
    
    # 4. Get all history
    response = await client.get("/api/journals/all-history")
    assert response.status_code == 200
    data = response.json()
    
    # We should have 3 records (rev 1, rev 2, and the deletion record rev 3)
    assert len(data) == 3
    
    # Check if created_at is present
    for item in data:
        assert "created_at" in item
        assert item["created_at"] is not None

    # Check the latest record (rev 3, deletion)
    latest = data[0] # sorted by created_at desc
    assert latest["revision"] == 3
    assert latest["deleted_at"] is not None
    
    # Check the first record (rev 1)
    oldest = data[2]
    assert oldest["revision"] == 1
    assert oldest["description"] == "Initial"
    assert oldest["deleted_at"] is None
