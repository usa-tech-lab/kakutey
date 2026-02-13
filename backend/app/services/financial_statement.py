import calendar
from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Account, Company, Journal, JournalLine, ClosingStatus, OpeningBalance
from app.schemas.financial_statement import FinancialStatementItem, PlData, BsSection, BsData


async def calculate_hierarchical_balances(year: int, report_type: str, db: AsyncSession):
    # 1. Get all relevant accounts for the report type
    sub_acc = select(Account.entity_id, func.max(Account.revision).label("m")).group_by(Account.entity_id).subquery()
    accs = (await db.execute(select(Account).join(sub_acc, (Account.entity_id == sub_acc.c.entity_id) & (Account.revision == sub_acc.c.m)).where(Account.deleted_at == None).where(Account.report_type == report_type))).scalars().all()

    # Map for quick lookup
    acc_map = {a.entity_id: a for a in accs}

    # 2. Get fiscal year dates
    comp = (await db.execute(select(Company).where(Company.id == 1))).scalar_one_or_none()
    sm = comp.fiscal_year_start_month if comp else 1
    s_date = date(year, sm, 1)
    ey = year if sm == 1 else year + 1
    em = 12 if sm == 1 else sm - 1
    _, last_day = calendar.monthrange(ey, em)
    e_date = date(ey, em, last_day)

    # 3. Get opening balances (for BS)
    obs = {}
    if report_type == "BS":
        prev_st = (await db.execute(select(ClosingStatus).where(ClosingStatus.year == year - 1))).scalar_one_or_none()
        if prev_st and prev_st.status == "closed":
            res = await db.execute(select(OpeningBalance).where(OpeningBalance.year == year))
            for ob in res.scalars().all():
                obs[ob.account_id] = ob.balance

    # 4. Calculate raw balances for leaf accounts (non-abstract)
    leaf_balances = {}
    for acc in accs:
        if acc.is_abstract: continue

        opening = obs.get(acc.entity_id, 0)
        sub_j = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
        q = select(func.sum(JournalLine.amount)).join(Journal, (JournalLine.journal_entity_id == Journal.entity_id) & (JournalLine.journal_revision == Journal.revision)).join(sub_j, (Journal.entity_id == sub_j.c.entity_id) & (Journal.revision == sub_j.c.m)).where(Journal.deleted_at == None).where(Journal.journal_date >= s_date).where(Journal.journal_date <= e_date).where(JournalLine.account_id == acc.entity_id)

        debits = (await db.execute(q.where(JournalLine.side == "debit"))).scalar() or 0
        credits = (await db.execute(q.where(JournalLine.side == "credit"))).scalar() or 0

        if acc.category in ["asset", "expense"]:
            val = opening + debits - credits
        else:
            val = opening + credits - debits

        if val != 0:
            leaf_balances[acc.entity_id] = val

    # 5. Roll up balances to parents
    final_balances = {}
    for eid, amt in leaf_balances.items():
        curr_eid = eid
        while curr_eid in acc_map:
            final_balances[curr_eid] = final_balances.get(curr_eid, 0) + amt
            curr_eid = acc_map[curr_eid].parent_entity_id
            if curr_eid is None: break

    return acc_map, final_balances


def _build_children_map(acc_map):
    """親子マップ構築。BS/PL 共通。"""
    children_map = {}
    for acc in acc_map.values():
        if acc.parent_entity_id is not None:
            children_map.setdefault(acc.parent_entity_id, []).append(acc)
    for k in children_map:
        children_map[k].sort(key=lambda a: a.entity_id)
    return children_map


def _build_section_items(acc_map, balances, children_map, root_eid):
    """DFS でセクション内アイテム構築（セクションルート自身はスキップ）。BS/PL 共通。"""
    items = []
    def dfs(eid, depth):
        acc = acc_map.get(eid)
        if not acc: return
        val = balances.get(eid, 0)
        if val == 0: return
        if eid != root_eid:
            items.append(FinancialStatementItem(
                account_id=acc.entity_id,
                account_name=acc.name,
                amount=val,
                standard_code=acc.standard_code,
                parent_entity_id=acc.parent_entity_id,
                is_abstract=bool(acc.is_abstract),
                relative_depth=depth,
                is_total=False,
            ))
        for child in children_map.get(eid, []):
            dfs(child.entity_id, depth + 1 if eid != root_eid else depth)
    dfs(root_eid, 0)
    return items


async def get_pl_data(year: int, db: AsyncSession) -> PlData:
    acc_map, balances = await calculate_hierarchical_balances(year, "PL", db)
    children_map = _build_children_map(acc_map)

    # PL ルート（parent_entity_id が None の唯一のノード）
    pl_root_eid = next((eid for eid, acc in acc_map.items() if acc.parent_entity_id is None), None)
    if pl_root_eid is None:
        return PlData(year=year, items=[], net_income=0)

    # セクションノード（10D/10E/10F）を探索
    # ユニットテスト: ルート直下 / e-tax: ルートの孫（depth=2）
    direct_children = children_map.get(pl_root_eid, [])
    if any((c.standard_code or "")[:3] in ("10D", "10E") for c in direct_children):
        depth2 = direct_children
    else:
        depth2 = []
        for c in direct_children:
            depth2.extend(children_map.get(c.entity_id, []))

    items: list[FinancialStatementItem] = []
    running = 0
    net_income = 0
    has_data_since_last_subtotal = False

    for node in depth2:
        sc = node.standard_code or ""
        bal = balances.get(node.entity_id, 0)

        if sc.startswith("10D") or sc.startswith("10E"):
            # 収益/費用セクション — 中間集計項目を含む全アイテム
            section_items = _build_section_items(acc_map, balances, children_map, node.entity_id)
            if not section_items:
                continue

            has_data_since_last_subtotal = True

            # セクションヘッダー
            items.append(FinancialStatementItem(
                account_id=node.entity_id,
                account_name=node.name,
                amount=bal,
                standard_code=sc,
                is_abstract=True, relative_depth=0,
            ))
            # セクション内アイテム
            for item in section_items:
                items.append(item)

            # ランニング更新
            if sc.startswith("10D"):
                running += bal
            else:
                running -= bal

        elif sc.startswith("10F000"):
            # 計算小計 — 直前にデータがある場合のみ表示
            if has_data_since_last_subtotal:
                items.append(FinancialStatementItem(
                    account_id=node.entity_id,
                    account_name=node.name,
                    amount=running,
                    standard_code=sc,
                    is_total=True, relative_depth=0,
                ))
                has_data_since_last_subtotal = False

            # 10F000160 = 当期純利益
            if sc == "10F000160":
                net_income = running

        elif sc.startswith("10F1"):
            # 調整項目（法人税等など）
            if bal != 0:
                has_data_since_last_subtotal = True
                items.append(FinancialStatementItem(
                    account_id=node.entity_id,
                    account_name=node.name,
                    amount=bal,
                    standard_code=sc,
                    is_abstract=bool(node.is_abstract),
                    relative_depth=0,
                ))
                running -= bal

    # 10F000160 がなかった場合（テスト用簡易ツリー等）
    if net_income == 0 and running != 0:
        net_income = running

    # 当期純利益行が未出力ならフォールバック追加
    if net_income != 0 and not any(
        getattr(i, 'standard_code', None) == "10F000160" for i in items
    ):
        items.append(FinancialStatementItem(
            account_id=None,
            account_name="当期純利益",
            amount=net_income,
            is_total=True, relative_depth=0,
        ))

    return PlData(year=year, items=items, net_income=net_income)


async def get_bs_data(year: int, db: AsyncSession) -> BsData:
    acc_map, balances = await calculate_hierarchical_balances(year, "BS", db)

    pl_res = await get_pl_data(year, db)
    net_income = pl_res.net_income

    # トップレベル科目を name で特定
    name_to_eid = {}
    for eid, acc in acc_map.items():
        if acc.name in ("資産の部", "負債の部", "純資産の部", "負債純資産"):
            name_to_eid[acc.name] = eid

    children_map = _build_children_map(acc_map)

    asset_eid = name_to_eid.get("資産の部")
    liability_eid = name_to_eid.get("負債の部")
    equity_eid = name_to_eid.get("純資産の部")
    liab_equity_eid = name_to_eid.get("負債純資産")

    # 資産の部
    asset_items = _build_section_items(acc_map, balances, children_map, asset_eid) if asset_eid else []
    total_assets = balances.get(asset_eid, 0)
    asset_items.append(FinancialStatementItem(
        account_id=asset_eid, account_name="資産の部",
        amount=total_assets, is_abstract=True, is_total=True, relative_depth=0,
    ))

    # 負債の部
    liability_items = _build_section_items(acc_map, balances, children_map, liability_eid) if liability_eid else []
    total_liabilities = balances.get(liability_eid, 0)
    liability_items.append(FinancialStatementItem(
        account_id=liability_eid, account_name="負債の部",
        amount=total_liabilities, is_abstract=True, is_total=True, relative_depth=0,
    ))

    # 純資産の部（当期純利益をPLから追加）
    equity_items = _build_section_items(acc_map, balances, children_map, equity_eid) if equity_eid else []
    base_equity = balances.get(equity_eid, 0)
    total_equity = base_equity + net_income
    equity_items.append(FinancialStatementItem(
        account_id=-1, account_name="当期純利益",
        amount=net_income, is_total=False, relative_depth=0,
    ))
    equity_items.append(FinancialStatementItem(
        account_id=equity_eid, account_name="純資産の部",
        amount=total_equity, is_abstract=True, is_total=True, relative_depth=0,
    ))

    # 負債純資産（負債の部 + 純資産の部 + 当期純利益）
    total_liab_equity = total_liabilities + total_equity
    liab_equity_items = [FinancialStatementItem(
        account_id=liab_equity_eid, account_name="負債純資産",
        amount=total_liab_equity, is_abstract=True, is_total=True, relative_depth=0,
    )]

    sections = [
        BsSection(category="資産の部", items=asset_items),
        BsSection(category="負債の部", items=liability_items),
        BsSection(category="純資産の部", items=equity_items),
        BsSection(category="負債純資産の部", items=liab_equity_items),
    ]
    is_balanced = (total_assets == total_liab_equity)

    return BsData(year=year, sections=sections, net_income=net_income, is_balanced=is_balanced)
