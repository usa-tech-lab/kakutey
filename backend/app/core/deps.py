from datetime import date
from typing import Optional
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Account, Company, ClosingStatus
from app.core.database import AsyncSessionLocal


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def verify_fy_open(d: date, db: AsyncSession):
    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    sm = comp.fiscal_year_start_month if comp else 1
    fy = d.year if d.month >= sm else d.year - 1
    st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == fy))).scalar_one_or_none()
    if st and st.status == "closed":
        raise HTTPException(400, f"{fy}年度は決算済みのため、操作できません。")


async def verify_abstract_parent(parent_eid: Optional[int], db: AsyncSession):
    if parent_eid is not None:
        sub = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
        parent = (await db.execute(select(Account).join(sub, (Account.entity_id == sub.c.entity_id) & (Account.revision == sub.c.m)).where(Account.entity_id == parent_eid).where(Account.deleted_at == None))).scalar_one_or_none()
        if not parent:
            raise HTTPException(400, "指定された親科目が見つかりません。")
        if parent.is_abstract != 1:
            raise HTTPException(400, "親科目には集計用科目（is_abstract=1）しか指定できません。")


async def verify_account_not_abstract(account_id: int, db: AsyncSession):
    sub = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    acc = (await db.execute(select(Account).join(sub, (Account.entity_id == sub.c.entity_id) & (Account.revision == sub.c.m)).where(Account.entity_id == account_id).where(Account.deleted_at == None))).scalar_one_or_none()
    if not acc:
        raise HTTPException(400, f"勘定科目(ID:{account_id})が見つかりません。")
    if acc.is_abstract == 1:
        raise HTTPException(400, f"勘定科目「{acc.name}」は集計用科目のため、仕訳には使用できません。")
