from pydantic import BaseModel, ConfigDict
from typing import Optional


class CompanyBase(BaseModel):
    name: str; registration_number: Optional[str] = None; fiscal_year_start_month: int = 1


class CompanyRead(CompanyBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
