import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from config import DATABASE_PATH
from app.core.init_db import init_db as run_init_db
from app.api.router import api_router
from app.core.database import AsyncSessionLocal

# Backward-compatible re-exports used by tests and external scripts
from app.core.deps import get_db  # noqa: F401
from app.services.fiscal_year import calculate_balances  # noqa: F401
from app.services.financial_statement import calculate_hierarchical_balances, get_pl_data, get_bs_data  # noqa: F401
from app.services.fixed_asset import get_assets_list, calculate_depreciation  # noqa: F401

# Aliases matching the original function names
get_pl = get_pl_data  # noqa: F841
get_bs = get_bs_data  # noqa: F841
get_assets = get_assets_list  # noqa: F841
get_dep = calculate_depreciation  # noqa: F841


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"Database path: {DATABASE_PATH}")
    from config import UPLOAD_DIR
    print(f"Upload directory: {UPLOAD_DIR}")
    if not os.path.exists(DATABASE_PATH):
        print(f"Database not found at {DATABASE_PATH}. Initializing...")
        try:
            await run_init_db()
            print("Database initialization successful.")
        except Exception as e:
            print(f"Database initialization failed: {e}")
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/")
async def read_main():
    return {"message": "Hello World"}
