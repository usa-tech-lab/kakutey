from datetime import date, datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Account
from app.core.deps import get_db, verify_fy_open, verify_abstract_parent
from app.core.broadcaster import broadcaster
from app.schemas.account import AccountCreate, AccountUpdate, AccountRead

router = APIRouter()


@router.get("/api/accounts", response_model=List[AccountRead])
async def get_accounts(db: AsyncSession = Depends(get_db)):
    sub = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    return (await db.execute(select(Account).join(sub, (Account.entity_id == sub.c.entity_id) & (Account.revision == sub.c.m)).where(Account.deleted_at == None))).scalars().all()


@router.post("/api/accounts", response_model=AccountRead)
async def create_account(a: AccountCreate, db: AsyncSession = Depends(get_db)):
    await verify_fy_open(date.today(), db)
    await verify_abstract_parent(a.parent_entity_id, db)
    eid = ((await db.execute(select(func.max(Account.entity_id)))).scalar() or 0) + 1
    db_acc = Account(**a.model_dump(), entity_id=eid, revision=1, is_system=0); db.add(db_acc); await db.commit(); await db.refresh(db_acc)
    await broadcaster.publish("account_updated")
    return db_acc


@router.put("/api/accounts/{eid}", response_model=AccountRead)
async def update_account(eid: int, a: AccountUpdate, db: AsyncSession = Depends(get_db)):
    await verify_fy_open(date.today(), db)
    await verify_abstract_parent(a.parent_entity_id, db)
    curr = (await db.execute(select(Account).where(Account.entity_id == eid).order_by(Account.revision.desc()).limit(1))).scalar_one_or_none()
    if not curr: raise HTTPException(404, "Account not found")
    if curr.revision != a.expected_revision: raise HTTPException(409, "Conflict")

    nr = curr.revision + 1
    db_acc = Account(**a.model_dump(exclude={"expected_revision"}), entity_id=eid, revision=nr, is_system=curr.is_system)
    db.add(db_acc); await db.commit(); await db.refresh(db_acc)
    await broadcaster.publish("account_updated")
    return db_acc


@router.delete("/api/accounts/{eid}")
async def delete_account(eid: int, db: AsyncSession = Depends(get_db)):
    await verify_fy_open(date.today(), db)
    curr = (await db.execute(select(Account).where(Account.entity_id == eid).order_by(Account.revision.desc()).limit(1))).scalar_one_or_none()
    if not curr: raise HTTPException(404, "Account not found")

    nr = curr.revision + 1
    db_acc = Account(
        entity_id=eid, revision=nr,
        code=curr.code, name=curr.name, category=curr.category,
        display_order=curr.display_order, is_system=curr.is_system,
        deleted_at=datetime.now()
    )
    db.add(db_acc); await db.commit()
    await broadcaster.publish("account_updated")
    return {"ok": True}
