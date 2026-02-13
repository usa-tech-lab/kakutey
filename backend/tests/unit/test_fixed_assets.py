import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Account, Company, ClosingStatus, FixedAsset, OpeningBalance
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from datetime import date, datetime

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        # Setup basic data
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
async def test_fixed_asset_candidates(client, db_session):
    # Setup: Create asset and cash accounts
    db_session.add(Account(entity_id=10, revision=1, code="150", name="備品", category="asset"))
    db_session.add(Account(entity_id=2, revision=1, code="100", name="現金", category="asset"))
    await db_session.commit()
    
    # Create a journal entry for asset purchase (> 100,000)
    await client.post("/api/journals", json={
        "date": "2026-06-01",
        "description": "PC購入",
        "lines": [
            {"side": "debit", "account_id": 10, "amount": 120000},
            {"side": "credit", "account_id": 2, "amount": 120000} # Assuming cash is account 2
        ]
    })
    
    response = await client.get("/api/fixed-assets/candidates")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["amount"] == 120000
    assert data[0]["description"] == "PC購入"

@pytest.mark.asyncio
async def test_depreciation_calculation(client, db_session):
    # Setup: Create asset directly
    asset = FixedAsset(
        entity_id=1, revision=1, name="Test Asset",
        acquisition_date=date(2026, 7, 1),
        acquisition_cost=1200000, useful_life=10,
        depreciation_method="straight_line"
    )
    db_session.add(asset)
    await db_session.commit()

    # Check depreciation (target_year 2026) -> 6 months = 60,000
    response = await client.get("/api/fixed-assets/1/depreciation?target_year=2026")
    assert response.status_code == 200
    data = response.json()
    assert data["depreciation_expense"] == 60000
    assert data["accumulated_depreciation"] == 60000
    assert data["book_value"] == 1140000


@pytest.mark.asyncio
async def test_closing_does_not_generate_depreciation_journals(client, db_session):
    # Setup: Create asset
    asset = FixedAsset(
        entity_id=1, revision=1, name="Test Asset",
        acquisition_date=date(2026, 7, 1),
        acquisition_cost=1200000, useful_life=10,
        depreciation_method="straight_line"
    )
    db_session.add(asset)
    await db_session.commit()

    # Execute closing
    response = await client.post("/api/closing/2026/execute")
    assert response.status_code == 200

    # Verify no auto-generated journals exist
    res_j = await client.get("/api/journals")
    journals = res_j.json()
    dep_journals = [j for j in journals if "減価償却費" in (j.get("description") or "")]
    assert len(dep_journals) == 0

@pytest.mark.asyncio
async def test_closing_guard_and_reopen(client, db_session):
    # Execute closing
    await client.post("/api/closing/2026/execute")
    
    # Try to close again -> Should be blocked
    response = await client.post("/api/closing/2026/execute")
    assert response.status_code == 400
    assert "すでに決算済み" in response.json()["detail"]
    
    # Reopen
    response = await client.post("/api/closing/2026/reopen")
    assert response.status_code == 200
    
    # Verify status is open
    res_info = await client.get("/api/fiscal-year")
    info = res_info.json()
    fy_2026 = next(y for y in info["available_years"] if y["year"] == 2026)
    assert fy_2026["status"] == "open"

@pytest.mark.asyncio
async def test_asset_deletion_guard(client, db_session):
    # Setup: Create asset and close year
    asset = FixedAsset(
        entity_id=1, revision=1, name="Permanent Asset", 
        acquisition_date=date(2025, 1, 1), 
        acquisition_cost=100000, useful_life=5, 
        depreciation_method="straight_line"
    )
    db_session.add(asset)
    db_session.add(ClosingStatus(year=2025, status="closed"))
    await db_session.commit()
    
    # Try to delete -> Should be blocked because 2025 is closed
    response = await client.delete("/api/fixed-assets/1")
    assert response.status_code == 400
    assert "決算済み" in response.json()["detail"]
    
    # Open year 2025
    await client.post("/api/closing/2025/reopen")
    
    # Try delete again -> Success
    response = await client.delete("/api/fixed-assets/1")
    assert response.status_code == 200
    
    # Verify logical deletion in DB
    res_assets = await client.get("/api/fixed-assets")
    assert len(res_assets.json()) == 0


@pytest.mark.asyncio
async def test_link_depreciation_journal(client, db_session):
    # Setup: accounts + asset + depreciation journal
    db_session.add(Account(entity_id=10, revision=1, code="150", name="備品", category="asset"))
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(Account(entity_id=2, revision=1, code="100", name="現金", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    # Create depreciation journal
    j_res = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "減価償却費（PC）",
        "lines": [
            {"side": "debit", "account_id": 11, "amount": 30000},
            {"side": "credit", "account_id": 12, "amount": 30000}
        ]
    })
    jeid = j_res.json()["entity_id"]

    # Link
    res = await client.post(f"/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})
    assert res.status_code == 200

    # Verify in asset list
    assets = (await client.get("/api/fixed-assets")).json()
    assert len(assets[0]["depreciation_journals"]) == 1
    assert assets[0]["depreciation_journals"][0]["journal_entity_id"] == jeid
    assert assets[0]["depreciation_journals"][0]["amount"] == 30000

    # Duplicate link should fail
    res2 = await client.post(f"/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})
    assert res2.status_code == 400


@pytest.mark.asyncio
async def test_unlink_depreciation_journal(client, db_session):
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    j_res = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "減価償却費（PC）",
        "lines": [{"side": "debit", "account_id": 11, "amount": 30000}, {"side": "credit", "account_id": 12, "amount": 30000}]
    })
    jeid = j_res.json()["entity_id"]

    await client.post(f"/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})

    # Unlink
    res = await client.delete(f"/api/fixed-assets/1/depreciation-links/{jeid}")
    assert res.status_code == 200

    # Verify removed
    assets = (await client.get("/api/fixed-assets")).json()
    assert len(assets[0]["depreciation_journals"]) == 0


@pytest.mark.asyncio
async def test_depreciation_candidates(client, db_session):
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    # Create two depreciation journals
    j1 = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "償却1",
        "lines": [{"side": "debit", "account_id": 11, "amount": 30000}, {"side": "credit", "account_id": 12, "amount": 30000}]
    })
    j2 = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "償却2",
        "lines": [{"side": "debit", "account_id": 11, "amount": 20000}, {"side": "credit", "account_id": 12, "amount": 20000}]
    })

    # Both should appear as candidates
    cands = (await client.get("/api/fixed-assets/1/depreciation-candidates")).json()
    assert len(cands) == 2

    # Link one
    await client.post("/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": j1.json()["entity_id"]})

    # Only one candidate remains
    cands = (await client.get("/api/fixed-assets/1/depreciation-candidates")).json()
    assert len(cands) == 1
    assert cands[0]["journal_entity_id"] == j2.json()["entity_id"]


@pytest.mark.asyncio
async def test_delete_asset_with_depreciation_blocked(client, db_session):
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    j_res = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "減価償却費（PC）",
        "lines": [{"side": "debit", "account_id": 11, "amount": 30000}, {"side": "credit", "account_id": 12, "amount": 30000}]
    })
    jeid = j_res.json()["entity_id"]
    await client.post("/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})

    # Delete should be blocked
    res = await client.delete("/api/fixed-assets/1")
    assert res.status_code == 400
    assert "減価償却仕訳が紐づいている" in res.json()["detail"]

    # Unlink then delete
    await client.delete(f"/api/fixed-assets/1/depreciation-links/{jeid}")
    res = await client.delete("/api/fixed-assets/1")
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_delete_journal_blocked_when_depreciation_linked(client, db_session):
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    j_res = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "減価償却費（PC）",
        "lines": [{"side": "debit", "account_id": 11, "amount": 30000}, {"side": "credit", "account_id": 12, "amount": 30000}]
    })
    jeid = j_res.json()["entity_id"]
    await client.post("/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})

    # Delete journal -> blocked
    res = await client.delete(f"/api/journals/{jeid}")
    assert res.status_code == 400
    assert "償却仕訳として紐づけられている" in res.json()["detail"]

    # Unlink then delete -> success
    await client.delete(f"/api/fixed-assets/1/depreciation-links/{jeid}")
    res = await client.delete(f"/api/journals/{jeid}")
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_delete_journal_blocked_when_purchase_linked(client, db_session):
    db_session.add(Account(entity_id=10, revision=1, code="150", name="備品", category="asset"))
    db_session.add(Account(entity_id=2, revision=1, code="100", name="現金", category="asset"))
    await db_session.commit()

    j_res = await client.post("/api/journals", json={
        "date": "2026-07-01", "description": "PC購入",
        "lines": [{"side": "debit", "account_id": 10, "amount": 240000}, {"side": "credit", "account_id": 2, "amount": 240000}]
    })
    jeid = j_res.json()["entity_id"]

    await client.post("/api/fixed-assets", json={
        "name": "PC", "acquisition_date": "2026-07-01", "acquisition_cost": 240000,
        "useful_life": 4, "depreciation_method": "straight_line",
        "purchase_journal_entity_id": jeid
    })

    # Delete journal -> blocked
    res = await client.delete(f"/api/journals/{jeid}")
    assert res.status_code == 400
    assert "取得仕訳として紐づけられている" in res.json()["detail"]


@pytest.mark.asyncio
async def test_link_depreciation_blocked_when_fy_closed(client, db_session):
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    j_res = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "減価償却費（PC）",
        "lines": [{"side": "debit", "account_id": 11, "amount": 30000}, {"side": "credit", "account_id": 12, "amount": 30000}]
    })
    jeid = j_res.json()["entity_id"]

    db_session.add(ClosingStatus(year=2026, status="closed"))
    await db_session.commit()

    res = await client.post("/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})
    assert res.status_code == 400
    assert "決算済み" in res.json()["detail"]


@pytest.mark.asyncio
async def test_unlink_depreciation_blocked_when_fy_closed(client, db_session):
    db_session.add(Account(entity_id=11, revision=1, code="550", name="減価償却費", category="expense"))
    db_session.add(Account(entity_id=12, revision=1, code="160", name="減価償却累計額", category="asset"))
    db_session.add(FixedAsset(entity_id=1, revision=1, name="PC", acquisition_date=date(2026, 7, 1), acquisition_cost=240000, useful_life=4, depreciation_method="straight_line"))
    await db_session.commit()

    j_res = await client.post("/api/journals", json={
        "date": "2026-12-31", "description": "減価償却費（PC）",
        "lines": [{"side": "debit", "account_id": 11, "amount": 30000}, {"side": "credit", "account_id": 12, "amount": 30000}]
    })
    jeid = j_res.json()["entity_id"]
    await client.post("/api/fixed-assets/1/depreciation-links", json={"journal_entity_id": jeid})

    db_session.add(ClosingStatus(year=2026, status="closed"))
    await db_session.commit()

    res = await client.delete(f"/api/fixed-assets/1/depreciation-links/{jeid}")
    assert res.status_code == 400
    assert "決算済み" in res.json()["detail"]
