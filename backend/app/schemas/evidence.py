from pydantic import BaseModel, ConfigDict
from typing import List
from datetime import date


class TagRead(BaseModel):
    name: str


class LinkedJournalRead(BaseModel):
    entity_id: int; revision: int; journal_date: date


class EvidenceRead(BaseModel):
    entity_id: int; revision: int; file_id: str; display_name: str; file_type: str; tags: List[TagRead] = []; linked_journals: List[LinkedJournalRead] = []
    model_config = ConfigDict(from_attributes=True)
