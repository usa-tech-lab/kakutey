from datetime import date
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Journal, JournalLine
from app.schemas.ledger import LedgerLine, ExpenseGroup, ExpenseBookRead


async def generate_grouped_ledger(account_query, start_date: Optional[date], end_date: Optional[date], db: AsyncSession):
    accs = (await db.execute(account_query)).scalars().all()
    sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    groups = []; grand_total = 0
    for acc in accs:
        q = select(JournalLine, Journal.journal_date, Journal.description).join(Journal, (JournalLine.journal_entity_id == Journal.entity_id) & (JournalLine.journal_revision == Journal.revision)).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(JournalLine.account_id == acc.entity_id).where(Journal.deleted_at == None)
        if start_date: q = q.where(Journal.journal_date >= start_date)
        if end_date: q = q.where(Journal.journal_date <= end_date)

        rows = (await db.execute(q.order_by(Journal.journal_date))).all()
        lines = []; total = 0
        for r in rows:
            amt = r.JournalLine.amount
            dr = amt if r.JournalLine.side == "debit" else 0
            cr = amt if r.JournalLine.side == "credit" else 0
            if acc.category in ("asset", "expense"):
                total += dr - cr
            else:
                total += cr - dr
            lines.append(LedgerLine(date=r.journal_date, description=r.description, debit=dr, credit=cr, balance=total))
        if lines: groups.append(ExpenseGroup(account_name=acc.name, total_amount=total, lines=lines)); grand_total += total
    return ExpenseBookRead(groups=groups, grand_total=grand_total)
