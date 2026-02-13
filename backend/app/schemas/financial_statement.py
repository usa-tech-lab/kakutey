from pydantic import BaseModel
from typing import List, Optional


class FinancialStatementItem(BaseModel):
    account_id: Optional[int]
    account_name: str
    amount: int
    standard_code: Optional[str] = None
    parent_entity_id: Optional[int] = None
    is_abstract: bool = False
    relative_depth: int = 0
    is_total: bool = False


class PlData(BaseModel):
    year: int
    items: List[FinancialStatementItem]
    net_income: int


class BsSection(BaseModel):
    category: str
    items: List[FinancialStatementItem]


class BsData(BaseModel):
    year: int
    sections: List[BsSection]
    net_income: int
    is_balanced: bool
