import pytest
from httpx import AsyncClient, ASGITransport
from main import app, get_db
from models import Base
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
import io
from PIL import Image
from openpyxl import Workbook

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def db_session():
    engine = create_async_engine(DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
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

@pytest.mark.asyncio
async def test_upload_evidence(client):
    file_content = b"fake image content"
    files = {"file": ("test.jpg", file_content, "image/jpeg")}
    data = {"display_name": "領収書1"}
    response = await client.post("/api/evidence", files=files, data=data)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["display_name"] == "領収書1"
    assert res_data["file_type"] == "image/jpeg"
    assert "entity_id" in res_data

@pytest.mark.asyncio
async def test_evidence_tags(client):
    # Upload first
    files = {"file": ("test.jpg", b"content", "image/jpeg")}
    res = await client.post("/api/evidence", files=files, data={"display_name": "証跡"})
    entity_id = res.json()["entity_id"]
    
    # Add tag
    response = await client.post(f"/api/evidence/{entity_id}/tags", json={"tag_name": "重要"})
    assert response.status_code == 200
    
    # Get details
    response = await client.get(f"/api/evidence/{entity_id}")
    assert any(t["name"] == "重要" for t in response.json()["tags"])

@pytest.mark.asyncio
async def test_evidence_search(client):
    # Upload two
    await client.post("/api/evidence", files={"file": ("1.jpg", b"c", "image/jpeg")}, data={"display_name": "リンゴ"})
    res = await client.post("/api/evidence", files={"file": ("2.jpg", b"c", "image/jpeg")}, data={"display_name": "ゴリラ"})
    eid = res.json()["entity_id"]
    await client.post(f"/api/evidence/{eid}/tags", json={"tag_name": "動物"})
    
    # Search by name
    response = await client.get("/api/evidence/search?display_name=リンゴ")
    assert len(response.json()) == 1
    
    # Search by tag
    response = await client.get("/api/evidence/search?tag=動物")
    assert len(response.json()) == 1

@pytest.mark.asyncio
async def test_search_excludes_deleted(client):
    # Upload and then delete
    res = await client.post("/api/evidence", files={"file": ("del.jpg", b"c", "image/jpeg")}, data={"display_name": "消える"})
    eid = res.json()["entity_id"]
    await client.delete(f"/api/evidence/{eid}")
    
    # Search should not find it
    response = await client.get("/api/evidence/search?display_name=消える")
    assert len(response.json()) == 0

@pytest.mark.asyncio
async def test_journal_evidence_link(client):
    # 1. Prepare account
    acc_res = await client.post("/api/accounts", json={
        "code": "100", "name": "現金", "category": "asset", "is_abstract": 0
    })
    acc_id = acc_res.json()["entity_id"]
    
    # 2. Upload evidence
    ev_res = await client.post("/api/evidence", files={"file": ("e.pdf", b"pdf content", "application/pdf")}, data={"display_name": "証憑"})
    ev_id = ev_res.json()["entity_id"]
    
    # 3. Create journal with evidence link
    journal_data = {
        "date": "2026-01-01",
        "description": "テスト仕訳",
        "lines": [
            {"side": "debit", "account_id": acc_id, "amount": 1000},
            {"side": "credit", "account_id": acc_id, "amount": 1000}
        ],
        "evidence_ids": [ev_id]
    }
    j_res = await client.post("/api/journals", json=journal_data)
    assert j_res.status_code == 200
    assert ev_id in j_res.json()["evidence_ids"]
    
    # 4. Get journals and verify link
    get_res = await client.get("/api/journals")
    assert any(ev_id in j["evidence_ids"] for j in get_res.json())

@pytest.mark.asyncio
async def test_journal_evidence_preview(client):
    # 1. Prepare account
    acc_res = await client.post("/api/accounts", json={"code": "100", "name": "現金", "category": "asset", "is_abstract": 0})
    acc_id = acc_res.json()["entity_id"]
    
    # 2. Upload an image evidence
    # We need a real image for PIL to work, but for a simple PDF conversion test, 
    # we'll use a tiny 1x1 white pixel image
    img_data = io.BytesIO()
    Image.new('RGB', (1, 1), color = 'white').save(img_data, format='JPEG')
    img_data.seek(0)
    ev_res = await client.post("/api/evidence", files={"file": ("test.jpg", img_data, "image/jpeg")}, data={"display_name": "画像証跡"})
    ev_id = ev_res.json()["entity_id"]
    
    # 3. Create journal with link
    await client.post("/api/journals", json={
        "date": "2026-01-01", "description": "プレビューテスト",
        "lines": [{"side": "debit", "account_id": acc_id, "amount": 100}, {"side": "credit", "account_id": acc_id, "amount": 100}],
        "evidence_ids": [ev_id]
    })
    
    # Get the journal entity_id
    journals = (await client.get("/api/journals")).json()
    j_id = journals[0]["entity_id"]
    
    # 4. Test preview endpoint
    response = await client.get(f"/api/journals/{j_id}/evidence/preview")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert len(response.content) > 0

@pytest.mark.asyncio
async def test_evidence_thumbnail(client):
    img_data = io.BytesIO()
    Image.new('RGB', (1000, 1000), color = 'red').save(img_data, format='JPEG')
    img_data.seek(0)
    ev_res = await client.post("/api/evidence", files={"file": ("big.jpg", img_data, "image/jpeg")}, data={"display_name": "大きい画像"})
    eid = ev_res.json()["entity_id"]
    
    response = await client.get(f"/api/evidence/{eid}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    
    # Verify thumbnail size
    img = Image.open(io.BytesIO(response.content))
    assert max(img.size) <= 200

@pytest.mark.asyncio
async def test_single_evidence_preview(client):
    img_data = io.BytesIO()
    Image.new('RGB', (10, 10), color = 'blue').save(img_data, format='JPEG')
    img_data.seek(0)
    ev_res = await client.post("/api/evidence", files={"file": ("small.jpg", img_data, "image/jpeg")}, data={"display_name": "小さい画像"})
    eid = ev_res.json()["entity_id"]
    
    response = await client.get(f"/api/evidence/{eid}/preview")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"


@pytest.mark.asyncio
async def test_csv_evidence_preview(client):
    csv_content = "Name,Amount\nAlice,1000\nBob,2000".encode('utf-8')
    ev_res = await client.post("/api/evidence", files={"file": ("data.csv", csv_content, "text/csv")}, data={"display_name": "CSV証跡"})
    eid = ev_res.json()["entity_id"]
    response = await client.get(f"/api/evidence/{eid}/preview")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:5] == b'%PDF-'


@pytest.mark.asyncio
async def test_csv_evidence_thumbnail(client):
    csv_content = "A,B\n1,2\n3,4".encode('utf-8')
    ev_res = await client.post("/api/evidence", files={"file": ("data.csv", csv_content, "text/csv")}, data={"display_name": "CSVサムネイル"})
    eid = ev_res.json()["entity_id"]
    response = await client.get(f"/api/evidence/{eid}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


@pytest.mark.asyncio
async def test_xlsx_evidence_preview(client):
    wb = Workbook(); ws = wb.active; ws.append(["勘定科目", "金額"]); ws.append(["現金", 10000])
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    ev_res = await client.post("/api/evidence", files={"file": ("data.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, data={"display_name": "Excel証跡"})
    eid = ev_res.json()["entity_id"]
    response = await client.get(f"/api/evidence/{eid}/preview")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:5] == b'%PDF-'


@pytest.mark.asyncio
async def test_xlsx_evidence_thumbnail(client):
    wb = Workbook(); ws = wb.active; ws.append(["A", "B"]); ws.append([1, 2])
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    ev_res = await client.post("/api/evidence", files={"file": ("data.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, data={"display_name": "Excelサムネイル"})
    eid = ev_res.json()["entity_id"]
    response = await client.get(f"/api/evidence/{eid}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


@pytest.mark.asyncio
async def test_pdf_evidence_thumbnail(client):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    pdf_buf = io.BytesIO()
    c = canvas.Canvas(pdf_buf, pagesize=A4)
    c.drawString(100, 750, "Test PDF")
    c.save()
    pdf_buf.seek(0)

    ev_res = await client.post(
        "/api/evidence",
        files={"file": ("test.pdf", pdf_buf, "application/pdf")},
        data={"display_name": "PDFサムネイル"},
    )
    eid = ev_res.json()["entity_id"]
    response = await client.get(f"/api/evidence/{eid}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    img = Image.open(io.BytesIO(response.content))
    assert max(img.size) <= 200


@pytest.mark.asyncio
async def test_journal_evidence_preview_with_csv(client):
    acc_res = await client.post("/api/accounts", json={"code": "200", "name": "売上", "category": "revenue", "is_abstract": 0})
    acc_id = acc_res.json()["entity_id"]
    csv_content = "日付,金額\n2026-01-01,5000".encode('utf-8')
    ev_res = await client.post("/api/evidence", files={"file": ("receipt.csv", csv_content, "text/csv")}, data={"display_name": "CSV領収書"})
    ev_id = ev_res.json()["entity_id"]
    await client.post("/api/journals", json={
        "date": "2026-01-01", "description": "CSVテスト",
        "lines": [{"side": "debit", "account_id": acc_id, "amount": 5000}, {"side": "credit", "account_id": acc_id, "amount": 5000}],
        "evidence_ids": [ev_id]
    })
    journals = (await client.get("/api/journals")).json()
    j_id = journals[0]["entity_id"]
    response = await client.get(f"/api/journals/{j_id}/evidence/preview")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
