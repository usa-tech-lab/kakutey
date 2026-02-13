import pytest
import os
import shutil
from datetime import date
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from openpyxl import load_workbook
from app.services.export_manager import ExportManager
from models import Base, Account, Company, Journal, JournalLine, Evidence, JournalEvidenceLink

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
    # Create test accounts
    acc1 = Account(entity_id=1, revision=1, code="100", name="現金", category="asset", is_system=1)
    acc2 = Account(entity_id=2, revision=1, code="400", name="売上", category="revenue", is_system=1)
    acc3 = Account(entity_id=3, revision=1, code="800", name="消耗品費", category="expense", is_system=0)
    db_session.add_all([acc1, acc2, acc3])
    
    # Create test company
    company = Company(id=1, name="テスト株式会社", fiscal_year_start_month=1)
    db_session.add(company)
    
    # Create test journal 1: Sale
    j1 = Journal(entity_id=1, revision=1, journal_date=date(2026, 1, 1), description="テスト売上")
    db_session.add(j1)
    await db_session.flush()
    db_session.add(JournalLine(journal_entity_id=1, journal_revision=1, side="debit", account_id=1, amount=1000))
    db_session.add(JournalLine(journal_entity_id=1, journal_revision=1, side="credit", account_id=2, amount=1000))
    
    # Create test journal 2: Expense
    j2 = Journal(entity_id=2, revision=1, journal_date=date(2026, 1, 15), description="テスト費用")
    db_session.add(j2)
    await db_session.flush()
    db_session.add(JournalLine(journal_entity_id=2, journal_revision=1, side="debit", account_id=3, amount=500))
    db_session.add(JournalLine(journal_entity_id=2, journal_revision=1, side="credit", account_id=1, amount=500))

    # Create test evidence
    ev = Evidence(entity_id=1, revision=1, file_id="test_file.pdf", display_name="テスト証跡", file_type="application/pdf")
    db_session.add(ev)
    db_session.add(JournalEvidenceLink(journal_entity_id=1, journal_revision=1, evidence_entity_id=1))
    
    await db_session.commit()
    return {"year": 2026}

@pytest.mark.asyncio
async def test_export_manager_full_flow(db_session, setup_data, tmp_path):
    # Setup dummy upload file
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    dummy_file = upload_dir / "test_file.pdf"
    dummy_file.write_text("dummy content")
    
    os.environ["UPLOAD_DIR"] = str(upload_dir)
    
    # Setup output directory
    output_base = tmp_path / "exports"
    output_base.mkdir()
    
    # Create a session factory that returns the current db_session
    engine = db_session.bind
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    
    manager = ExportManager(str(output_base), session_factory=session_factory)
    export_dir = await manager.run_export(target_years=[2026])
    
    # Verify directory structure
    year_dir = os.path.join(export_dir, "2026年度")
    assert os.path.exists(year_dir)
    assert os.path.exists(os.path.join(year_dir, "帳票"))
    assert os.path.exists(os.path.join(year_dir, "証跡"))
    
    # Verify financial statements excel
    report_file = os.path.join(year_dir, "帳票", "財務諸表_2026.xlsx")
    assert os.path.exists(report_file)
    wb = load_workbook(report_file)
    assert "合計残高試算表" in wb.sheetnames
    assert "損益計算書" in wb.sheetnames
    assert "貸借対照表" in wb.sheetnames
    
    # Verify journal book excel
    journal_file = os.path.join(year_dir, "帳票", "仕訳帳_2026.xlsx")
    assert os.path.exists(journal_file)

    # Verify General Ledger
    gl_file = os.path.join(year_dir, "帳票", "総勘定元帳_2026.xlsx")
    assert os.path.exists(gl_file)
    wb_gl = load_workbook(gl_file)
    assert "100_現金" in wb_gl.sheetnames
    assert "400_売上" in wb_gl.sheetnames
    assert "800_消耗品費" in wb_gl.sheetnames

    # Verify Cash Book
    cb_file = os.path.join(year_dir, "帳票", "現金出納帳_2026.xlsx")
    assert os.path.exists(cb_file)
    wb_cb = load_workbook(cb_file)
    assert "現金出納帳" in wb_cb.sheetnames

    # Verify Expense Book
    eb_file = os.path.join(year_dir, "帳票", "経費帳_2026.xlsx")
    assert os.path.exists(eb_file)
    wb_eb = load_workbook(eb_file)
    assert "800_消耗品費" in wb_eb.sheetnames
    
    # Verify evidence file renaming and copying
    evidence_dir = os.path.join(year_dir, "証跡")
    evidence_files = os.listdir(evidence_dir)
    assert len(evidence_files) == 1
    # Expected filename: 2026-01-01_テスト売上_1.pdf
    assert evidence_files[0] == "2026-01-01_テスト売上_1.pdf"
    
    # Verify content
    with open(os.path.join(evidence_dir, evidence_files[0]), "r") as f:
        assert f.read() == "dummy content"
