import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base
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
        # デフォルトの科目を登録しておかないとバリデーションで落ちる
        from models import Account
        session.add_all([
            Account(entity_id=1, revision=1, code="100", name="現金", category="asset", is_abstract=0),
            Account(entity_id=2, revision=1, code="110", name="普通預金", category="asset", is_abstract=0),
            Account(entity_id=3, revision=1, code="400", name="売上高", category="revenue", is_abstract=0),
            Account(entity_id=4, revision=1, code="500", name="消耗品費", category="expense", is_abstract=0),
        ])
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
async def test_create_journal_success(client):
    journal_data = {
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1000, "description": "売上"},
            {"side": "credit", "account_id": 2, "amount": 1000, "description": "現金"}
        ]
    }
    response = await client.post("/api/journals", json=journal_data)
    assert response.status_code == 200
    data = response.json()
    assert data["entity_id"] == 1
    assert data["revision"] == 1
    assert len(data["lines"]) == 2

@pytest.mark.asyncio
async def test_create_journal_imbalance(client):
    journal_data = {
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1000},
            {"side": "credit", "account_id": 2, "amount": 900}
        ]
    }
    response = await client.post("/api/journals", json=journal_data)
    assert response.status_code == 400
    assert "balance" in response.json()["detail"].lower()

@pytest.mark.asyncio
async def test_get_journals(client):
    # Create two journals
    await client.post("/api/journals", json={
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1000},
            {"side": "credit", "account_id": 2, "amount": 1000}
        ]
    })
    await client.post("/api/journals", json={
        "date": "2026-01-26",
        "lines": [
            {"side": "debit", "account_id": 3, "amount": 500},
            {"side": "credit", "account_id": 4, "amount": 500}
        ]
    })
    
    response = await client.get("/api/journals")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["journal_date"] == "2026-01-25"
    assert data[1]["journal_date"] == "2026-01-26"

@pytest.mark.asyncio
async def test_get_journals_filter(client):
    await client.post("/api/journals", json={
        "date": "2026-01-10",
        "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
    })
    await client.post("/api/journals", json={
        "date": "2026-02-10",
        "lines": [{"side": "debit", "account_id": 1, "amount": 200}, {"side": "credit", "account_id": 2, "amount": 200}]
    })
    
    response = await client.get("/api/journals?start_date=2026-02-01")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["journal_date"] == "2026-02-10"

@pytest.mark.asyncio
async def test_update_journal(client):
    # Create initial
    res = await client.post("/api/journals", json={
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1000},
            {"side": "credit", "account_id": 2, "amount": 1000}
        ]
    })
    entity_id = res.json()["entity_id"]
    
    # Update
    update_data = {
        "expected_revision": 1,
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 1, "amount": 1200},
            {"side": "credit", "account_id": 2, "amount": 1200}
        ]
    }
    res = await client.put(f"/api/journals/{entity_id}", json=update_data)
    assert res.status_code == 200
    data = res.json()
    assert data["revision"] == 2
    assert data["lines"][0]["amount"] == 1200

@pytest.mark.asyncio
async def test_delete_journal(client):
    # Create
    res = await client.post("/api/journals", json={
        "date": "2026-01-25",
        "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
    })
    entity_id = res.json()["entity_id"]
    
    # Delete
    res = await client.delete(f"/api/journals/{entity_id}")
    assert res.status_code == 200
    
    # Verify it's gone from list
    res = await client.get("/api/journals")
    assert len(res.json()) == 0

@pytest.mark.asyncio
async def test_journal_history(client):
    # Create and update
    res = await client.post("/api/journals", json={
        "date": "2026-01-25",
        "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
    })
    entity_id = res.json()["entity_id"]
    await client.put(f"/api/journals/{entity_id}", json={
        "expected_revision": 1,
        "date": "2026-01-25",
        "lines": [{"side": "debit", "account_id": 1, "amount": 200}, {"side": "credit", "account_id": 2, "amount": 200}]
    })
    
    response = await client.get(f"/api/journals/{entity_id}/history")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["revision"] == 1
    assert data[1]["revision"] == 2

@pytest.mark.asyncio
async def test_journal_restore(client):
    # Create, update
    res = await client.post("/api/journals", json={
        "date": "2026-01-25",
        "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
    })
    entity_id = res.json()["entity_id"]
    await client.put(f"/api/journals/{entity_id}", json={
        "expected_revision": 1,
        "date": "2026-01-25",
        "lines": [{"side": "debit", "account_id": 1, "amount": 200}, {"side": "credit", "account_id": 2, "amount": 200}]
    })
    
    # Restore to revision 1
    response = await client.post(f"/api/journals/{entity_id}/restore", json={"revision": 1})
    assert response.status_code == 200
    data = response.json()
    assert data["revision"] == 3
    assert data["lines"][0]["amount"] == 100

@pytest.mark.asyncio
async def test_create_journal_abstract_account(client, db_session):
    from models import Account
    # 集計用科目を登録
    db_session.add(Account(entity_id=10, revision=1, code="100", name="集計用科目", category="asset", is_abstract=1))
    # 通常科目を登録
    db_session.add(Account(entity_id=11, revision=1, code="110", name="普通科目", category="asset", is_abstract=0))
    await db_session.commit()

    # 集計用科目を使用した仕訳登録
    journal_data = {
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 10, "amount": 1000},
            {"side": "credit", "account_id": 11, "amount": 1000}
        ]
    }
    response = await client.post("/api/journals", json=journal_data)
    assert response.status_code == 400
    assert "集計用科目" in response.json()["detail"]
    assert "使用できません" in response.json()["detail"]

    # 通常科目を使用した仕訳登録（成功確認）
    journal_data_ok = {
        "date": "2026-01-25",
        "lines": [
            {"side": "debit", "account_id": 11, "amount": 123},
            {"side": "credit", "account_id": 11, "amount": 123}
        ]
    }
    response = await client.post("/api/journals", json=journal_data_ok)
    assert response.status_code == 200
