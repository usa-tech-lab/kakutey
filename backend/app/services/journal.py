from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from models import Journal, JournalEvidenceLink


async def get_journal_response(eid: int, rev: int, db: AsyncSession):
    res = await db.execute(select(Journal).options(selectinload(Journal.lines)).where((Journal.entity_id == eid) & (Journal.revision == rev)))
    j = res.scalar_one_or_none()
    if not j: raise HTTPException(404, "Journal not found")
    j.evidence_ids = [l for l in (await db.execute(select(JournalEvidenceLink.evidence_entity_id).where((JournalEvidenceLink.journal_entity_id == eid) & (JournalEvidenceLink.journal_revision == rev) & (JournalEvidenceLink.deleted_at == None)))).scalars().all()]
    return j
