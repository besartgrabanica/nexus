import tempfile

import docx
import openpyxl

from app.services.text_extraction import extract_text, is_extractable


def _write(tmp_path, suffix, content_bytes) -> str:
    f = tempfile.NamedTemporaryFile(dir=tmp_path, suffix=suffix, delete=False)
    f.write(content_bytes)
    f.close()
    return f.name


def test_extract_plain_text(tmp_path):
    path = _write(tmp_path, ".txt", b"hello searchable world")
    assert extract_text(path) == "hello searchable world"


def test_extract_markdown_treated_as_plain_text(tmp_path):
    path = _write(tmp_path, ".md", b"# Heading\n\nSome body text.")
    assert "Heading" in extract_text(path)


def test_extract_xml(tmp_path):
    path = _write(tmp_path, ".xml", b"<root><item>needle</item></root>")
    assert "needle" in extract_text(path)


def test_extract_docx(tmp_path):
    path = str(tmp_path / "sample.docx")
    doc = docx.Document()
    doc.add_paragraph("findable docx paragraph")
    doc.save(path)
    assert "findable docx paragraph" in extract_text(path)


def test_extract_xlsx(tmp_path):
    path = str(tmp_path / "sample.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "findable_cell_value"
    wb.save(path)
    assert "findable_cell_value" in extract_text(path)


def test_extract_pdf_corrupt_file_returns_none_not_raises(tmp_path):
    path = _write(tmp_path, ".pdf", b"this is not a real pdf")
    assert extract_text(path) is None


def test_extract_unsupported_extension_returns_none(tmp_path):
    path = _write(tmp_path, ".png", b"\x89PNG fake bytes")
    assert extract_text(path) is None
    assert is_extractable(path) is False


def test_is_extractable_known_types():
    assert is_extractable("/x/y/report.pdf") is True
    assert is_extractable("/x/y/notes.md") is True
    assert is_extractable("/x/y/photo.jpg") is False
