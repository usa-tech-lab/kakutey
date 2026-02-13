from pydantic import BaseModel
from typing import List, Literal
from datetime import date


class FiscalYear(BaseModel):
    year: int; start_date: date; end_date: date; status: Literal["open", "closed"]; has_data: bool


class FiscalYearInfo(BaseModel):
    start_month: int; available_years: List[FiscalYear]; current_year: int


class AddFiscalYearRequest(BaseModel):
    direction: Literal["forward", "backward"]
