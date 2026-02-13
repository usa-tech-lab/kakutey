from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Account, Company, Journal, JournalLine, ClosingStatus, OpeningBalance
from app.core.deps import get_db
from app.schemas.ledger import LedgerLine, LedgerRead, ExpenseBookRead
from app.services.ledger import generate_grouped_ledger

router = APIRouter()


@router.get("/api/ledgers/cash", response_model=LedgerRead)
async def get_ledger(account_id: int, start_date: Optional[date] = None, end_date: Optional[date] = None, db: AsyncSession = Depends(get_db)):
    acc = (await db.execute(select(Account).where(Account.entity_id == account_id).order_by(Account.revision.desc()).limit(1))).scalar_one()

    opening_balance = 0
    if start_date:
        comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
        sm = comp.fiscal_year_start_month if comp else 1
        year = start_date.year if start_date.month >= sm else start_date.year - 1

        prev_st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year - 1))).scalar_one_or_none()
        is_closed = prev_st and prev_st.status == "closed"
        if is_closed:
            ob_res = (await db.execute(select(OpeningBalance).where(OpeningBalance.year == year).where(OpeningBalance.account_id == account_id))).scalar_one_or_none()
            if ob_res:
                opening_balance = ob_res.balance

    sub = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    q = select(JournalLine, Journal.journal_date, Journal.description).join(Journal, (JournalLine.journal_entity_id == Journal.entity_id) & (JournalLine.journal_revision == Journal.revision)).join(sub, (Journal.entity_id == sub.c.entity_id) & (Journal.revision == sub.c.m)).where(JournalLine.account_id == account_id).where(Journal.deleted_at == None)
    if start_date: q = q.where(Journal.journal_date >= start_date)
    if end_date: q = q.where(Journal.journal_date <= end_date)

    rows = (await db.execute(q.order_by(Journal.journal_date))).all()
    lines = []; td = 0; tc = 0; bal = opening_balance
    for r in rows:
        d = r.JournalLine.amount if r.JournalLine.side == "debit" else 0
        c = r.JournalLine.amount if r.JournalLine.side == "credit" else 0
        td += d; tc += c
        if acc.category in ["asset", "expense"]: bal += (d - c)
        else: bal += (c - d)
        lines.append(LedgerLine(date=r.journal_date, description=r.description, debit=d, credit=c, balance=bal))

    return LedgerRead(account_name=acc.name, lines=lines, total_debit=td, total_credit=tc, balance=bal, opening_balance=opening_balance)


@router.get("/api/ledgers/general", response_model=ExpenseBookRead)
async def get_general_ledger(start_date: Optional[date] = None, end_date: Optional[date] = None, db: AsyncSession = Depends(get_db)):
    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    q = select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.deleted_at == None).order_by(Account.code)
    return await generate_grouped_ledger(q, start_date, end_date, db)


@router.get("/api/ledgers/expense", response_model=ExpenseBookRead)
async def get_expense_book(start_date: Optional[date] = None, end_date: Optional[date] = None, db: AsyncSession = Depends(get_db)):
    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    q = select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.category == "expense").where(Account.deleted_at == None).order_by(Account.code)
    return await generate_grouped_ledger(q, start_date, end_date, db)
