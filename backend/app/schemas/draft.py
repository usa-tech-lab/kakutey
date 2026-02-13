from pydantic import BaseModel, ConfigDict
from typing import List, Optional, Literal
from datetime import date, datetime


class DraftEntryLineBase(BaseModel):
    side: Literal["debit", "credit"]; account_id: int; amount: int


class DraftEntryLineRead(DraftEntryLineBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class DraftEntryBase(BaseModel):
    journal_date: date; description: Optional[str] = None; sort_order: int = 0; lines: List[DraftEntryLineBase] = []; evidence_ids: List[int] = []


class DraftEntryRead(BaseModel):
    id: int; journal_date: date; description: Optional[str] = None; sort_order: int; lines: List[DraftEntryLineRead]; evidence_ids: List[int] = []; is_balanced: bool
    model_config = ConfigDict(from_attributes=True)


class DraftCreate(BaseModel):
    title: str; description: Optional[str] = None; entries: List[DraftEntryBase] = []


class DraftUpdate(BaseModel):
    title: Optional[str] = None; description: Optional[str] = None; entries: List[DraftEntryBase] = []


class DraftRead(BaseModel):
    id: int; title: str; description: Optional[str] = None; entries: List[DraftEntryRead]; created_at: datetime; updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DraftListItem(BaseModel):
    id: int; title: str; description: Optional[str] = None; entry_count: int; created_at: datetime; updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DraftConfirmResult(BaseModel):
    confirmed_count: int; journal_entity_ids: List[int]
