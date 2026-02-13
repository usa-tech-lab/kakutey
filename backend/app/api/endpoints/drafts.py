from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Draft, DraftEntry, DraftEntryLine, DraftEntryEvidenceLink, Journal, JournalLine, JournalEvidenceLink
from app.core.deps import get_db, verify_fy_open, verify_account_not_abstract
from app.core.broadcaster import broadcaster
from app.schemas.draft import DraftCreate, DraftUpdate, DraftRead, DraftListItem, DraftEntryRead, DraftEntryLineRead, DraftConfirmResult

router = APIRouter()


async def _get_draft_or_404(draft_id: int, db: AsyncSession) -> Draft:
    draft = (await db.execute(select(Draft).where(Draft.id == draft_id))).scalar_one_or_none()
    if not draft:
        raise HTTPException(404, "下書きが見つかりません。")
    return draft


async def _build_draft_read(draft_id: int, db: AsyncSession) -> DraftRead:
    draft = await _get_draft_or_404(draft_id, db)
    entries = (await db.execute(select(DraftEntry).where(DraftEntry.draft_id == draft_id).order_by(DraftEntry.sort_order))).scalars().all()
    entry_reads = []
    for entry in entries:
        lines = (await db.execute(select(DraftEntryLine).where(DraftEntryLine.draft_entry_id == entry.id))).scalars().all()
        evidence_ids = list((await db.execute(select(DraftEntryEvidenceLink.evidence_entity_id).where(DraftEntryEvidenceLink.draft_entry_id == entry.id))).scalars().all())
        line_reads = [DraftEntryLineRead(id=l.id, side=l.side, account_id=l.account_id, amount=l.amount) for l in lines]
        debit = sum(l.amount for l in lines if l.side == "debit")
        credit = sum(l.amount for l in lines if l.side == "credit")
        entry_reads.append(DraftEntryRead(
            id=entry.id, journal_date=entry.journal_date, description=entry.description,
            sort_order=entry.sort_order, lines=line_reads, evidence_ids=evidence_ids,
            is_balanced=debit == credit and debit > 0
        ))
    return DraftRead(id=draft.id, title=draft.title, description=draft.description, entries=entry_reads, created_at=draft.created_at, updated_at=draft.updated_at)


async def _validate_entry_accounts(entries_data, db: AsyncSession):
    for entry in entries_data:
        for line in entry.lines:
            await verify_account_not_abstract(line.account_id, db)


def _add_entries_to_db(draft: Draft, entries_data, db: AsyncSession):
    for i, e in enumerate(entries_data):
        entry = DraftEntry(draft_id=draft.id, journal_date=e.journal_date, description=e.description, sort_order=e.sort_order if e.sort_order else i)
        db.add(entry)
        for l in e.lines:
            entry.lines.append(DraftEntryLine(side=l.side, account_id=l.account_id, amount=l.amount))
        for eid in e.evidence_ids:
            entry.evidence_links.append(DraftEntryEvidenceLink(evidence_entity_id=eid))


@router.get("/api/drafts", response_model=List[DraftListItem])
async def get_drafts(db: AsyncSession = Depends(get_db)):
    drafts = (await db.execute(select(Draft).order_by(Draft.updated_at.desc()))).scalars().all()
    result = []
    for d in drafts:
        count = (await db.execute(select(func.count()).select_from(DraftEntry).where(DraftEntry.draft_id == d.id))).scalar()
        result.append(DraftListItem(id=d.id, title=d.title, description=d.description, entry_count=count, created_at=d.created_at, updated_at=d.updated_at))
    return result


@router.post("/api/drafts", response_model=DraftRead)
async def create_draft(data: DraftCreate, db: AsyncSession = Depends(get_db)):
    await _validate_entry_accounts(data.entries, db)
    draft = Draft(title=data.title, description=data.description)
    db.add(draft)
    await db.flush()
    _add_entries_to_db(draft, data.entries, db)
    await db.commit()
    await broadcaster.publish("draft_updated")
    return await _build_draft_read(draft.id, db)


@router.get("/api/drafts/{draft_id}", response_model=DraftRead)
async def get_draft(draft_id: int, db: AsyncSession = Depends(get_db)):
    return await _build_draft_read(draft_id, db)


@router.put("/api/drafts/{draft_id}", response_model=DraftRead)
async def update_draft(draft_id: int, data: DraftUpdate, db: AsyncSession = Depends(get_db)):
    draft = await _get_draft_or_404(draft_id, db)
    await _validate_entry_accounts(data.entries, db)
    if data.title is not None:
        draft.title = data.title
    if data.description is not None:
        draft.description = data.description
    # 全エントリを削除して再作成
    await db.execute(DraftEntryLine.__table__.delete().where(DraftEntryLine.draft_entry_id.in_(select(DraftEntry.id).where(DraftEntry.draft_id == draft_id))))
    await db.execute(DraftEntryEvidenceLink.__table__.delete().where(DraftEntryEvidenceLink.draft_entry_id.in_(select(DraftEntry.id).where(DraftEntry.draft_id == draft_id))))
    await db.execute(DraftEntry.__table__.delete().where(DraftEntry.draft_id == draft_id))
    await db.flush()
    _add_entries_to_db(draft, data.entries, db)
    await db.commit()
    await broadcaster.publish("draft_updated")
    return await _build_draft_read(draft_id, db)


@router.delete("/api/drafts/{draft_id}")
async def delete_draft(draft_id: int, db: AsyncSession = Depends(get_db)):
    await _get_draft_or_404(draft_id, db)
    await db.execute(DraftEntryLine.__table__.delete().where(DraftEntryLine.draft_entry_id.in_(select(DraftEntry.id).where(DraftEntry.draft_id == draft_id))))
    await db.execute(DraftEntryEvidenceLink.__table__.delete().where(DraftEntryEvidenceLink.draft_entry_id.in_(select(DraftEntry.id).where(DraftEntry.draft_id == draft_id))))
    await db.execute(DraftEntry.__table__.delete().where(DraftEntry.draft_id == draft_id))
    await db.execute(Draft.__table__.delete().where(Draft.id == draft_id))
    await db.commit()
    await broadcaster.publish("draft_updated")
    return {"ok": True}


@router.post("/api/drafts/{draft_id}/confirm", response_model=DraftConfirmResult)
async def confirm_draft(draft_id: int, db: AsyncSession = Depends(get_db)):
    draft = await _get_draft_or_404(draft_id, db)
    entries = (await db.execute(select(DraftEntry).where(DraftEntry.draft_id == draft_id).order_by(DraftEntry.sort_order))).scalars().all()

    if not entries:
        raise HTTPException(400, "下書きに仕訳エントリがありません。")

    # 全エントリの行を読み込み＆バリデーション
    entries_with_lines = []
    errors = []
    for i, entry in enumerate(entries, 1):
        lines = (await db.execute(select(DraftEntryLine).where(DraftEntryLine.draft_entry_id == entry.id))).scalars().all()
        evidence_ids = list((await db.execute(select(DraftEntryEvidenceLink.evidence_entity_id).where(DraftEntryEvidenceLink.draft_entry_id == entry.id))).scalars().all())
        if not lines:
            errors.append(f"仕訳{i}: 行がありません。")
            continue
        debit = sum(l.amount for l in lines if l.side == "debit")
        credit = sum(l.amount for l in lines if l.side == "credit")
        if debit != credit:
            errors.append(f"仕訳{i}: 貸借不一致（借方={debit}, 貸方={credit}）")
        if debit == 0:
            errors.append(f"仕訳{i}: 金額が0です。")
        entries_with_lines.append((entry, lines, evidence_ids))
    if errors:
        raise HTTPException(400, "\n".join(errors))

    # 会計年度・科目バリデーション
    for entry, lines, _ in entries_with_lines:
        await verify_fy_open(entry.journal_date, db)
        for line in lines:
            await verify_account_not_abstract(line.account_id, db)

    # 仕訳レコード作成
    max_eid = (await db.execute(select(func.max(Journal.entity_id)))).scalar() or 0
    created_ids = []

    for entry, lines, evidence_ids in entries_with_lines:
        max_eid += 1
        eid = max_eid
        db.add(Journal(entity_id=eid, revision=1, journal_date=entry.journal_date, description=entry.description))
        for l in lines:
            db.add(JournalLine(journal_entity_id=eid, journal_revision=1, side=l.side, account_id=l.account_id, amount=l.amount))
        for ev_eid in evidence_ids:
            db.add(JournalEvidenceLink(journal_entity_id=eid, journal_revision=1, evidence_entity_id=ev_eid))
        created_ids.append(eid)

    # 下書き削除
    await db.execute(DraftEntryLine.__table__.delete().where(DraftEntryLine.draft_entry_id.in_(select(DraftEntry.id).where(DraftEntry.draft_id == draft_id))))
    await db.execute(DraftEntryEvidenceLink.__table__.delete().where(DraftEntryEvidenceLink.draft_entry_id.in_(select(DraftEntry.id).where(DraftEntry.draft_id == draft_id))))
    await db.execute(DraftEntry.__table__.delete().where(DraftEntry.draft_id == draft_id))
    await db.execute(Draft.__table__.delete().where(Draft.id == draft_id))
    await db.commit()
    await broadcaster.publish("journal_updated")
    await broadcaster.publish("draft_updated")

    return DraftConfirmResult(confirmed_count=len(created_ids), journal_entity_ids=created_ids)
