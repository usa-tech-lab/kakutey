from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Company, FixedAsset
from app.schemas.fixed_asset import DepreciationResult


async def get_assets_list(db: AsyncSession):
    sub = select(FixedAsset.entity_id, func.max(FixedAsset.revision).label("m")).group_by(FixedAsset.entity_id).subquery()
    return (await db.execute(select(FixedAsset).join(sub, (FixedAsset.entity_id == sub.c.entity_id) & (FixedAsset.revision == sub.c.m)).where(FixedAsset.deleted_at == None))).scalars().all()


async def calculate_depreciation(eid: int, target_year: int, db: AsyncSession) -> DepreciationResult:
    from fastapi import HTTPException
    a = (await db.execute(select(FixedAsset).where(FixedAsset.entity_id == eid).order_by(FixedAsset.revision.desc()).limit(1))).scalar_one_or_none()
    if not a: raise HTTPException(status_code=404, detail="Asset not found")

    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    sm = comp.fiscal_year_start_month if comp else 1

    def get_fy(d: date, start_mon: int):
        if d.month < start_mon: return d.year - 1
        return d.year

    acq_fy = get_fy(a.acquisition_date, sm)

    if target_year < acq_fy:
        return DepreciationResult(fixed_asset_id=eid, target_year=target_year, depreciation_expense=0, accumulated_depreciation=0, book_value=a.acquisition_cost)

    mh_acq = (acq_fy + 1 - a.acquisition_date.year) * 12 + (sm - a.acquisition_date.month)
    mh_acq = max(1, min(12, mh_acq))

    cost = a.acquisition_cost
    life = a.useful_life

    exp = 0
    total_acc = 0

    if a.depreciation_method == "straight_line":
        ann = cost // life
        y_exp = 0
        for y in range(target_year - acq_fy + 1):
            if y == 0:
                y_exp = ann * mh_acq // 12
            elif y < life:
                y_exp = ann
            elif y == life:
                y_exp = ann * (12 - mh_acq) // 12
            else:
                y_exp = 0

            if total_acc + y_exp > cost:
                y_exp = cost - total_acc
            total_acc += y_exp
        exp = y_exp
    else:  # declining_balance
        rate = 2.0 / life
        cur_val = cost
        y_exp = 0
        for y in range(target_year - acq_fy + 1):
            if y == 0:
                y_exp = int(cur_val * rate * mh_acq / 12)
            else:
                y_exp = int(cur_val * rate)

            if total_acc + y_exp > cost:
                y_exp = cost - total_acc

            total_acc += y_exp
            cur_val = cost - total_acc
        exp = y_exp

    return DepreciationResult(fixed_asset_id=eid, target_year=target_year, depreciation_expense=exp, accumulated_depreciation=total_acc, book_value=cost - total_acc)
