import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
import asyncio

# Testing with SQLite in memory (async)
DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.mark.asyncio
async def test_table_existence():
    try:
        from models import Base
    except ImportError:
        pytest.fail("models.py not found")

    engine = create_async_engine(DATABASE_URL)
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    def check_tables(connection):
        inspector = inspect(connection)
        return inspector.get_table_names()

    async with engine.connect() as conn:
        tables = await conn.run_sync(check_tables)
        
    expected_tables = [
        "accounts", "company", "journals", "journal_lines",
        "evidences", "evidence_tags", "journal_evidence_links",
        "fixed_assets", "closing_statuses", "opening_balances",
        "drafts", "draft_entries", "draft_entry_lines", "draft_entry_evidence_links"
    ]
    for table in expected_tables:
        assert table in tables, f"Table {table} not found in {tables}"
    
    await engine.dispose()