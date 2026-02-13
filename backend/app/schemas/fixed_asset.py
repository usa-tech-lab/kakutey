from pydantic import BaseModel, ConfigDict
from typing import Optional, Literal, List
from datetime import date


class FixedAssetBase(BaseModel):
    name: str; acquisition_date: date; acquisition_cost: int; useful_life: int; depreciation_method: Literal["straight_line", "declining_balance"]
    purchase_journal_entity_id: Optional[int] = None


class DepreciationJournalInfo(BaseModel):
    journal_entity_id: int
    date: date
    description: str
    amount: int


class FixedAssetRead(FixedAssetBase):
    entity_id: int; revision: int
    depreciation_journals: List[DepreciationJournalInfo] = []
    model_config = ConfigDict(from_attributes=True)


class DepreciationResult(BaseModel):
    fixed_asset_id: int; target_year: int; depreciation_expense: int; accumulated_depreciation: int; book_value: int
