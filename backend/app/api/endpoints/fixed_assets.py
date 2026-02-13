from datetime import date, datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Account, Company, Journal, JournalLine, FixedAsset, ClosingStatus, FixedAssetDepreciationLink
from app.core.deps import get_db, verify_fy_open
from app.core.broadcaster import broadcaster
from app.schemas.fixed_asset import FixedAssetBase, FixedAssetRead, DepreciationResult, DepreciationJournalInfo
from app.services.fixed_asset import get_assets_list, calculate_depreciation

router = APIRouter()


async def _get_depreciation_journals(asset_eid: int, db: AsyncSession) -> List[DepreciationJournalInfo]:
    links = (await db.execute(
        select(FixedAssetDepreciationLink.journal_entity_id)
        .where(FixedAssetDepreciationLink.fixed_asset_entity_id == asset_eid)
        .where(FixedAssetDepreciationLink.deleted_at == None)
    )).scalars().all()
    if not links:
        return []

    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    results = []
    for jeid in links:
        j = (await db.execute(
            select(Journal).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m))
            .where(Journal.entity_id == jeid).where(Journal.deleted_at == None)
        )).scalar_one_or_none()
        if not j:
            continue
        # Get debit amount (depreciation expense)
        line = (await db.execute(
            select(JournalLine).where(
                (JournalLine.journal_entity_id == jeid) & (JournalLine.journal_revision == j.revision) & (JournalLine.side == "debit")
            )
        )).scalars().first()
        amount = line.amount if line else 0
        results.append(DepreciationJournalInfo(
            journal_entity_id=jeid, date=j.journal_date, description=j.description or "", amount=amount
        ))
    return results


async def _to_read(a: FixedAsset, db: AsyncSession) -> FixedAssetRead:
    dep_js = await _get_depreciation_journals(a.entity_id, db)
    return FixedAssetRead(
        entity_id=a.entity_id, revision=a.revision, name=a.name,
        acquisition_date=a.acquisition_date, acquisition_cost=a.acquisition_cost,
        useful_life=a.useful_life, depreciation_method=a.depreciation_method,
        purchase_journal_entity_id=a.purchase_journal_entity_id,
        depreciation_journals=dep_js,
    )


@router.get("/api/fixed-assets/candidates")
async def get_fixed_asset_candidates(db: AsyncSession = Depends(get_db)):
    exclude_names = ["現金", "預金", "売掛金", "受取手形", "事業主貸", "棚卸資産", "立替金"]
    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    acc_q = select(Account.entity_id).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.category == "asset").where(Account.deleted_at == None)
    for name in exclude_names:
        acc_q = acc_q.where(~Account.name.contains(name))

    asset_acc_ids = (await db.execute(acc_q)).scalars().all()

    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    q = select(Journal, JournalLine, Account.name).join(JournalLine, (Journal.entity_id == JournalLine.journal_entity_id) & (Journal.revision == JournalLine.journal_revision)).join(Account, JournalLine.account_id == Account.entity_id).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(JournalLine.account_id.in_(asset_acc_ids)).where(JournalLine.side == "debit").where(JournalLine.amount >= 100000).where(Journal.deleted_at == None)

    sub_fa = select(FixedAsset.entity_id, func.max(FixedAsset.revision).label("m")).group_by(FixedAsset.entity_id).subquery()
    linked_js_q = select(FixedAsset.purchase_journal_entity_id).join(sub_fa, (FixedAsset.entity_id == sub_fa.c.entity_id) & (FixedAsset.revision == sub_fa.c.m)).where(FixedAsset.purchase_journal_entity_id != None).where(FixedAsset.deleted_at == None)
    q = q.where(~Journal.entity_id.in_(linked_js_q))

    results = (await db.execute(q)).all()
    return [{"journal_entity_id": r.Journal.entity_id, "journal_revision": r.Journal.revision, "date": r.Journal.journal_date, "description": r.Journal.description, "amount": r.JournalLine.amount, "account_name": r.name} for r in results]


@router.post("/api/fixed-assets", response_model=FixedAssetRead)
async def create_asset(a: FixedAssetBase, db: AsyncSession = Depends(get_db)):
    await verify_fy_open(a.acquisition_date, db)
    eid = ((await db.execute(select(func.max(FixedAsset.entity_id)))).scalar() or 0) + 1
    db_a = FixedAsset(**a.model_dump(), entity_id=eid, revision=1); db.add(db_a); await db.commit(); await db.refresh(db_a)
    await broadcaster.publish("fixed_asset_updated")
    return await _to_read(db_a, db)


@router.get("/api/fixed-assets", response_model=List[FixedAssetRead])
async def get_assets(db: AsyncSession = Depends(get_db)):
    assets = await get_assets_list(db)
    return [await _to_read(a, db) for a in assets]


@router.delete("/api/fixed-assets/{eid}")
async def delete_asset(eid: int, db: AsyncSession = Depends(get_db)):
    a = (await db.execute(select(FixedAsset).where(FixedAsset.entity_id == eid).order_by(FixedAsset.revision.desc()).limit(1))).scalar_one_or_none()
    if not a: raise HTTPException(status_code=404, detail="Asset not found")

    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    sm = comp.fiscal_year_start_month if comp else 1

    def get_fy(d: date, start_mon: int):
        if d.month < start_mon: return d.year - 1
        return d.year

    acq_fy = get_fy(a.acquisition_date, sm)

    closed_years = (await db.execute(select(ClosingStatus.year).where(ClosingStatus.year >= acq_fy).where(ClosingStatus.status == "closed"))).scalars().all()
    if closed_years:
        raise HTTPException(status_code=400, detail=f"{min(closed_years)}年度以降がすでに決算済みのため、削除できません。")

    dep_links = (await db.execute(
        select(FixedAssetDepreciationLink).where(
            FixedAssetDepreciationLink.fixed_asset_entity_id == eid
        ).where(FixedAssetDepreciationLink.deleted_at == None)
    )).scalars().all()
    if dep_links:
        raise HTTPException(status_code=400, detail="減価償却仕訳が紐づいているため、削除できません。先にリンクを解除してください。")

    nr = a.revision + 1
    db.add(FixedAsset(
        entity_id=eid, revision=nr, name=a.name,
        acquisition_date=a.acquisition_date, acquisition_cost=a.acquisition_cost,
        useful_life=a.useful_life, depreciation_method=a.depreciation_method,
        purchase_journal_entity_id=a.purchase_journal_entity_id,
        deleted_at=datetime.now()
    ))
    await db.commit()
    await broadcaster.publish("fixed_asset_updated")
    return {"ok": True}


@router.get("/api/fixed-assets/{eid}/depreciation", response_model=DepreciationResult)
async def get_dep(eid: int, target_year: int, db: AsyncSession = Depends(get_db)):
    return await calculate_depreciation(eid, target_year, db)


@router.post("/api/fixed-assets/{eid}/depreciation-links")
async def link_depreciation_journal(eid: int, body: dict, db: AsyncSession = Depends(get_db)):
    jeid = body.get("journal_entity_id")
    if not jeid:
        raise HTTPException(status_code=400, detail="journal_entity_id is required")

    # Verify asset exists
    a = (await db.execute(select(FixedAsset).where(FixedAsset.entity_id == eid).order_by(FixedAsset.revision.desc()).limit(1))).scalar_one_or_none()
    if not a or a.deleted_at:
        raise HTTPException(status_code=404, detail="Asset not found")

    # Verify journal exists
    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    j = (await db.execute(select(Journal).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(Journal.entity_id == jeid).where(Journal.deleted_at == None))).scalar_one_or_none()
    if not j:
        raise HTTPException(status_code=404, detail="Journal not found")

    # Verify FY is open
    await verify_fy_open(j.journal_date, db)

    # Check duplicate
    existing = (await db.execute(
        select(FixedAssetDepreciationLink).where(
            (FixedAssetDepreciationLink.fixed_asset_entity_id == eid) &
            (FixedAssetDepreciationLink.journal_entity_id == jeid) &
            (FixedAssetDepreciationLink.deleted_at == None)
        )
    )).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Already linked")

    db.add(FixedAssetDepreciationLink(fixed_asset_entity_id=eid, journal_entity_id=jeid))
    await db.commit()
    await broadcaster.publish("fixed_asset_updated")
    return {"ok": True}


@router.delete("/api/fixed-assets/{eid}/depreciation-links/{jeid}")
async def unlink_depreciation_journal(eid: int, jeid: int, db: AsyncSession = Depends(get_db)):
    link = (await db.execute(
        select(FixedAssetDepreciationLink).where(
            (FixedAssetDepreciationLink.fixed_asset_entity_id == eid) &
            (FixedAssetDepreciationLink.journal_entity_id == jeid) &
            (FixedAssetDepreciationLink.deleted_at == None)
        )
    )).scalar_one_or_none()
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")

    # Verify FY is open for the linked journal
    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    j = (await db.execute(select(Journal).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(Journal.entity_id == jeid).where(Journal.deleted_at == None))).scalar_one_or_none()
    if j:
        await verify_fy_open(j.journal_date, db)

    link.deleted_at = datetime.now()
    await db.commit()
    await broadcaster.publish("fixed_asset_updated")
    return {"ok": True}


@router.get("/api/fixed-assets/{eid}/depreciation-candidates")
async def get_depreciation_candidates(eid: int, db: AsyncSession = Depends(get_db)):
    # Find accounts with "減価償却費" in name
    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    dep_acc_ids = (await db.execute(
        select(Account.entity_id).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m))
        .where(Account.name.contains("減価償却費")).where(Account.deleted_at == None).where(Account.is_abstract == 0)
    )).scalars().all()
    if not dep_acc_ids:
        return []

    # Find journals with debit to depreciation expense accounts
    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    q = (select(Journal, JournalLine)
         .join(JournalLine, (Journal.entity_id == JournalLine.journal_entity_id) & (Journal.revision == JournalLine.journal_revision))
         .join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m))
         .where(JournalLine.account_id.in_(dep_acc_ids))
         .where(JournalLine.side == "debit")
         .where(Journal.deleted_at == None))

    # Exclude already linked to ANY asset
    linked_q = select(FixedAssetDepreciationLink.journal_entity_id).where(FixedAssetDepreciationLink.deleted_at == None)
    q = q.where(~Journal.entity_id.in_(linked_q))

    results = (await db.execute(q)).all()
    return [{"journal_entity_id": r.Journal.entity_id, "date": r.Journal.journal_date, "description": r.Journal.description, "amount": r.JournalLine.amount} for r in results]
