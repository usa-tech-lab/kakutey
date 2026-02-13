from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.deps import get_db
from app.schemas.financial_statement import PlData, BsData
from app.services.financial_statement import get_pl_data, get_bs_data

router = APIRouter()


@router.get("/api/financial-statements/pl/{year}", response_model=PlData)
async def get_pl(year: int, db: AsyncSession = Depends(get_db)):
    return await get_pl_data(year, db)


@router.get("/api/financial-statements/bs/{year}", response_model=BsData)
async def get_bs(year: int, db: AsyncSession = Depends(get_db)):
    return await get_bs_data(year, db)
