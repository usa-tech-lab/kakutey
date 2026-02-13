"""
統合テスト: 5つの会計シナリオ

各シナリオは DB初期化 → 仕訳登録 → チェック(PL/BS) → 決算 → チェック(繰越残高) のフローに従う。
"""
import pytest
from datetime import date

from tests.integration.conftest import ApiHelper


@pytest.mark.asyncio
async def test_scenario_freelancer(helper: ApiHelper):
    """
    シナリオ1: フリーランス（サービス業）

    期首 → 売上 → 経費 → PL/BS確認 → 決算 → 翌期繰越確認
    """
    year = 2026

    # --- 仕訳登録 ---
    await helper.add_journal(date(year, 1, 1), "期首（元入金）", [
        {"side": "debit", "account": "現金", "amount": 1_000_000},
        {"side": "credit", "account": "元入金", "amount": 1_000_000},
    ])
    await helper.add_journal(date(year, 2, 1), "売上（サービス）", [
        {"side": "debit", "account": "普通預金", "amount": 300_000},
        {"side": "credit", "account": "商品売上高", "amount": 300_000},
    ])
    await helper.add_journal(date(year, 3, 1), "消耗品購入", [
        {"side": "debit", "account": "消耗品費", "amount": 10_000},
        {"side": "credit", "account": "現金", "amount": 10_000},
    ])

    # --- チェック（決算前） ---
    await helper.verify_pl_net_income(year, 290_000)
    await helper.verify_bs_balanced(year)

    # --- 決算 ---
    await helper.execute_closing(year)

    # --- チェック（決算後：翌期開始残高） ---
    await helper.verify_opening_balances(year + 1, {
        "現金": 990_000,
        "普通預金": 300_000,
    })


@pytest.mark.asyncio
async def test_scenario_retail(helper: ApiHelper):
    """
    シナリオ2: 小売業（在庫管理）

    期首 → 仕入 → 売上 → 期末棚卸 → PL/BS確認 → 決算 → 翌期繰越確認
    """
    year = 2026

    # --- 仕訳登録 ---
    await helper.add_journal(date(year, 1, 1), "期首（元入金）", [
        {"side": "debit", "account": "現金", "amount": 2_000_000},
        {"side": "credit", "account": "元入金", "amount": 2_000_000},
    ])
    await helper.add_journal(date(year, 2, 1), "商品仕入", [
        {"side": "debit", "account": "当期商品仕入高", "amount": 1_000_000},
        {"side": "credit", "account": "現金", "amount": 1_000_000},
    ])
    await helper.add_journal(date(year, 3, 1), "商品売上", [
        {"side": "debit", "account": "現金", "amount": 1_500_000},
        {"side": "credit", "account": "商品売上高", "amount": 1_500_000},
    ])
    await helper.add_journal(date(year, 12, 31), "期末棚卸", [
        {"side": "debit", "account": "商品及び製品", "amount": 200_000},
        {"side": "credit", "account": "商品期末たな卸高", "amount": 200_000},
    ])

    # --- チェック（決算前） ---
    await helper.verify_pl_net_income(year, 700_000)
    await helper.verify_bs_balanced(year)

    # --- 決算 ---
    await helper.execute_closing(year)

    # --- チェック（決算後：翌期開始残高） ---
    await helper.verify_opening_balances(year + 1, {
        "現金": 2_500_000,
        "商品及び製品": 200_000,
    })


@pytest.mark.asyncio
async def test_scenario_fixed_assets(helper: ApiHelper):
    """
    シナリオ3: 固定資産（減価償却）

    期首 → PC購入 → 固定資産登録 → 手動減価償却仕訳 → 決算 → 確認 → 決算取消 → 確認
    """
    year = 2026

    # --- 仕訳登録 ---
    await helper.add_journal(date(year, 1, 1), "期首（元入金）", [
        {"side": "debit", "account": "現金", "amount": 5_000_000},
        {"side": "credit", "account": "元入金", "amount": 5_000_000},
    ])
    pc_eid = await helper.add_journal(date(year, 7, 1), "PC購入", [
        {"side": "debit", "account": "工具、器具及び備品（純額）", "amount": 240_000},
        {"side": "credit", "account": "現金", "amount": 240_000},
    ])

    # --- 固定資産登録 ---
    asset = await helper.create_fixed_asset(
        name="PC",
        acquisition_date=date(year, 7, 1),
        acquisition_cost=240_000,
        useful_life=4,
        depreciation_method="straight_line",
        purchase_journal_entity_id=pc_eid,
    )

    # --- 手動で減価償却仕訳を登録 ---
    # 240,000 / 4年 = 60,000/年 → 7月取得で半年分 = 30,000
    dep_eid = await helper.add_journal(date(year, 12, 31), "減価償却費（PC）", [
        {"side": "debit", "account": "減価償却費", "amount": 30_000},
        {"side": "credit", "account": "減価償却累計額", "amount": 30_000},
    ])

    # --- 償却仕訳を固定資産に紐づけ ---
    await helper.link_depreciation_journal(asset["entity_id"], dep_eid)

    # --- 紐づけ確認 ---
    assets = await helper.get_fixed_assets()
    pc_asset = next(a for a in assets if a["name"] == "PC")
    assert len(pc_asset["depreciation_journals"]) == 1
    assert pc_asset["depreciation_journals"][0]["journal_entity_id"] == dep_eid

    # --- 決算 ---
    await helper.execute_closing(year)

    # --- チェック（決算後） ---
    await helper.verify_pl_net_income(year, -30_000)
    await helper.verify_bs_balanced(year)

    # --- 決算取消 ---
    await helper.reopen_closing(year)

    # --- チェック（取消後：手動仕訳は残る） ---
    await helper.verify_pl_net_income(year, -30_000)
    await helper.verify_bs_balanced(year)


@pytest.mark.asyncio
async def test_scenario_multi_year(helper: ApiHelper):
    """
    シナリオ4: 複数年度決算

    1年目仕訳 → 1年目決算 → 2年目開始残高確認 → 2年目仕訳 → 2年目決算 → 3年目開始残高確認
    """
    year1, year2, year3 = 2026, 2027, 2028

    # --- 1年目 ---
    await helper.add_journal(date(year1, 1, 1), "1年目期首", [
        {"side": "debit", "account": "現金", "amount": 1_000_000},
        {"side": "credit", "account": "元入金", "amount": 1_000_000},
    ])
    await helper.add_journal(date(year1, 6, 1), "1年目売上", [
        {"side": "debit", "account": "現金", "amount": 500_000},
        {"side": "credit", "account": "商品売上高", "amount": 500_000},
    ])

    await helper.verify_pl_net_income(year1, 500_000)
    await helper.verify_bs_balanced(year1)
    await helper.execute_closing(year1)

    # --- 1年目決算後：2年目開始残高確認 ---
    # 元入金: 1,000,000（元入金） + 500,000（当期純利益繰入） = 1,500,000
    await helper.verify_opening_balances(year2, {"元入金": 1_500_000})

    # --- 2年目 ---
    await helper.add_journal(date(year2, 5, 1), "2年目売上", [
        {"side": "debit", "account": "現金", "amount": 400_000},
        {"side": "credit", "account": "商品売上高", "amount": 400_000},
    ])

    await helper.verify_bs_balanced(year2)
    await helper.execute_closing(year2)

    # --- 2年目決算後：3年目開始残高確認 ---
    # 現金: 1,000,000 + 500,000 + 400,000 = 1,900,000
    await helper.verify_opening_balances(year3, {"現金": 1_900_000})


@pytest.mark.asyncio
async def test_scenario_journal_corrections(helper: ApiHelper):
    """
    シナリオ5: 仕訳修正・削除と決算

    期首 → 経費仕訳（誤り） → 修正 → 経費仕訳（取消予定） → 削除 → 売上 → PL/BS確認 → 決算 → 翌期繰越確認
    """
    year = 2026

    # --- 期首 ---
    await helper.add_journal(date(year, 1, 1), "期首（元入金）", [
        {"side": "debit", "account": "現金", "amount": 1_000_000},
        {"side": "credit", "account": "元入金", "amount": 1_000_000},
    ])

    # --- 経費仕訳（誤った金額） ---
    wrong_eid = await helper.add_journal(date(year, 2, 1), "消耗品（誤り）", [
        {"side": "debit", "account": "消耗品費", "amount": 50_000},
        {"side": "credit", "account": "現金", "amount": 50_000},
    ])

    # --- 仕訳修正（正しい金額に更新） ---
    await helper.update_journal(
        wrong_eid,
        date(year, 2, 1),
        "消耗品（修正後）",
        [
            {"side": "debit", "account": "消耗品費", "amount": 30_000},
            {"side": "credit", "account": "現金", "amount": 30_000},
        ],
        expected_revision=1,
    )

    # --- 経費仕訳（後で取り消す） ---
    cancel_eid = await helper.add_journal(date(year, 3, 1), "旅費（取消予定）", [
        {"side": "debit", "account": "旅費及び交通費", "amount": 20_000},
        {"side": "credit", "account": "現金", "amount": 20_000},
    ])

    # --- 仕訳削除 ---
    await helper.delete_journal(cancel_eid)

    # --- 売上仕訳 ---
    await helper.add_journal(date(year, 4, 1), "売上", [
        {"side": "debit", "account": "普通預金", "amount": 500_000},
        {"side": "credit", "account": "商品売上高", "amount": 500_000},
    ])

    # --- チェック（決算前） ---
    # net_income = 500,000（売上） - 30,000（消耗品） = 470,000
    await helper.verify_pl_net_income(year, 470_000)
    await helper.verify_bs_balanced(year)

    # --- 決算 ---
    await helper.execute_closing(year)

    # --- チェック（決算後：翌期開始残高） ---
    # 現金: 1,000,000 - 30,000 = 970,000
    # 普通預金: 500,000
    await helper.verify_opening_balances(year + 1, {
        "現金": 970_000,
        "普通預金": 500_000,
    })
