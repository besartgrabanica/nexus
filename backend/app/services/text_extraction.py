import logging
import os
import uuid

logger = logging.getLogger("nexus.text_extraction")

_SUPPORTED_EXTENSIONS = {".txt", ".md", ".xml", ".pdf", ".docx", ".xlsx", ".csv", ".odt", ".ods"}


def is_extractable(file_path: str) -> bool:
    _, ext = os.path.splitext(file_path.lower())
    return ext in _SUPPORTED_EXTENSIONS


def extract_text(file_path: str) -> str | None:
    """Best-effort text extraction for full-text search indexing.
    Returns None if the file type isn't supported or extraction fails —
    callers should treat that as extraction_status='unsupported'/'failed',
    never as a reason to fail the upload itself."""
    _, ext = os.path.splitext(file_path.lower())
    try:
        if ext in (".txt", ".md", ".csv"):
            return _extract_plain_text(file_path)
        if ext == ".xml":
            return _extract_xml(file_path)
        if ext == ".pdf":
            return _extract_pdf(file_path)
        if ext == ".docx":
            return _extract_docx(file_path)
        if ext == ".xlsx":
            return _extract_xlsx(file_path)
        if ext == ".odt":
            return _extract_odt(file_path)
        if ext == ".ods":
            return _extract_ods(file_path)
    except Exception:
        logger.exception("Text extraction failed for %s", file_path)
        return None
    return None


def _extract_plain_text(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def _extract_xml(file_path: str) -> str:
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
    tree = etree.parse(file_path, parser)
    return " ".join(tree.getroot().itertext())


def _extract_pdf(file_path: str) -> str:
    from pypdf import PdfReader

    reader = PdfReader(file_path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx(file_path: str) -> str:
    import docx

    doc = docx.Document(file_path)
    return "\n".join(p.text for p in doc.paragraphs)


def _extract_xlsx(file_path: str) -> str:
    import openpyxl

    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    parts = []
    for sheet in wb.worksheets:
        for row in sheet.iter_rows(values_only=True):
            parts.extend(str(cell) for cell in row if cell is not None)
    return " ".join(parts)


def _extract_odt(file_path: str) -> str:
    from odf import teletype
    from odf.opendocument import load
    from odf.text import P

    doc = load(file_path)
    return "\n".join(teletype.extractText(p) for p in doc.getElementsByType(P))


def _extract_ods(file_path: str) -> str:
    from odf import teletype
    from odf.opendocument import load
    from odf.table import TableCell

    doc = load(file_path)
    parts = (teletype.extractText(cell) for cell in doc.getElementsByType(TableCell))
    return " ".join(p for p in parts if p)


def extract_and_store(version_id: uuid.UUID) -> None:
    """Entry point for a FastAPI BackgroundTask. Opens its own DB session —
    the request-scoped session is already closed by the time this runs."""
    from app.database import SessionLocal
    from app.models import DocumentVersion

    db = SessionLocal()
    try:
        version = db.get(DocumentVersion, version_id)
        if version is None:
            return
        if not is_extractable(version.file_path):
            version.extraction_status = "unsupported"
            db.commit()
            return
        text = extract_text(version.file_path)
        if text is None:
            version.extraction_status = "failed"
        else:
            version.content_text = text
            version.extraction_status = "done"
        db.commit()
    finally:
        db.close()
