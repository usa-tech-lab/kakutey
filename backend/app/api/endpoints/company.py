from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models import Company
from app.core.deps import get_db
from app.core.broadcaster import broadcaster
from app.schemas.company import CompanyBase, CompanyRead

router = APIRouter()


@router.get("/api/company", response_model=CompanyRead)
async def get_company(db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Company).where(Company.id == 1))
    comp = res.scalar_one_or_none()
    if not comp: raise HTTPException(404, "Company not found")
    return comp


@router.put("/api/company", response_model=CompanyRead)
async def update_company(c: CompanyBase, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Company).where(Company.id == 1))
    db_comp = res.scalar_one_or_none()
    if not db_comp:
        db_comp = Company(id=1, **c.model_dump())
        db.add(db_comp)
    else:
        for k, v in c.model_dump().items(): setattr(db_comp, k, v)
    await db.commit(); await db.refresh(db_comp)
    await broadcaster.publish("company_updated")
    return db_comp
