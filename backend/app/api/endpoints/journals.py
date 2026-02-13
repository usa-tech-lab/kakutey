from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select, func
from models import Journal, JournalLine, JournalEvidenceLink, FixedAssetDepreciationLink, FixedAsset
from app.core.deps import get_db, verify_fy_open, verify_account_not_abstract
from app.core.broadcaster import broadcaster
from app.schemas.journal import JournalCreate, JournalUpdate, JournalRead, RestoreRequest
from app.services.journal import get_journal_response

router = APIRouter()


@router.get("/api/journals", response_model=List[JournalRead])
async def get_journals(start_date: Optional[date] = None, end_date: Optional[date] = None, db: AsyncSession = Depends(get_db)):
    sub = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    q = select(Journal).join(sub, (Journal.entity_id == sub.c.entity_id) & (Journal.revision == sub.c.m)).options(selectinload(Journal.lines)).where(Journal.deleted_at == None)
    if start_date: q = q.where(Journal.journal_date >= start_date)
    if end_date: q = q.where(Journal.journal_date <= end_date)
    js = (await db.execute(q.order_by(Journal.journal_date))).scalars().all()
    for j in js: j.evidence_ids = [l for l in (await db.execute(select(JournalEvidenceLink.evidence_entity_id).where((JournalEvidenceLink.journal_entity_id == j.entity_id) & (JournalEvidenceLink.journal_revision == j.revision) & (JournalEvidenceLink.deleted_at == None)))).scalars().all()]
    return js


@router.get("/api/journals/all-history", response_model=List[JournalRead])
async def get_all_journals_history(db: AsyncSession = Depends(get_db)):
    q = select(Journal).options(selectinload(Journal.lines)).order_by(Journal.created_at.desc())
    js = (await db.execute(q)).scalars().all()
    for j in js:
        j.evidence_ids = [l for l in (await db.execute(select(JournalEvidenceLink.evidence_entity_id).where((JournalEvidenceLink.journal_entity_id == j.entity_id) & (JournalEvidenceLink.journal_revision == j.revision) & (JournalEvidenceLink.deleted_at == None)))).scalars().all()]
    return js


@router.post("/api/journals", response_model=JournalRead)
async def create_journal(j: JournalCreate, db: AsyncSession = Depends(get_db)):
    await verify_fy_open(j.date, db)
    if sum(l.amount for l in j.lines if l.side == "debit") != sum(l.amount for l in j.lines if l.side == "credit"): raise HTTPException(400, "Imbalance")

    for line in j.lines:
        await verify_account_not_abstract(line.account_id, db)

    eid = ((await db.execute(select(func.max(Journal.entity_id)))).scalar() or 0) + 1
    db_j = Journal(entity_id=eid, revision=1, journal_date=j.date, description=j.description); db.add(db_j)
    for l in j.lines: db.add(JournalLine(journal_entity_id=eid, journal_revision=1, **l.model_dump()))
    for vid in j.evidence_ids: db.add(JournalEvidenceLink(journal_entity_id=eid, journal_revision=1, evidence_entity_id=vid))
    await db.commit()
    await broadcaster.publish("journal_updated")
    return await get_journal_response(eid, 1, db)


@router.put("/api/journals/{eid}", response_model=JournalRead)
async def update_journal(eid: int, j: JournalUpdate, db: AsyncSession = Depends(get_db)):
    await verify_fy_open(j.date, db)

    for line in j.lines:
        await verify_account_not_abstract(line.account_id, db)

    curr = (await db.execute(select(Journal).where(Journal.entity_id == eid).order_by(Journal.revision.desc()).limit(1))).scalar_one()
    await verify_fy_open(curr.journal_date, db)
    if curr.revision != j.expected_revision: raise HTTPException(409, "Conflict")
    nr = curr.revision + 1; db_j = Journal(entity_id=eid, revision=nr, journal_date=j.date, description=j.description); db.add(db_j)
    for l in j.lines: db.add(JournalLine(journal_entity_id=eid, journal_revision=nr, **l.model_dump()))
    for vid in j.evidence_ids: db.add(JournalEvidenceLink(journal_entity_id=eid, journal_revision=nr, evidence_entity_id=vid))
    await db.commit()
    await broadcaster.publish("journal_updated")
    return await get_journal_response(eid, nr, db)


@router.delete("/api/journals/{eid}")
async def delete_journal(eid: int, db: AsyncSession = Depends(get_db)):
    curr = (await db.execute(select(Journal).where(Journal.entity_id == eid).order_by(Journal.revision.desc()).limit(1))).scalar_one()
    await verify_fy_open(curr.journal_date, db)

    dep_link = (await db.execute(select(FixedAssetDepreciationLink).where(
        (FixedAssetDepreciationLink.journal_entity_id == eid) & (FixedAssetDepreciationLink.deleted_at == None)
    ))).scalar_one_or_none()
    if dep_link:
        raise HTTPException(400, "この仕訳は固定資産の償却仕訳として紐づけられているため、削除できません。先にリンクを解除してください。")

    sub_fa = select(FixedAsset.entity_id, func.max(FixedAsset.revision).label("m")).group_by(FixedAsset.entity_id).subquery()
    purchase_link = (await db.execute(select(FixedAsset).join(sub_fa, (FixedAsset.entity_id == sub_fa.c.entity_id) & (FixedAsset.revision == sub_fa.c.m)).where(FixedAsset.purchase_journal_entity_id == eid).where(FixedAsset.deleted_at == None))).scalar_one_or_none()
    if purchase_link:
        raise HTTPException(400, "この仕訳は固定資産の取得仕訳として紐づけられているため、削除できません。先に固定資産を削除してください。")

    nr = curr.revision + 1; db.add(Journal(entity_id=eid, revision=nr, journal_date=curr.journal_date, deleted_at=datetime.now())); await db.commit()
    await broadcaster.publish("journal_updated")
    return {"ok": True}


@router.get("/api/journals/{eid}/history", response_model=List[JournalRead])
async def get_history(eid: int, db: AsyncSession = Depends(get_db)):
    js = (await db.execute(select(Journal).options(selectinload(Journal.lines)).where(Journal.entity_id == eid).order_by(Journal.revision.asc()))).scalars().all()
    for j in js: j.evidence_ids = [l for l in (await db.execute(select(JournalEvidenceLink.evidence_entity_id).where((JournalEvidenceLink.journal_entity_id == j.entity_id) & (JournalEvidenceLink.journal_revision == j.revision)))).scalars().all()]
    return js


@router.post("/api/journals/{eid}/restore", response_model=JournalRead)
async def restore(eid: int, r: RestoreRequest, db: AsyncSession = Depends(get_db)):
    src = (await db.execute(select(Journal).options(selectinload(Journal.lines)).where((Journal.entity_id == eid) & (Journal.revision == r.revision)))).scalar_one()
    await verify_fy_open(src.journal_date, db)
    nr = ((await db.execute(select(func.max(Journal.revision)).where(Journal.entity_id == eid))).scalar() or 0) + 1
    db_j = Journal(entity_id=eid, revision=nr, journal_date=src.journal_date, description=src.description); db.add(db_j)
    for l in src.lines: db.add(JournalLine(journal_entity_id=eid, journal_revision=nr, side=l.side, account_id=l.account_id, amount=l.amount))
    await db.commit()
    await broadcaster.publish("journal_updated")
    return await get_journal_response(eid, nr, db)
