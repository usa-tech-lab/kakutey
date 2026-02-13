import calendar
from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Company, Journal, ClosingStatus
from app.core.deps import get_db
from app.core.broadcaster import broadcaster
from app.schemas.fiscal_year import FiscalYear, FiscalYearInfo, AddFiscalYearRequest
from app.schemas.account import AccountBalances
from app.services.fiscal_year import calculate_balances

router = APIRouter()


@router.get("/api/fiscal-year", response_model=FiscalYearInfo)
async def get_fiscal_year_info(db: AsyncSession = Depends(get_db)):
    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    start_month = comp.fiscal_year_start_month if comp else 1

    min_date = (await db.execute(select(func.min(Journal.journal_date)))).scalar()
    closing_years = (await db.execute(select(ClosingStatus.year))).scalars().all()

    current_date = date.today()
    def get_fiscal_year(d: date, sm: int):
        if d.month < sm: return d.year - 1
        return d.year
    current_fy = get_fiscal_year(current_date, start_month)

    all_years = set(closing_years)
    all_years.add(current_fy)
    if min_date:
        all_years.add(get_fiscal_year(min_date, start_month))

    sorted_years = sorted(list(all_years))
    if not sorted_years:
        sorted_years = [current_fy]

    start_year = min(sorted_years)
    end_year = max(sorted_years)

    available_years = []
    for y in range(start_year, end_year + 1):
        s_date = date(y, start_month, 1)
        ey = y if start_month == 1 else y + 1
        em = 12 if start_month == 1 else start_month - 1
        _, last_day = calendar.monthrange(ey, em)
        e_date = date(ey, em, last_day)

        st_res = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == y))).scalar_one_or_none()
        status = st_res.status if st_res else "open"

        has_data = (await db.execute(select(Journal).where(Journal.journal_date >= s_date).where(Journal.journal_date <= e_date).limit(1))).scalar_one_or_none() is not None

        available_years.append(FiscalYear(year=y, start_date=s_date, end_date=e_date, status=status, has_data=has_data))

    return FiscalYearInfo(start_month=start_month, available_years=available_years, current_year=current_fy)


@router.post("/api/fiscal-year/add")
async def add_fiscal_year(req: AddFiscalYearRequest, db: AsyncSession = Depends(get_db)):
    info = await get_fiscal_year_info(db)
    years = [fy.year for fy in info.available_years]

    if req.direction == "forward":
        new_year = max(years) + 1
    else:
        new_year = min(years) - 1

    existing = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == new_year))).scalar_one_or_none()
    if not existing:
        db.add(ClosingStatus(year=new_year, status="open"))
        await db.commit()

    await broadcaster.publish("fiscal_year_updated")
    return {"ok": True, "year": new_year}


@router.get("/api/fiscal-year/{year}/balances", response_model=AccountBalances)
async def get_fiscal_year_balances(year: int, db: AsyncSession = Depends(get_db)):
    balances = await calculate_balances(year, db)
    return AccountBalances(year=year, balances=balances)
