"""Previews for people who may read a document but not take a copy.

The normal preview hands the browser the real file, which is a download by
another name. Here the server renders each page to an image and stamps it
with who is looking, so the file itself never leaves. This deters copying
and makes a leaked screenshot traceable; it cannot stop someone
photographing their screen.
"""
import hashlib
import io
import logging
import os
import shutil
import subprocess
import tempfile
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.config import settings
from app.core.storage import display_filename

logger = logging.getLogger("nexus.protected_preview")

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".log", ".json", ".xml", ".yaml", ".yml"}
OFFICE_EXTENSIONS = {".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".ods", ".odp", ".rtf"}
MAX_PAGES = 500
PAGE_WIDTH = 1240  # A4 at ~150 dpi
PAGE_HEIGHT = 1754
_TEXT_LINES_PER_PAGE = 62
_TEXT_COLUMNS = 96
_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
)


class PreviewUnavailable(Exception):
    """This kind of file can't be rendered here; the message says why."""


def _font(size: int):
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _kind(version) -> str:
    ext = os.path.splitext(display_filename(version))[1].lower() or os.path.splitext(version.file_path)[1].lower()
    mime = (version.mime_type or "").lower()
    if ext == ".pdf" or mime == "application/pdf":
        return "pdf"
    if ext in IMAGE_EXTENSIONS or mime.startswith("image/"):
        return "image"
    if ext in OFFICE_EXTENSIONS:
        return "office"
    if ext in TEXT_EXTENSIONS or mime.startswith("text/"):
        return "text"
    return "other"


def _derived_dir() -> Path:
    path = Path(settings.STORAGE_ROOT) / "derived"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _office_to_pdf(version) -> Path:
    """Converts once per distinct file content and keeps the PDF."""
    target = _derived_dir() / f"{version.checksum}.pdf"
    if target.exists():
        return target
    ext = os.path.splitext(display_filename(version))[1].lower()
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    with tempfile.TemporaryDirectory(dir=_derived_dir()) as work:
        source = Path(work) / f"source{ext}"
        shutil.copyfile(version.file_path, source)
        produced = Path(work) / "source.pdf"
        if soffice:
            subprocess.run(
                [soffice, "--headless", "--norestore", f"-env:UserInstallation=file://{work}/profile",
                 "--convert-to", "pdf", "--outdir", work, str(source)],
                check=True, timeout=120, capture_output=True,
            )
        elif settings.COLLABORA_INTERNAL_URL:
            boundary = uuid.uuid4().hex
            body = (
                f'--{boundary}\r\nContent-Disposition: form-data; name="data"; filename="source{ext}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode() + source.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            request = urllib.request.Request(
                settings.COLLABORA_INTERNAL_URL.rstrip("/") + "/cool/convert-to/pdf", data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST",
            )
            with urllib.request.urlopen(request, timeout=120) as response:
                produced.write_bytes(response.read())
        else:
            raise PreviewUnavailable("Office documents can't be shown without the download right on this server.")
        if not produced.exists() or produced.stat().st_size == 0:
            raise PreviewUnavailable("This document could not be converted for viewing.")
        os.replace(produced, target)
    return target


def _pdf_source(version) -> Path:
    return Path(version.file_path) if _kind(version) == "pdf" else _office_to_pdf(version)


def _text_pages(version) -> list[list[str]]:
    with open(version.file_path, "r", encoding="utf-8", errors="replace") as handle:
        raw = handle.read(2_000_000)
    lines: list[str] = []
    for line in raw.splitlines() or [""]:
        line = line.expandtabs(4)
        while len(line) > _TEXT_COLUMNS:
            lines.append(line[:_TEXT_COLUMNS])
            line = line[_TEXT_COLUMNS:]
        lines.append(line)
    return [lines[i : i + _TEXT_LINES_PER_PAGE] for i in range(0, len(lines), _TEXT_LINES_PER_PAGE)] or [[""]]


def page_count(version) -> int:
    """Raises PreviewUnavailable when this file type can't be rendered."""
    kind = _kind(version)
    try:
        if kind == "image":
            return 1
        if kind == "text":
            return min(len(_text_pages(version)), MAX_PAGES)
        if kind in ("pdf", "office"):
            from pypdf import PdfReader

            return min(len(PdfReader(str(_pdf_source(version))).pages), MAX_PAGES)
    except PreviewUnavailable:
        raise
    except Exception:
        logger.exception("Protected preview failed for version %s", version.id)
        raise PreviewUnavailable("This document could not be prepared for viewing.")
    raise PreviewUnavailable("This type of file can't be shown without the download right.")


def _render(version, number: int) -> Image.Image:
    kind = _kind(version)
    if kind == "image":
        image = Image.open(version.file_path)
        image.load()
        image = image.convert("RGB")
        image.thumbnail((PAGE_WIDTH * 2, PAGE_HEIGHT * 2))
        return image
    if kind == "text":
        page = _text_pages(version)[number - 1]
        image = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), "white")
        draw = ImageDraw.Draw(image)
        font = _font(20)
        for index, line in enumerate(page):
            draw.text((70, 70 + index * 26), line, fill=(20, 24, 33), font=font)
        return image
    if not shutil.which("pdftoppm"):
        raise PreviewUnavailable("PDF pages can't be rendered on this server (poppler is not installed).")
    with tempfile.TemporaryDirectory() as work:
        prefix = os.path.join(work, "page")
        subprocess.run(
            ["pdftoppm", "-f", str(number), "-l", str(number), "-r", "130", "-png", "-singlefile", str(_pdf_source(version)), prefix],
            check=True, timeout=60, capture_output=True,
        )
        image = Image.open(prefix + ".png")
        image.load()
        return image.convert("RGB")


def _watermark(image: Image.Image, text: str) -> Image.Image:
    """Repeats the viewer's identity diagonally across the whole page: faint
    enough to read the document through, dense enough that no crop of the
    page is free of it."""
    width, height = image.size
    font = _font(max(15, width // 62))
    left, top, right, bottom = ImageDraw.Draw(image).textbbox((0, 0), text, font=font)
    text_width, text_height = right - left, bottom - top
    step_x, step_y = text_width + 90, text_height + 120

    # Lay the text out in straight rows on a square big enough to still
    # cover the page after turning it, then turn the whole sheet at once.
    side = int((width**2 + height**2) ** 0.5) + step_x
    sheet = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sheet)
    for row, y in enumerate(range(0, side, step_y)):
        for x in range(-(row % 2) * step_x // 2, side, step_x):
            draw.text((x, y), text, font=font, fill=(70, 82, 110, 82))
    sheet = sheet.rotate(30, resample=Image.BICUBIC)
    offset_x, offset_y = (side - width) // 2, (side - height) // 2
    layer = sheet.crop((offset_x, offset_y, offset_x + width, offset_y + height))
    return Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")


def watermark_text(viewer_label: str) -> str:
    return f"{viewer_label} · {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC"


def render_page(version, number: int, viewer_label: str) -> bytes:
    """PNG of one page (1-based), watermarked for viewer_label."""
    total = page_count(version)
    if number < 1 or number > total:
        raise IndexError(number)
    try:
        image = _render(version, number)
    except PreviewUnavailable:
        raise
    except Exception:
        logger.exception("Protected preview render failed for version %s page %s", version.id, number)
        raise PreviewUnavailable("This page could not be rendered.")
    out = io.BytesIO()
    _watermark(image, watermark_text(viewer_label)).save(out, format="PNG", optimize=True)
    return out.getvalue()


def cache_key(version, number: int, viewer_label: str) -> str:
    return hashlib.sha256(f"{version.id}:{number}:{viewer_label}".encode()).hexdigest()
