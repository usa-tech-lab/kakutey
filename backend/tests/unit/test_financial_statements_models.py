import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from models import Base, Account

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

@pytest.mark.asyncio
async def test_account_model_extension(db_session):
    # This should fail if fields are not present in models.py
    account = Account(
        entity_id=1,
        revision=1,
        code="101",
        name="テスト勘定",
        category="asset",
        standard_code="10A100020",
        report_type="BS",
        report_category="CurrentAssets",
        report_item_name="現金及び預金"
    )
    db_session.add(account)
    await db_session.commit()
    
    # Verify we can retrieve them
    from sqlalchemy import select
    result = await db_session.execute(select(Account).where(Account.code == "101"))
    fetched_account = result.scalar_one()
    assert fetched_account.standard_code == "10A100020"
    assert fetched_account.report_type == "BS"
    assert fetched_account.report_category == "CurrentAssets"
    assert fetched_account.report_item_name == "現金及び預金"
