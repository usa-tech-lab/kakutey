import openpyxl
from sqlalchemy.ext.asyncio import AsyncSession
from models import Account
from sqlalchemy import select
from typing import List, Dict, Optional

# Additional granular accounts to inject under specific e-tax summary accounts
# (Parent Search Name, List of (Code, Name))
INJECT_ACCOUNTS = {
    "現金及び預金": [
        ("111", "現金"),
        ("113", "普通預金"),
        ("114", "当座預金"),
        ("118", "定期預金"),
    ],
    # Equity (BS) - Mandatory for sole proprietors
    "純資産": [
        ("311", "元入金"),
        ("313", "事業主借"),
        ("314", "事業主貸"),
    ],
    # Expenses (PL) - 異名のみ注入（同名単一子は e-tax ノード自体を leaf として使用）
    "旅費交通費及び通信費": [("821", "旅費交通費")],
    "給料及び手当": [("812", "給料手当")],
}

def map_category(report_type, etax_category, balance, name=None):
    if report_type == "BS":
        if name in ["元入金", "事業主借", "事業主貸"]: return "equity"
        if not etax_category: return "asset"
        if "純資産" in etax_category or "資本" in etax_category:
            return "equity"
        if "資産" in etax_category: return "asset"
        if "負債" in etax_category: return "liability"
        if balance == "debit": return "asset"
        if balance == "credit": return "liability"
    else: # PL
        if name in ["売上高"]: return "revenue"
        if not etax_category: return "revenue"
        if etax_category in ["売上高", "営業外収益", "特別利益", "雑収入"]:
            return "revenue"
        if etax_category in ["売上原価", "販売費及び一般管理費", "営業外費用", "特別損失", "経費"]:
            return "expense"
        if balance == "credit": return "revenue"
        if balance == "debit": return "expense"
    return "asset" # Default

async def seed_etax_accounts(session: AsyncSession, bs_path: str, pl_path: str):
    all_accounts_data = []
    
    # BS
    wb_bs = openpyxl.load_workbook(bs_path, data_only=True)
    all_accounts_data.extend(await collect_sheet_data(wb_bs.active, "BS"))

    # PL
    wb_pl = openpyxl.load_workbook(pl_path, data_only=True)
    all_accounts_data.extend(await collect_sheet_data(wb_pl.active, "PL"))

    # BS後処理: 負債純資産を負債の部・純資産の部の親に再構成
    liab_equity_eid = None
    for acc in all_accounts_data:
        if acc['report_type'] == 'BS' and acc['name'] == '負債純資産':
            liab_equity_eid = acc['entity_id']
            acc['is_abstract'] = 1
            break
    if liab_equity_eid:
        for acc in all_accounts_data:
            if acc['report_type'] == 'BS' and acc['name'] in ('負債の部', '純資産の部'):
                acc['parent_entity_id'] = liab_equity_eid

    # Determine children count to set is_abstract correctly
    child_counts = {}
    for acc in all_accounts_data:
        parent_eid = acc.get('parent_entity_id')
        if parent_eid:
            child_counts[parent_eid] = child_counts.get(parent_eid, 0) + 1

    # Insert accounts
    for data in all_accounts_data:
        eid = data['entity_id']
        is_abstract = 1 if (data['is_abstract'] == 1 or child_counts.get(eid, 0) > 0) else 0
        
        account = Account(
            entity_id=eid,
            revision=1,
            code=data['code'],
            name=data['name'],
            category=data['category'],
            standard_code=data['standard_code'],
            report_type=data['report_type'],
            report_category=data['report_category'],
            report_item_name=data['report_item_name'],
            parent_entity_id=data['parent_entity_id'],
            is_abstract=is_abstract,
            is_system=1
        )
        session.add(account)
    
    await session.commit()

async def collect_sheet_data(sheet, report_type) -> List[Dict]:
    accounts_data = []
    stack = []
    start_eid = 10000 + (0 if report_type == "BS" else 5000)
    
    for i, row in enumerate(sheet.iter_rows(values_only=True)):
        if i < 2: continue
        industry = row[0]
        if industry != "一般商工業" and row[2] not in ["貸借対照表", "損益計算書"]: continue
        
        name = row[2]
        if not name or name == "-": continue

        depth = row[15]
        if depth is None: continue
        try: depth = int(depth)
        except ValueError: continue
            
        excel_abstract = str(row[14]).lower() == "true"
        code = row[19]
        if code == "-": code = None
        
        while stack and stack[-1][0] >= depth:
            stack.pop()
        
        parent_eid = stack[-1][1] if stack else None
        current_eid = start_eid + len(accounts_data)
        
        balance = row[13]
        etax_category = row[18]
        etax_name = row[20]
        category = map_category(report_type, etax_category, balance, name)
        
        accounts_data.append({
            'entity_id': current_eid,
            'name': name,
            'code': code or f"SYS_{current_eid}",
            'category': category,
            'standard_code': code,
            'report_type': report_type,
            'report_category': etax_category,
            'report_item_name': etax_name or name,
            'parent_entity_id': parent_eid,
            'is_abstract': 1 if excel_abstract else 0,
            'depth': depth
        })
        
        # Inject granular children if this is a match
        if name in INJECT_ACCOUNTS:
            # PL: 10E2xx系（販管費直下）のみ注入し重複防止
            # BS (code="10A","10B","10C") には影響なし
            if report_type == "PL" and (not code or not code.startswith("10E2")):
                pass
            else:
                for sub_code, sub_name in INJECT_ACCOUNTS[name]:
                    sub_eid = start_eid + 10000 + len(accounts_data) # Use a large offset for injected items
                    sub_category = map_category(report_type, etax_category, balance, sub_name)
                    accounts_data.append({
                        'entity_id': sub_eid,
                        'name': sub_name,
                        'code': sub_code,
                        'category': sub_category,
                        'standard_code': sub_code,
                        'report_type': report_type,
                        'report_category': etax_category,
                        'report_item_name': sub_name,
                        'parent_entity_id': current_eid,
                        'is_abstract': 0,
                        'depth': depth + 1
                    })

        stack.append((depth, current_eid))
        
    return accounts_data

if __name__ == "__main__":
    import asyncio
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.orm import sessionmaker
    from models import Base
    
    async def main():
        engine = create_async_engine("sqlite+aiosqlite:///./kakutey.db")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            from config import get_resource_path
            bs_path = get_resource_path("data/BScode10_2019.xlsx")
            pl_path = get_resource_path("data/PLcode10_2019.xlsx")
            await seed_etax_accounts(session, bs_path, pl_path)
    
    asyncio.run(main())
