import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base, ClosingStatus
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        from models import Account
        session.add_all([
            Account(entity_id=1, revision=1, code="100", name="現金", category="asset", is_abstract=0),
            Account(entity_id=2, revision=1, code="110", name="普通預金", category="asset", is_abstract=0),
            Account(entity_id=3, revision=1, code="400", name="売上高", category="revenue", is_abstract=0),
            Account(entity_id=4, revision=1, code="500", name="消耗品費", category="expense", is_abstract=0),
        ])
        await session.commit()
        yield session
    await engine.dispose()

@pytest.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# --- CRUD Tests ---

@pytest.mark.asyncio
async def test_create_draft_empty(client):
    res = await client.post("/api/drafts", json={"title": "テスト下書き"})
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "テスト下書き"
    assert data["entries"] == []
    assert data["id"] > 0

@pytest.mark.asyncio
async def test_create_draft_with_entries(client):
    res = await client.post("/api/drafts", json={
        "title": "月末仕訳",
        "description": "1月分",
        "entries": [
            {
                "journal_date": "2026-01-25",
                "description": "売上",
                "sort_order": 0,
                "lines": [
                    {"side": "debit", "account_id": 1, "amount": 1000},
                    {"side": "credit", "account_id": 3, "amount": 1000}
                ],
                "evidence_ids": []
            },
            {
                "journal_date": "2026-01-26",
                "description": "消耗品購入",
                "sort_order": 1,
                "lines": [
                    {"side": "debit", "account_id": 4, "amount": 500},
                    {"side": "credit", "account_id": 1, "amount": 500}
                ],
                "evidence_ids": []
            }
        ]
    })
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "月末仕訳"
    assert len(data["entries"]) == 2
    assert data["entries"][0]["lines"][0]["amount"] == 1000

@pytest.mark.asyncio
async def test_get_drafts_list(client):
    await client.post("/api/drafts", json={"title": "下書き1"})
    await client.post("/api/drafts", json={"title": "下書き2"})
    res = await client.get("/api/drafts")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 2

@pytest.mark.asyncio
async def test_get_draft_detail(client):
    create_res = await client.post("/api/drafts", json={
        "title": "詳細テスト",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
        }]
    })
    draft_id = create_res.json()["id"]
    res = await client.get(f"/api/drafts/{draft_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "詳細テスト"
    assert len(data["entries"]) == 1
    assert data["entries"][0]["is_balanced"] is True

@pytest.mark.asyncio
async def test_update_draft(client):
    create_res = await client.post("/api/drafts", json={
        "title": "更新前",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
        }]
    })
    draft_id = create_res.json()["id"]
    res = await client.put(f"/api/drafts/{draft_id}", json={
        "title": "更新後",
        "entries": [
            {
                "journal_date": "2026-01-26",
                "lines": [{"side": "debit", "account_id": 1, "amount": 200}, {"side": "credit", "account_id": 2, "amount": 200}]
            },
            {
                "journal_date": "2026-01-27",
                "lines": [{"side": "debit", "account_id": 3, "amount": 300}, {"side": "credit", "account_id": 4, "amount": 300}]
            }
        ]
    })
    assert res.status_code == 200
    data = res.json()
    assert data["title"] == "更新後"
    assert len(data["entries"]) == 2

@pytest.mark.asyncio
async def test_delete_draft(client):
    create_res = await client.post("/api/drafts", json={"title": "削除テスト"})
    draft_id = create_res.json()["id"]
    res = await client.delete(f"/api/drafts/{draft_id}")
    assert res.status_code == 200
    # 一覧に表示されないことを確認
    list_res = await client.get("/api/drafts")
    assert len(list_res.json()) == 0

@pytest.mark.asyncio
async def test_create_draft_invalid_account(client):
    """存在しない勘定科目IDで下書き作成 → 400エラー"""
    res = await client.post("/api/drafts", json={
        "title": "不正科目テスト",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [
                {"side": "debit", "account_id": 99999, "amount": 100},
                {"side": "credit", "account_id": 1, "amount": 100}
            ]
        }]
    })
    assert res.status_code == 400
    assert "見つかりません" in res.json()["detail"]

@pytest.mark.asyncio
async def test_update_draft_abstract_account(client, db_session):
    """集計用科目IDで下書き更新 → 400エラー"""
    from models import Account
    db_session.add(Account(entity_id=10, revision=1, code="999", name="集計用", category="asset", is_abstract=1))
    await db_session.commit()
    create_res = await client.post("/api/drafts", json={"title": "更新バリデーション"})
    draft_id = create_res.json()["id"]
    res = await client.put(f"/api/drafts/{draft_id}", json={
        "title": "更新バリデーション",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [
                {"side": "debit", "account_id": 10, "amount": 100},
                {"side": "credit", "account_id": 1, "amount": 100}
            ]
        }]
    })
    assert res.status_code == 400
    assert "集計用科目" in res.json()["detail"]

@pytest.mark.asyncio
async def test_draft_unbalanced_save(client):
    """下書き保存時は貸借不一致でもOK"""
    res = await client.post("/api/drafts", json={
        "title": "未バランス",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [
                {"side": "debit", "account_id": 1, "amount": 1000},
                {"side": "credit", "account_id": 2, "amount": 500}
            ]
        }]
    })
    assert res.status_code == 200
    data = res.json()
    assert data["entries"][0]["is_balanced"] is False


# --- Confirm Tests ---

@pytest.mark.asyncio
async def test_confirm_draft_success(client):
    create_res = await client.post("/api/drafts", json={
        "title": "確定テスト",
        "entries": [
            {
                "journal_date": "2026-01-25",
                "sort_order": 0,
                "lines": [{"side": "debit", "account_id": 1, "amount": 1000}, {"side": "credit", "account_id": 2, "amount": 1000}]
            },
            {
                "journal_date": "2026-01-26",
                "sort_order": 1,
                "lines": [{"side": "debit", "account_id": 3, "amount": 500}, {"side": "credit", "account_id": 4, "amount": 500}]
            }
        ]
    })
    draft_id = create_res.json()["id"]
    res = await client.post(f"/api/drafts/{draft_id}/confirm")
    assert res.status_code == 200
    data = res.json()
    assert data["confirmed_count"] == 2
    assert len(data["journal_entity_ids"]) == 2

    # 仕訳として登録されたことを確認
    journals_res = await client.get("/api/journals")
    assert len(journals_res.json()) == 2

@pytest.mark.asyncio
async def test_confirm_draft_deletes_draft(client):
    create_res = await client.post("/api/drafts", json={
        "title": "削除確認",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
        }]
    })
    draft_id = create_res.json()["id"]
    await client.post(f"/api/drafts/{draft_id}/confirm")
    # 下書きが削除されたことを確認
    res = await client.get(f"/api/drafts/{draft_id}")
    assert res.status_code == 404

@pytest.mark.asyncio
async def test_confirm_draft_imbalance_fails(client):
    create_res = await client.post("/api/drafts", json={
        "title": "不一致テスト",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [
                {"side": "debit", "account_id": 1, "amount": 1000},
                {"side": "credit", "account_id": 2, "amount": 500}
            ]
        }]
    })
    draft_id = create_res.json()["id"]
    res = await client.post(f"/api/drafts/{draft_id}/confirm")
    assert res.status_code == 400
    assert "貸借不一致" in res.json()["detail"]

@pytest.mark.asyncio
async def test_confirm_draft_empty_fails(client):
    create_res = await client.post("/api/drafts", json={"title": "空テスト"})
    draft_id = create_res.json()["id"]
    res = await client.post(f"/api/drafts/{draft_id}/confirm")
    assert res.status_code == 400
    assert "エントリがありません" in res.json()["detail"]

@pytest.mark.asyncio
async def test_confirm_draft_closed_fy(client, db_session):
    db_session.add(ClosingStatus(year=2025, status="closed"))
    await db_session.commit()
    create_res = await client.post("/api/drafts", json={
        "title": "決算済みテスト",
        "entries": [{
            "journal_date": "2025-06-15",
            "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}]
        }]
    })
    draft_id = create_res.json()["id"]
    res = await client.post(f"/api/drafts/{draft_id}/confirm")
    assert res.status_code == 400
    assert "決算済み" in res.json()["detail"]

@pytest.mark.asyncio
async def test_confirm_draft_abstract_account(client, db_session):
    from models import Account, DraftEntry, DraftEntryLine
    db_session.add(Account(entity_id=10, revision=1, code="999", name="集計用", category="asset", is_abstract=1))
    await db_session.commit()
    # エントリなしで下書き作成し、DBに直接エントリを追加（保存時バリデーションを迂回）
    create_res = await client.post("/api/drafts", json={"title": "集計用科目テスト"})
    draft_id = create_res.json()["id"]
    from datetime import date
    entry = DraftEntry(draft_id=draft_id, journal_date=date(2026, 1, 25), sort_order=0)
    db_session.add(entry)
    await db_session.flush()
    db_session.add(DraftEntryLine(draft_entry_id=entry.id, side="debit", account_id=10, amount=100))
    db_session.add(DraftEntryLine(draft_entry_id=entry.id, side="credit", account_id=1, amount=100))
    await db_session.commit()
    res = await client.post(f"/api/drafts/{draft_id}/confirm")
    assert res.status_code == 400
    assert "集計用科目" in res.json()["detail"]

@pytest.mark.asyncio
async def test_confirm_draft_evidence_carried(client):
    """証跡リンクが仕訳に引き継がれることを確認"""
    create_res = await client.post("/api/drafts", json={
        "title": "証跡テスト",
        "entries": [{
            "journal_date": "2026-01-25",
            "lines": [{"side": "debit", "account_id": 1, "amount": 100}, {"side": "credit", "account_id": 2, "amount": 100}],
            "evidence_ids": [42]
        }]
    })
    draft_id = create_res.json()["id"]
    res = await client.post(f"/api/drafts/{draft_id}/confirm")
    assert res.status_code == 200
    # 仕訳に証跡が引き継がれたことを確認
    journals_res = await client.get("/api/journals")
    journals = journals_res.json()
    assert len(journals) == 1
    assert 42 in journals[0]["evidence_ids"]
