from fastapi import APIRouter
from app.api.endpoints import (
    fiscal_year, financial_statements, closing, accounts,
    company, journals, ledgers, evidence, fixed_assets, export, events, drafts
)

api_router = APIRouter()
api_router.include_router(fiscal_year.router)
api_router.include_router(financial_statements.router)
api_router.include_router(closing.router)
api_router.include_router(accounts.router)
api_router.include_router(company.router)
api_router.include_router(journals.router)
api_router.include_router(ledgers.router)
api_router.include_router(evidence.router)
api_router.include_router(fixed_assets.router)
api_router.include_router(export.router)
api_router.include_router(events.router)
api_router.include_router(drafts.router)
