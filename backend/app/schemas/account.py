from pydantic import BaseModel, ConfigDict
from typing import Optional, List


class AccountBase(BaseModel):
    code: str
    name: str
    category: str
    display_order: int = 0
    report_type: Optional[str] = None
    report_category: Optional[str] = None
    report_item_name: Optional[str] = None
    standard_code: Optional[str] = None
    parent_entity_id: Optional[int] = None
    is_abstract: int = 0


class AccountCreate(AccountBase): pass
class AccountUpdate(AccountBase): expected_revision: int


class AccountRead(AccountBase):
    id: int; entity_id: int; revision: int; is_system: int
    model_config = ConfigDict(from_attributes=True)


class AccountBalance(BaseModel):
    account_id: int; account_name: str; opening_balance: int; current_balance: int


class AccountBalances(BaseModel):
    year: int; balances: List[AccountBalance]
