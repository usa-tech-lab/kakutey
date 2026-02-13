from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models import Evidence, EvidenceTag, Journal, JournalEvidenceLink


async def get_evidence_response(eid: int, rev: int, db: AsyncSession):
    ev = (await db.execute(select(Evidence).where((Evidence.entity_id == eid) & (Evidence.revision == rev)))).scalar_one()
    tags = (await db.execute(select(EvidenceTag).where((EvidenceTag.evidence_entity_id == eid) & (EvidenceTag.evidence_revision == rev)))).scalars().all()
    ev.tags = [{"name": t.tag_name} for t in tags]

    # Get linked journals
    links = (await db.execute(select(JournalEvidenceLink).where((JournalEvidenceLink.evidence_entity_id == eid) & (JournalEvidenceLink.deleted_at == None)))).scalars().all()
    linked_js = []
    for link in links:
        j = (await db.execute(select(Journal).where((Journal.entity_id == link.journal_entity_id) & (Journal.revision == link.journal_revision)))).scalar_one_or_none()
        if j:
            linked_js.append({"entity_id": j.entity_id, "revision": j.revision, "journal_date": j.journal_date})
    ev.linked_journals = linked_js
    return ev
