from pydantic import BaseModel, ConfigDict
from typing import List, Optional, Literal
from datetime import date, datetime


class JournalLineBase(BaseModel):
    side: Literal["debit", "credit"]; account_id: int; amount: int


class JournalCreate(BaseModel):
    date: date; description: Optional[str] = None; lines: List[JournalLineBase]; evidence_ids: List[int] = []


class JournalUpdate(JournalCreate): expected_revision: int


class JournalLineRead(JournalLineBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class JournalRead(BaseModel):
    id: int; entity_id: int; revision: int; journal_date: date; description: Optional[str] = None; lines: List[JournalLineRead]; evidence_ids: List[int] = []; created_at: datetime; deleted_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


class RestoreRequest(BaseModel): revision: int
