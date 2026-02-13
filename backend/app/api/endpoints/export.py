import os
from pathlib import Path
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.deps import get_db
from app.core.database import AsyncSessionLocal
from app.schemas.export import ExportRequest

router = APIRouter()


@router.post("/api/export/execute")
async def execute_export(req: ExportRequest, db: AsyncSession = Depends(get_db)):
    from app.services.export_manager import ExportManager
    downloads_path = Path.home() / "Downloads"
    if downloads_path.exists():
        output_base_dir = str(downloads_path)
    else:
        output_base_dir = os.path.join(os.getcwd(), "exports")

    os.makedirs(output_base_dir, exist_ok=True)

    manager = ExportManager(output_base_dir, session_factory=AsyncSessionLocal)
    export_path = await manager.run_export(target_years=req.target_years)

    return {"ok": True, "path": export_path}
