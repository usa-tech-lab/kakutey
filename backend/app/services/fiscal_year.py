import calendar
from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Account, Company, Journal, JournalLine, ClosingStatus, OpeningBalance
from app.schemas.account import AccountBalance


async def calculate_balances(year: int, db: AsyncSession):
    # Check closing status of previous year
    prev_st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year - 1))).scalar_one_or_none()
    is_closed = prev_st and prev_st.status == "closed"

    # Get all active accounts
    sub = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    accs = (await db.execute(select(Account).join(sub, (Account.entity_id == sub.c.entity_id) & (Account.revision == sub.c.m)).where(Account.deleted_at == None))).scalars().all()

    obs = {}
    if is_closed:
        res = await db.execute(select(OpeningBalance).where(OpeningBalance.year == year))
        for ob in res.scalars().all():
            obs[ob.account_id] = ob.balance

    balances = []
    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    sm = comp.fiscal_year_start_month if comp else 1
    s_date = date(year, sm, 1)
    ey = year if sm == 1 else year + 1
    em = 12 if sm == 1 else sm - 1
    _, last_day = calendar.monthrange(ey, em)
    e_date = date(ey, em, last_day)

    for acc in accs:
        opening = obs.get(acc.entity_id, 0)
        sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
        q = select(func.sum(JournalLine.amount)).join(Journal, (JournalLine.journal_entity_id == Journal.entity_id) & (JournalLine.journal_revision == Journal.revision)).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(Journal.deleted_at == None).where(Journal.journal_date >= s_date).where(Journal.journal_date <= e_date).where(JournalLine.account_id == acc.entity_id)

        debits = (await db.execute(q.where(JournalLine.side == "debit"))).scalar() or 0
        credits = (await db.execute(q.where(JournalLine.side == "credit"))).scalar() or 0

        if acc.category in ["asset", "expense"]:
            curr = opening + debits - credits
        else:
            curr = opening + credits - debits

        balances.append(AccountBalance(account_id=acc.entity_id, account_name=acc.name, opening_balance=opening, current_balance=curr))
    return balances
