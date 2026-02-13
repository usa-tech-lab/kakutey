
import asyncio
import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from models import Base
from app.core.seed_etax import seed_etax_accounts
from config import DATABASE_URL, DATABASE_PATH, get_resource_path

async def init_db(force=False):
    engine = create_async_engine(DATABASE_URL)
    
    # 既存のデータベースファイルを削除してクリーンアップ（強制フラグがある場合のみ）
    if force and os.path.exists(DATABASE_PATH):
        os.remove(DATABASE_PATH)
        print(f"Deleted existing database: {DATABASE_PATH}")

    async with engine.begin() as conn:
        # スキーマに基づいてテーブルを作成
        await conn.run_sync(Base.metadata.create_all)
        print("Created all tables.")

    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with AsyncSessionLocal() as session:
        print("Seeding e-tax accounts...")
        # get_resource_path handles the difference between dev (../docs) and prod (docs)
        bs_path = get_resource_path("data/BScode10_2019.xlsx")
        pl_path = get_resource_path("data/PLcode10_2019.xlsx")
        
        print(f"Using Excel files from:\n  BS: {bs_path}\n  PL: {pl_path}")
        
        if not os.path.exists(bs_path) or not os.path.exists(pl_path):
            raise FileNotFoundError(f"Required Excel files not found. BS: {bs_path}, PL: {pl_path}")

        await seed_etax_accounts(session, bs_path, pl_path)
        print("Seeding completed.")

    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(init_db(force=True))
