from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, delete
from models import Account, ClosingStatus, OpeningBalance
from app.core.deps import get_db
from app.core.broadcaster import broadcaster
from app.services.fiscal_year import calculate_balances
from app.services.financial_statement import get_pl_data

router = APIRouter()


@router.post("/api/closing/{year}/execute")
async def execute_closing(year: int, db: AsyncSession = Depends(get_db)):
    # 0. Check status
    st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year))).scalar_one_or_none()
    if st and st.status == "closed":
        raise HTTPException(status_code=400, detail=f"{year}年度はすでに決算済みです。")

    # 1. Proceed with closing
    balances = await calculate_balances(year, db)
    pl_res = await get_pl_data(year, db)
    net_income = pl_res.net_income

    await db.execute(delete(OpeningBalance).where(OpeningBalance.year == year + 1))

    sub = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    accs = {a.entity_id: a for a in (await db.execute(select(Account).join(sub, (Account.entity_id == sub.c.entity_id) & (Account.revision == sub.c.m)).where(Account.deleted_at == None))).scalars().all()}

    for b in balances:
        acc = accs.get(b.account_id)
        if not acc: continue

        opening_next = 0
        if acc.category in ["asset", "liability", "equity"]:
            opening_next = b.current_balance

            if acc.name == "元入金":
                opening_next += net_income

        db.add(OpeningBalance(year=year + 1, account_id=b.account_id, balance=opening_next))

    st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year))).scalar_one_or_none()
    if not st:
        st = ClosingStatus(year=year, status="closed")
        db.add(st)
    else:
        st.status = "closed"
        st.updated_at = datetime.now()

    await db.commit()
    await broadcaster.publish("closing_updated")
    return {"ok": True}


@router.post("/api/closing/{year}/reopen")
async def reopen_closing(year: int, db: AsyncSession = Depends(get_db)):
    st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year))).scalar_one_or_none()
    if st:
        st.status = "open"
        st.updated_at = datetime.now()

    await db.execute(delete(OpeningBalance).where(OpeningBalance.year == year + 1))

    await db.commit()
    await broadcaster.publish("closing_updated")
    return {"ok": True}
