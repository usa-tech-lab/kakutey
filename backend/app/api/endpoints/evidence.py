import os
import io
import uuid
import shutil
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from models import Evidence, EvidenceTag, Journal, JournalEvidenceLink
from app.core.deps import get_db
from app.core.broadcaster import broadcaster
from app.schemas.evidence import EvidenceRead
from app.services.evidence import get_evidence_response
from config import UPLOAD_DIR
from PIL import Image
import fitz
from pypdf import PdfWriter, PdfReader
from app.services.spreadsheet_converter import csv_to_pdf, xlsx_to_pdf

CSV_TYPES = {"text/csv", "application/csv"}
XLSX_TYPES = {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def _is_csv(file_type: str, file_id: str) -> bool:
    return file_type in CSV_TYPES or (file_type == "text/plain" and file_id.endswith(".csv"))


def _is_xlsx(file_type: str) -> bool:
    return file_type in XLSX_TYPES

router = APIRouter()


@router.post("/api/evidence", response_model=EvidenceRead)
async def upload_evidence(file: UploadFile = File(...), display_name: str = Form(...), db: AsyncSession = Depends(get_db)):
    fid = str(uuid.uuid4()) + os.path.splitext(file.filename)[1]
    with open(os.path.join(UPLOAD_DIR, fid), "wb") as b: shutil.copyfileobj(file.file, b)
    eid = ((await db.execute(select(func.max(Evidence.entity_id)))).scalar() or 0) + 1
    db_ev = Evidence(entity_id=eid, revision=1, file_id=fid, display_name=display_name, file_type=file.content_type); db.add(db_ev); await db.commit()
    await broadcaster.publish("evidence_updated")
    return await get_evidence_response(eid, 1, db)


@router.get("/api/evidence/search", response_model=List[EvidenceRead])
async def search_evidence(tag: Optional[str] = None, display_name: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    sub = select(Evidence.entity_id, func.max(Evidence.revision).label("m")).group_by(Evidence.entity_id).subquery()
    q = select(Evidence).join(sub, (Evidence.entity_id == sub.c.entity_id) & (Evidence.revision == sub.c.m)).where(Evidence.deleted_at == None)
    if display_name: q = q.where(Evidence.display_name.contains(display_name))
    if tag:
        ts = select(EvidenceTag.evidence_entity_id, EvidenceTag.evidence_revision).where(EvidenceTag.tag_name == tag).subquery()
        q = q.join(ts, (Evidence.entity_id == ts.c.evidence_entity_id) & (Evidence.revision == ts.c.evidence_revision))
    evs = (await db.execute(q)).scalars().all()
    return [await get_evidence_response(ev.entity_id, ev.revision, db) for ev in evs]


@router.get("/api/evidence/{eid}", response_model=EvidenceRead)
async def get_evidence(eid: int, db: AsyncSession = Depends(get_db)):
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one()
    return await get_evidence_response(eid, ev.revision, db)


@router.put("/api/evidence/{eid}", response_model=EvidenceRead)
async def update_evidence(eid: int, d: dict, db: AsyncSession = Depends(get_db)):
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one()
    nr = ev.revision + 1; db_ev = Evidence(entity_id=eid, revision=nr, file_id=ev.file_id, display_name=d["display_name"], file_type=ev.file_type)
    db.add(db_ev); await db.commit()
    await broadcaster.publish("evidence_updated")
    return await get_evidence_response(eid, nr, db)


@router.delete("/api/evidence/{eid}")
async def delete_evidence(eid: int, db: AsyncSession = Depends(get_db)):
    from datetime import datetime
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one()
    nr = ev.revision + 1; db.add(Evidence(entity_id=eid, revision=nr, file_id=ev.file_id, display_name=ev.display_name, file_type=ev.file_type, deleted_at=datetime.now()))
    await db.commit()
    await broadcaster.publish("evidence_updated")
    return {"ok": True}


@router.get("/api/evidence/{eid}/file")
async def get_evidence_file(eid: int, db: AsyncSession = Depends(get_db)):
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one_or_none()
    if not ev or ev.deleted_at: raise HTTPException(404, "Evidence not found")
    path = os.path.join(UPLOAD_DIR, ev.file_id)
    if not os.path.exists(path): raise HTTPException(404, "File not found")
    return FileResponse(path, media_type=ev.file_type, filename=ev.display_name)


@router.get("/api/evidence/{eid}/thumbnail")
async def get_evidence_thumbnail(eid: int, db: AsyncSession = Depends(get_db)):
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one_or_none()
    if not ev or ev.deleted_at: raise HTTPException(404, "Evidence not found")
    path = os.path.join(UPLOAD_DIR, ev.file_id)
    if not os.path.exists(path): raise HTTPException(404, "File not found")

    out = io.BytesIO()
    if ev.file_type == "application/pdf":
        doc = fitz.open(path)
        page = doc.load_page(0)
        pix = page.get_pixmap()
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img.thumbnail((200, 200))
        img.save(out, format="JPEG")
        doc.close()
    elif ev.file_type.startswith("image/"):
        img = Image.open(path)
        img.thumbnail((200, 200))
        if img.mode != "RGB": img = img.convert("RGB")
        img.save(out, format="JPEG")
    elif _is_csv(ev.file_type, ev.file_id) or _is_xlsx(ev.file_type):
        pdf_bytes = csv_to_pdf(path) if _is_csv(ev.file_type, ev.file_id) else xlsx_to_pdf(path)
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page = doc.load_page(0)
        pix = page.get_pixmap()
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img.thumbnail((200, 200))
        img.save(out, format="JPEG")
        doc.close()
    else:
        raise HTTPException(400, "Unsupported file type for thumbnail")

    out.seek(0)
    return StreamingResponse(out, media_type="image/jpeg")


@router.get("/api/evidence/{eid}/preview")
async def get_evidence_preview(eid: int, db: AsyncSession = Depends(get_db)):
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one_or_none()
    if not ev or ev.deleted_at: raise HTTPException(404, "Evidence not found")
    path = os.path.join(UPLOAD_DIR, ev.file_id)
    if not os.path.exists(path): raise HTTPException(404, "File not found")

    if ev.file_type == "application/pdf":
        return FileResponse(path, media_type="application/pdf")
    elif ev.file_type.startswith("image/"):
        img = Image.open(path)
        if img.mode != 'RGB': img = img.convert('RGB')
        out = io.BytesIO()
        img.save(out, format="PDF")
        out.seek(0)
        return StreamingResponse(out, media_type="application/pdf")
    elif _is_csv(ev.file_type, ev.file_id):
        pdf_bytes = csv_to_pdf(path)
        return StreamingResponse(io.BytesIO(pdf_bytes), media_type="application/pdf")
    elif _is_xlsx(ev.file_type):
        pdf_bytes = xlsx_to_pdf(path)
        return StreamingResponse(io.BytesIO(pdf_bytes), media_type="application/pdf")
    else:
        raise HTTPException(400, "Unsupported file type for preview")


@router.get("/api/journals/{eid}/evidence/preview")
async def get_journal_evidence_preview(eid: int, db: AsyncSession = Depends(get_db)):
    j_sub = select(Journal.entity_id, func.max(Journal.revision).label("m")).group_by(Journal.entity_id).subquery()
    j = (await db.execute(select(Journal).join(j_sub, (Journal.entity_id == j_sub.c.entity_id) & (Journal.revision == j_sub.c.m)).where(Journal.entity_id == eid))).scalar_one_or_none()
    if not j: raise HTTPException(404, "Journal not found")

    ev_ids = (await db.execute(select(JournalEvidenceLink.evidence_entity_id).where((JournalEvidenceLink.journal_entity_id == eid) & (JournalEvidenceLink.journal_revision == j.revision) & (JournalEvidenceLink.deleted_at == None)))).scalars().all()
    if not ev_ids: raise HTTPException(404, "No evidence linked to this journal")

    writer = PdfWriter()
    found_any = False

    for evid in ev_ids:
        ev_sub = select(Evidence.entity_id, func.max(Evidence.revision).label("m")).group_by(Evidence.entity_id).subquery()
        ev = (await db.execute(select(Evidence).join(ev_sub, (Evidence.entity_id == ev_sub.c.entity_id) & (Evidence.revision == ev_sub.c.m)).where(Evidence.entity_id == evid).where(Evidence.deleted_at == None))).scalar_one_or_none()
        if not ev: continue

        path = os.path.join(UPLOAD_DIR, ev.file_id)
        if not os.path.exists(path): continue

        found_any = True
        if ev.file_type == "application/pdf":
            reader = PdfReader(path)
            for page in reader.pages:
                writer.add_page(page)
        elif ev.file_type.startswith("image/"):
            img = Image.open(path)
            if img.mode != 'RGB':
                img = img.convert('RGB')
            pdf_bytes = io.BytesIO()
            img.save(pdf_bytes, format="PDF")
            pdf_bytes.seek(0)
            img_reader = PdfReader(pdf_bytes)
            for page in img_reader.pages:
                writer.add_page(page)
        elif _is_csv(ev.file_type, ev.file_id) or _is_xlsx(ev.file_type):
            conv_bytes = csv_to_pdf(path) if _is_csv(ev.file_type, ev.file_id) else xlsx_to_pdf(path)
            conv_reader = PdfReader(io.BytesIO(conv_bytes))
            for page in conv_reader.pages:
                writer.add_page(page)

    if not found_any:
        raise HTTPException(404, "No valid evidence files found")

    out = io.BytesIO()
    writer.write(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/pdf")


@router.get("/api/tags", response_model=List[str])
async def get_tags(db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(EvidenceTag.tag_name).distinct())).scalars().all()


@router.post("/api/evidence/{eid}/tags", response_model=EvidenceRead)
async def add_tag(eid: int, t: dict, db: AsyncSession = Depends(get_db)):
    ev = (await db.execute(select(Evidence).where(Evidence.entity_id == eid).order_by(Evidence.revision.desc()).limit(1))).scalar_one()
    nr = ev.revision + 1; db.add(Evidence(entity_id=eid, revision=nr, file_id=ev.file_id, display_name=ev.display_name, file_type=ev.file_type))
    db.add(EvidenceTag(evidence_entity_id=eid, evidence_revision=nr, tag_name=t["tag_name"])); await db.commit()
    await broadcaster.publish("evidence_updated")
    return await get_evidence_response(eid, nr, db)
