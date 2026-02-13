from pydantic import BaseModel
from typing import List, Optional


class ExportRequest(BaseModel):
    target_years: Optional[List[int]] = None
