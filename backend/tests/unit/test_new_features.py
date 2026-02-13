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
async def test_company_api(client):
    # Test update
    data = {"name": "テスト事業所", "registration_number": "T123", "fiscal_year_start_month": 1}
    res = await client.put("/api/company", json=data)
    assert res.status_code == 200
    assert res.json()["name"] == "テスト事業所"

    # Test get
    res = await client.get("/api/company")
    assert res.status_code == 200
    assert res.json()["registration_number"] == "T123"

@pytest.mark.asyncio
async def test_journal_evidence_link(client):
    # 1. Upload evidence
    files = {"file": ("test.jpg", b"content", "image/jpeg")}
    res = await client.post("/api/evidence", files=files, data={"display_name": "領収書"})
    evidence_id = res.json()["entity_id"]

    # 2. Create journal with evidence link
    journal_data = {
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1000},
            {"side": "credit", "account_id": 2, "amount": 1000}
        ],
        "evidence_ids": [evidence_id]
    }
    res = await client.post("/api/journals", json=journal_data)
    assert res.status_code == 200
    assert evidence_id in res.json()["evidence_ids"]

    # 3. Update journal and check link inheritance
    entity_id = res.json()["entity_id"]
    update_data = {
        "expected_revision": 1,
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1100},
            {"side": "credit", "account_id": 2, "amount": 1100}
        ],
        "evidence_ids": [evidence_id]
    }
    res = await client.put(f"/api/journals/{entity_id}", json=update_data)
    assert res.status_code == 200
    assert evidence_id in res.json()["evidence_ids"]
