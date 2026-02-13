import pytest
from datetime import date
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.services.pdf_generator import generate_all_reports
from models import Base, Account, Company, Journal, JournalLine, FixedAsset

DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def setup_data(db_session):
    # Company
    db_session.add(Company(id=1, name="テスト株式会社", fiscal_year_start_month=1))

    # Accounts (flat, non-abstract for simplicity)
    db_session.add(Account(entity_id=1, revision=1, code="100", name="現金", category="asset",
                           report_type="BS", is_system=1, is_abstract=0))
    db_session.add(Account(entity_id=2, revision=1, code="400", name="売上", category="revenue",
                           report_type="PL", is_system=1, is_abstract=0))
    db_session.add(Account(entity_id=3, revision=1, code="800", name="消耗品費", category="expense",
                           report_type="PL", is_system=1, is_abstract=0))

    # Journal 1: Sale
    db_session.add(Journal(entity_id=1, revision=1, journal_date=date(2026, 1, 1), description="売上仕訳"))
    await db_session.flush()
    db_session.add(JournalLine(journal_entity_id=1, journal_revision=1, side="debit", account_id=1, amount=10000))
    db_session.add(JournalLine(journal_entity_id=1, journal_revision=1, side="credit", account_id=2, amount=10000))

    # Journal 2: Expense
    db_session.add(Journal(entity_id=2, revision=1, journal_date=date(2026, 2, 15), description="経費仕訳"))
    await db_session.flush()
    db_session.add(JournalLine(journal_entity_id=2, journal_revision=1, side="debit", account_id=3, amount=3000))
    db_session.add(JournalLine(journal_entity_id=2, journal_revision=1, side="credit", account_id=1, amount=3000))

    # Fixed asset
    db_session.add(FixedAsset(
        entity_id=1, revision=1, name="パソコン",
        acquisition_date=date(2026, 1, 10), acquisition_cost=200000,
        useful_life=4, depreciation_method="straight_line",
    ))

    await db_session.commit()


@pytest.mark.asyncio
async def test_generate_all_reports(db_session, setup_data):
    pdf_bytes = await generate_all_reports(2026, db_session)
    assert len(pdf_bytes) > 0
    assert pdf_bytes[:5] == b'%PDF-'


@pytest.mark.asyncio
async def test_generate_all_reports_empty(db_session):
    """Empty data should still produce valid PDF."""
    db_session.add(Company(id=1, name="空会社", fiscal_year_start_month=1))
    await db_session.commit()
    pdf_bytes = await generate_all_reports(2026, db_session)
    assert len(pdf_bytes) > 0
    assert pdf_bytes[:5] == b'%PDF-'
