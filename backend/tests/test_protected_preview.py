"""Watermarked, server-rendered pages for readers without the download right."""
import io
import json
import shutil
import uuid

import pytest
from PIL import Image

from app.models import Department, Grant, GrantRole

from tests.conftest import auth_headers, make_user


def _setup(client, db, filename, body, mime):
    department = Department(name=f"Preview {uuid.uuid4().hex[:6]}")
    db.add(department)
    db.flush()
    manager = make_user(db, email=f"pm-{uuid.uuid4().hex[:8]}@example.com")
    reader = make_user(db, email=f"pr-{uuid.uuid4().hex[:8]}@example.com")
    outsider = make_user(db, email=f"po-{uuid.uuid4().hex[:8]}@example.com")
    db.add(Grant(user_id=manager.id, role=GrantRole.manager, department_id=department.id))
    db.add(Grant(user_id=reader.id, role=GrantRole.reader, department_id=department.id, can_download=False))
    db.commit()
    metadata = {"title": "Doc", "doc_type": "policy", "department_id": str(department.id)}
    doc = client.post(
        "/api/documents", data={"metadata": json.dumps(metadata)}, files={"file": (filename, io.BytesIO(body), mime)},
        headers=auth_headers(manager),
    ).json()
    base = f"/api/documents/{doc['id']}/versions/{doc['current_version_id']}"
    return base, reader, outsider


def _png(resp):
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "image/png"
    assert "no-store" in resp.headers["cache-control"]
    return Image.open(io.BytesIO(resp.content)).convert("RGB")


def test_text_document_is_paged_and_watermarked(client, db):
    body = "\n".join(f"line {i}" for i in range(150)).encode()
    base, reader, outsider = _setup(client, db, "notes.txt", body, "text/plain")
    headers = auth_headers(reader)

    assert client.get(f"{base}/download", headers=headers).status_code == 403
    info = client.get(f"{base}/protected-preview", headers=headers).json()
    assert info == {"supported": True, "page_count": 3, "reason": None, "watermark": reader.email}

    page = _png(client.get(f"{base}/protected-preview/pages/1", headers=headers))
    assert page.size == (1240, 1754)
    # The watermark tints areas that the text alone leaves pure white.
    colours = {page.getpixel((x, y)) for x in range(600, 1200, 7) for y in range(200, 1700, 7)}
    assert any(c != (255, 255, 255) for c in colours)
    assert client.get(f"{base}/protected-preview/pages/4", headers=headers).status_code == 404
    assert client.get(f"{base}/protected-preview/pages/0", headers=headers).status_code == 404
    assert client.get(f"{base}/protected-preview", headers=auth_headers(outsider)).status_code == 403
    assert client.get(f"{base}/protected-preview/pages/1", headers=auth_headers(outsider)).status_code == 403


def test_image_document(client, db):
    source = io.BytesIO()
    Image.new("RGB", (400, 300), (255, 255, 255)).save(source, format="PNG")
    base, reader, _ = _setup(client, db, "scan.png", source.getvalue(), "image/png")
    headers = auth_headers(reader)

    assert client.get(f"{base}/protected-preview", headers=headers).json()["page_count"] == 1
    page = _png(client.get(f"{base}/protected-preview/pages/1", headers=headers))
    assert page.size == (400, 300)
    assert len(set(page.getdata())) > 1  # no longer the plain white original


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="poppler not installed")
def test_pdf_document(client, db):
    from reportlab.pdfgen import canvas

    source = io.BytesIO()
    pdf = canvas.Canvas(source)
    for number in (1, 2):
        pdf.drawString(100, 700, f"Confidential page {number}")
        pdf.showPage()
    pdf.save()
    base, reader, _ = _setup(client, db, "report.pdf", source.getvalue(), "application/pdf")
    headers = auth_headers(reader)

    assert client.get(f"{base}/protected-preview", headers=headers).json()["page_count"] == 2
    page = _png(client.get(f"{base}/protected-preview/pages/2", headers=headers))
    assert page.width > 800 and len(set(page.getdata())) > 2


def test_unsupported_type_says_so(client, db):
    base, reader, _ = _setup(client, db, "archive.zip", b"PK\x03\x04 not really", "application/zip")
    info = client.get(f"{base}/protected-preview", headers=auth_headers(reader)).json()
    assert info["supported"] is False and info["page_count"] == 0 and info["reason"]
    assert client.get(f"{base}/protected-preview/pages/1", headers=auth_headers(reader)).status_code == 415
