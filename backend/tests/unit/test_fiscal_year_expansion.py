import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, Company, ClosingStatus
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
        # Defaults
        company = Company(id=1, name="Test Company", fiscal_year_start_month=4)
        session.add(company)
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
async def test_add_fiscal_year_forward(client, db_session):
    # Initial status
    resp = await client.get("/api/fiscal-year")
    data = resp.json()
    max_year = max(y["year"] for y in data["available_years"])
    
    # Add forward
    resp = await client.post("/api/fiscal-year/add", json={"direction": "forward"})
    assert resp.status_code == 200
    assert resp.json()["year"] == max_year + 1
    
    # Verify in list
    resp = await client.get("/api/fiscal-year")
    data = resp.json()
    years = [y["year"] for y in data["available_years"]]
    assert max_year + 1 in years

@pytest.mark.asyncio
async def test_add_fiscal_year_backward(client, db_session):
    # Initial status
    resp = await client.get("/api/fiscal-year")
    data = resp.json()
    min_year = min(y["year"] for y in data["available_years"])
    
    # Add backward
    resp = await client.post("/api/fiscal-year/add", json={"direction": "backward"})
    assert resp.status_code == 200
    assert resp.json()["year"] == min_year - 1
    
    # Verify in list
    resp = await client.get("/api/fiscal-year")
    data = resp.json()
    years = [y["year"] for y in data["available_years"]]
    assert min_year - 1 in years

@pytest.mark.asyncio
async def test_add_fiscal_year_duplicate(client, db_session):
    # Add forward twice
    await client.post("/api/fiscal-year/add", json={"direction": "forward"})
    resp = await client.post("/api/fiscal-year/add", json={"direction": "forward"})
    
    assert resp.status_code == 200
    # Should not error, and shouldn't add the SAME year again to DB (handled by logic and UniqueConstraint if any, though here it's checking max_year which increases)
    # Wait, if I call forward twice, the second call will see the new max and add max+2.
    # To check "already exists", I should manually add a year to ClosingStatus and see if it handles it.
    
    current_max = 2026 # hypothetical
    db_session.add(ClosingStatus(year=3000, status="open"))
    await db_session.commit()
    
    # available_years will now range from min_fy to 3000
    resp = await client.get("/api/fiscal-year")
    years = [y["year"] for y in resp.json()["available_years"]]
    assert 3000 in years
    
    # Add forward should now add 3001
    resp = await client.post("/api/fiscal-year/add", json={"direction": "forward"})
    assert resp.json()["year"] == 3001
