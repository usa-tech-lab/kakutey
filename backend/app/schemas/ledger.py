from pydantic import BaseModel
from typing import List, Optional
from datetime import date


class LedgerLine(BaseModel):
    date: date; description: Optional[str]; debit: int = 0; credit: int = 0; balance: int = 0


class LedgerRead(BaseModel):
    account_name: str; lines: List[LedgerLine]; total_debit: int; total_credit: int; balance: int; opening_balance: int = 0


class ExpenseGroup(BaseModel):
    account_name: str; total_amount: int; lines: List[LedgerLine]


class ExpenseBookRead(BaseModel):
    groups: List[ExpenseGroup]; grand_total: int
