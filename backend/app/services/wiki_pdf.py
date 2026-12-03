"""Renders a wiki page's markdown to an A4 PDF with reportlab.

A deliberately small markdown reader — the subset the wiki editor produces:
headings, paragraphs, bold/italic/strike/inline code, links, bullet and
numbered lists (nested, with task items), block quotes, fenced code blocks,
tables and horizontal rules. Anything it doesn't recognise comes out as plain
text rather than failing. Nothing is fetched from anywhere: images are shown
as a "[Image: alt]" note, and embedded Nexus files as a line with their title
(decided by the caller, who knows what the reader may see)."""
import io
import os
import re
import uuid
from dataclasses import dataclass
from typing import Callable
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"

# (document_id, pinned version or None) -> the line to print for it, or None
# when the reader may not see that file.
EmbedLookup = Callable[[uuid.UUID, int | None], str | None]

_INK = colors.HexColor("#1f2933")
_MUTED = colors.HexColor("#6b7280")
_RULE = colors.HexColor("#d1d5db")
_CODE_BG = colors.HexColor("#f3f4f6")
_LINK = "#1d4ed8"

# --- fonts ------------------------------------------------------------------

_SANS, _MONO = "Helvetica", "Courier"
_BOXES = ("[  ]", "[x]")  # unchecked / checked task markers
_fonts_ready = False

_DEJAVU_DIRS = ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/usr/share/fonts/TTF", "/usr/local/share/fonts")


def _first_existing(*paths: str) -> str | None:
    return next((p for p in paths if os.path.isfile(p)), None)


def _register_family(name: str, regular: str | None, bold: str | None, italic: str | None, bold_italic: str | None) -> bool:
    """Registers a font family from whichever of the four cuts exist; a
    missing bold/italic falls back to the nearest one that does."""
    if regular is None:
        return False
    bold = bold or regular
    italic = italic or regular
    bold_italic = bold_italic or bold
    for suffix, path in (("", regular), ("-Bold", bold), ("-Italic", italic), ("-BoldItalic", bold_italic)):
        pdfmetrics.registerFont(TTFont(name + suffix, path))
    pdfmetrics.registerFontFamily(
        name, normal=name, bold=name + "-Bold", italic=name + "-Italic", boldItalic=name + "-BoldItalic"
    )
    return True


def _ensure_fonts() -> None:
    """Unicode fonts where available: DejaVu if the system has it (Debian's
    fonts-dejavu-core has no italics — those then come from Vera), else the
    Bitstream Vera set that ships inside reportlab (Latin only). The 14
    standard PDF fonts are the last resort."""
    global _SANS, _MONO, _BOXES, _fonts_ready
    if _fonts_ready:
        return
    _fonts_ready = True
    try:
        import reportlab

        vera = os.path.join(os.path.dirname(reportlab.__file__), "fonts")

        def _dejavu(filename: str) -> str | None:
            return _first_existing(*(os.path.join(directory, filename) for directory in _DEJAVU_DIRS))

        def _vera(filename: str) -> str | None:
            return _first_existing(os.path.join(vera, filename))

        if _register_family(
            "NexusSans",
            _dejavu("DejaVuSans.ttf") or _vera("Vera.ttf"),
            _dejavu("DejaVuSans-Bold.ttf") or _vera("VeraBd.ttf"),
            _dejavu("DejaVuSans-Oblique.ttf") or _vera("VeraIt.ttf"),
            _dejavu("DejaVuSans-BoldOblique.ttf") or _vera("VeraBI.ttf"),
        ):
            _SANS = "NexusSans"
            if _dejavu("DejaVuSans.ttf"):
                _BOXES = ("\u2610", "\u2611")  # ballot boxes — DejaVu has them, Vera doesn't
        if _register_family(
            "NexusMono",
            _dejavu("DejaVuSansMono.ttf"),
            _dejavu("DejaVuSansMono-Bold.ttf"),
            _dejavu("DejaVuSansMono-Oblique.ttf"),
            _dejavu("DejaVuSansMono-BoldOblique.ttf"),
        ):
            _MONO = "NexusMono"
    except Exception:  # a broken font file must not take the export down
        _SANS, _MONO, _BOXES = "Helvetica", "Courier", ("[  ]", "[x]")


# --- inline markup ----------------------------------------------------------

_ESCAPABLE = "\\`*_{}[]()#+-.!|>~"
_ESCAPE_RE = re.compile(r"\\([" + re.escape(_ESCAPABLE) + r"])")
_PRIVATE_RE = re.compile("[-]")

_INLINE_RE = re.compile(
    r"(?P<code>(?P<tick>`+)(?P<codetext>.+?)(?P=tick))"
    r"|(?P<embed>!\[\[document:(?P<eid>" + _UUID + r")(?:@(?P<ever>\d{1,9}))?\]\])"
    r"|(?P<image>!\[(?P<alt>[^\]]*)\]\([^)]*\))"
    r"|(?P<link>\[(?P<ltext>[^\]]+)\]\(\s*<?(?P<href>[^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\))"
    r"|(?P<auto><(?P<aurl>https?://[^>\s]+)>)"
    r"|(?P<bolditalic>\*\*\*(?P<bitext>.+?)\*\*\*)"
    r"|(?P<bold>\*\*(?P<btext>.+?)\*\*|__(?P<btext2>.+?)__)"
    r"|(?P<strike>~~(?P<stext>.+?)~~)"
    r"|(?P<ital>\*(?P<itext>[^*\s](?:.*?[^*\s])?)\*|(?<![A-Za-z0-9])_(?P<itext2>[^_\s](?:.*?[^_\s])?)_(?![A-Za-z0-9]))"
    r"|(?P<br>(?: {2,}|\\)\n)",
    re.DOTALL,
)


@dataclass
class _Ctx:
    embed: EmbedLookup
    base_url: str


def _text(value: str) -> str:
    return escape(value).replace("\n", " ")


def _href(raw: str, base_url: str) -> str | None:
    raw = _PRIVATE_RE.sub(lambda m: chr(ord(m.group()) - 0xE000), raw)
    if raw.startswith("/") and not raw.startswith("//"):
        raw = base_url.rstrip("/") + raw
    if not re.match(r"(?i)^(https?://|mailto:)", raw):
        return None
    return escape(raw, {'"': "&quot;"})


def _embed_markup(ctx: _Ctx, raw_id: str, raw_version: str | None) -> str:
    label = ctx.embed(uuid.UUID(raw_id), int(raw_version) if raw_version else None)
    if label is None:
        return "<i>[Embedded file — not available]</i>"
    return f"<b>Attached file:</b> {_text(label)}"


def _spans(text: str, ctx: _Ctx, depth: int = 0) -> str:
    out: list[str] = []
    pos = 0
    for match in _INLINE_RE.finditer(text):
        out.append(_text(text[pos : match.start()]))
        pos = match.end()
        inner = lambda value: _spans(value, ctx, depth + 1) if depth < 6 else _text(value)  # noqa: E731
        if match.group("code"):
            out.append(f'<font face="{_MONO}" size="8.5" backColor="#f3f4f6">{_text(match.group("codetext").strip())}</font>')
        elif match.group("embed"):
            out.append(_embed_markup(ctx, match.group("eid"), match.group("ever")))
        elif match.group("image"):
            alt = match.group("alt").strip()
            out.append(f"<i>[Image{': ' + _text(alt) if alt else ''}]</i>")
        elif match.group("link"):
            href = _href(match.group("href"), ctx.base_url)
            label = inner(match.group("ltext"))
            out.append(f'<a href="{href}" color="{_LINK}">{label}</a>' if href else label)
        elif match.group("auto"):
            href = _href(match.group("aurl"), ctx.base_url)
            label = _text(match.group("aurl"))
            out.append(f'<a href="{href}" color="{_LINK}">{label}</a>' if href else label)
        elif match.group("bolditalic"):
            out.append(f"<b><i>{inner(match.group('bitext'))}</i></b>")
        elif match.group("bold"):
            out.append(f"<b>{inner(match.group('btext') or match.group('btext2'))}</b>")
        elif match.group("strike"):
            out.append(f"<strike>{inner(match.group('stext'))}</strike>")
        elif match.group("ital"):
            out.append(f"<i>{inner(match.group('itext') or match.group('itext2'))}</i>")
        elif match.group("br"):
            out.append("<br/>")
    out.append(_text(text[pos:]))
    return "".join(out)


def _inline(text: str, ctx: _Ctx) -> str:
    """Markdown inline text -> reportlab paragraph markup."""
    protected = _ESCAPE_RE.sub(lambda m: chr(0xE000 + ord(m.group(1))), text)
    markup = _spans(protected, ctx)
    return _PRIVATE_RE.sub(lambda m: escape(chr(ord(m.group()) - 0xE000)), markup)


def _plain(text: str) -> str:
    return _PRIVATE_RE.sub("", escape(text)).replace("\n", " ")


# --- styles -----------------------------------------------------------------


class _QuoteParagraph(Paragraph):
    """A paragraph with a vertical bar down its left side."""

    def draw(self):
        canvas = self.canv
        canvas.saveState()
        canvas.setStrokeColor(_RULE)
        canvas.setLineWidth(2.5)
        x = getattr(self.style, "quote_bar_x", self.style.leftIndent - 9)
        canvas.line(x, -2, x, self.height + 2)
        canvas.restoreState()
        super().draw()


class _Styles:
    def __init__(self):
        base = ParagraphStyle("body", fontName=_SANS, fontSize=10, leading=14.5, textColor=_INK, alignment=TA_LEFT, spaceAfter=7)
        self._base = {
            "body": base,
            "title": ParagraphStyle("title", parent=base, fontName=_SANS + "-Bold" if _SANS != "Helvetica" else "Helvetica-Bold", fontSize=22, leading=27, spaceAfter=4),
            "crumb": ParagraphStyle("crumb", parent=base, fontSize=8.5, leading=11, textColor=_MUTED, spaceAfter=5),
            "meta": ParagraphStyle("meta", parent=base, fontSize=8.5, leading=11, textColor=_MUTED, spaceAfter=0),
            "item": ParagraphStyle("item", parent=base, spaceAfter=2.5),
            "task": ParagraphStyle("task", parent=base, spaceAfter=2.5, bulletFontName=_SANS, bulletFontSize=11),
            "cell": ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11.5, spaceAfter=0),
        }
        bold = self._base["title"].fontName
        for level, (size, before) in enumerate([(17, 14), (14, 12), (12, 10), (11, 8), (10, 8), (10, 8)], start=1):
            self._base[f"h{level}"] = ParagraphStyle(
                f"h{level}", parent=base, fontName=bold, fontSize=size, leading=size * 1.25,
                spaceBefore=before, spaceAfter=5, keepWithNext=1,
                textColor=_INK if level < 6 else _MUTED,
            )
        self._cache: dict = {}

    def get(
        self, name: str, indent: float = 0, quote: bool = False, bullet_indent: float | None = None, bar_x: float | None = None
    ) -> ParagraphStyle:
        key = (name, indent, quote, bullet_indent, bar_x)
        style = self._cache.get(key)
        if style is None:
            parent = self._base[name]
            extra = {"leftIndent": parent.leftIndent + indent}
            if bullet_indent is not None:
                extra["bulletIndent"] = bullet_indent
            if quote:
                extra["textColor"] = colors.HexColor("#4b5563")
            style = ParagraphStyle(f"{name}-{len(self._cache)}", parent=parent, **extra)
            if bar_x is not None:
                style.quote_bar_x = bar_x
            self._cache[key] = style
        return style


# --- blocks -----------------------------------------------------------------

_FENCE_RE = re.compile(r"^\s{0,3}(```+|~~~+)(.*)$")
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_QUOTE_RE = re.compile(r"^\s{0,3}>\s?(.*)$")
_ITEM_RE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\]\s+(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
_LIST_STEP = 16


def _split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line)]


class _Renderer:
    def __init__(self, ctx: _Ctx, styles: _Styles, width: float):
        self.ctx = ctx
        self.styles = styles
        self.width = width

    def paragraph(self, text: str, style: ParagraphStyle, *, quote: bool = False, bullet: str | None = None, raw: bool = False):
        cls = _QuoteParagraph if quote else Paragraph
        markup = text if raw else _inline(text, self.ctx)
        try:
            return cls(markup, style, bulletText=bullet)
        except Exception:
            # Markup reportlab can't lay out (odd nesting): fall back to the bare text.
            return cls(_plain(text), style, bulletText=bullet)

    def _starts_block(self, lines: list[str], i: int) -> bool:
        line = lines[i]
        if _FENCE_RE.match(line) or _HEADING_RE.match(line) or _HR_RE.match(line) or _QUOTE_RE.match(line) or _ITEM_RE.match(line):
            return True
        return "|" in line and i + 1 < len(lines) and bool(_TABLE_SEP_RE.match(lines[i + 1])) and "-" in lines[i + 1]

    def blocks(self, lines: list[str], indent: float = 0, quote: bool = False, depth: int = 0) -> list:
        out: list = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue

            fence = _FENCE_RE.match(line)
            if fence:
                marker = fence.group(1)
                body: list[str] = []
                i += 1
                while i < n and not lines[i].strip().startswith(marker[:3]):
                    body.append(lines[i])
                    i += 1
                i += 1  # the closing fence (or the end of the page)
                out.append(self.code_block(body, indent))
                continue

            heading = _HEADING_RE.match(line)
            if heading:
                out.append(self.paragraph(heading.group(2), self.styles.get(f"h{len(heading.group(1))}", indent, quote), quote=quote))
                i += 1
                continue

            if _HR_RE.match(line):
                out.append(HRFlowable(width="100%", thickness=0.7, color=_RULE, spaceBefore=6, spaceAfter=10))
                i += 1
                continue

            if _QUOTE_RE.match(line):
                inner: list[str] = []
                while i < n and (_QUOTE_RE.match(lines[i]) or (lines[i].strip() and inner and not self._starts_block(lines, i))):
                    match = _QUOTE_RE.match(lines[i])
                    inner.append(match.group(1) if match else lines[i])
                    i += 1
                if depth < 8:
                    out.extend(self.blocks(inner, indent + 16, True, depth + 1))
                else:
                    out.append(self.paragraph("\n".join(inner), self.styles.get("body", indent, quote), quote=quote))
                continue

            if "|" in line and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1]) and "-" in lines[i + 1]:
                header = _split_row(line)
                i += 2
                rows: list[list[str]] = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    rows.append(_split_row(lines[i]))
                    i += 1
                out.append(self.table(header, rows, indent))
                continue

            if _ITEM_RE.match(line):
                i = self.list_block(lines, i, out, indent, quote)
                continue

            para = [line.strip() if not line.endswith("  ") else line.lstrip()]
            i += 1
            while i < n and lines[i].strip() and not self._starts_block(lines, i):
                para.append(lines[i].strip() if not lines[i].endswith("  ") else lines[i].lstrip())
                i += 1
            out.append(self.paragraph("\n".join(para), self.styles.get("body", indent, quote), quote=quote))
        return out

    def code_block(self, body: list[str], indent: float):
        """One table row per line on a shaded background, so a long block
        can break across pages; over-long lines are wrapped."""
        size, pad = 8.2, 7
        available = self.width - indent
        per_line = max(20, int((available - 2 * pad) / pdfmetrics.stringWidth("M", _MONO, size)))
        rows: list[list[str]] = []
        for line in body or [""]:
            line = line.expandtabs(4)
            if not line:
                rows.append([""])
            for start in range(0, len(line), per_line):
                rows.append([line[start : start + per_line]])
        table = Table(rows, colWidths=[available], hAlign="LEFT", spaceBefore=4, spaceAfter=10)
        last = len(rows) - 1
        table.setStyle(
            TableStyle(
                [
                    ("FONT", (0, 0), (-1, -1), _MONO, size, 11),
                    ("TEXTCOLOR", (0, 0), (-1, -1), _INK),
                    ("BACKGROUND", (0, 0), (-1, -1), _CODE_BG),
                    ("LEFTPADDING", (0, 0), (-1, -1), pad),
                    ("RIGHTPADDING", (0, 0), (-1, -1), pad),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, 0), 6),
                    ("BOTTOMPADDING", (0, last), (-1, last), 7),
                ]
            )
        )
        return _Indented(table, indent) if indent else table

    def list_block(self, lines: list[str], i: int, out: list, indent: float, quote: bool) -> int:
        n = len(lines)
        indents: list[int] = []
        counters: dict[int, int] = {}
        items: list[dict] = []
        while i < n:
            line = lines[i]
            if not line.strip():
                # A blank line ends the list unless more of it follows.
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n and (_ITEM_RE.match(lines[j]) or (items and lines[j].startswith("  "))):
                    i = j
                    continue
                break
            match = _ITEM_RE.match(line)
            if match is None:
                if items and not (_FENCE_RE.match(line) or _HEADING_RE.match(line) or _HR_RE.match(line) or _QUOTE_RE.match(line)):
                    items[-1]["text"] += "\n" + line.strip()  # continuation of the item above
                    i += 1
                    continue
                break
            width = len(match.group(1).expandtabs(4))
            while indents and width < indents[-1]:
                indents.pop()
            if not indents or width >= indents[-1] + 2:
                indents.append(width)
                counters.pop(len(indents) - 1, None)
            level = len(indents) - 1
            for deeper in [k for k in counters if k > level]:
                del counters[deeper]
            marker, text = match.group(2), match.group(3)
            ordered = marker[0].isdigit()
            if ordered:
                number = counters.get(level, int(marker[:-1]))
                counters[level] = number + 1
            else:
                number = None
                counters.pop(level, None)
            task = _TASK_RE.match(text)
            items.append(
                {"level": min(level, 8), "number": number, "done": None if task is None else task.group(1) != " ", "text": task.group(2) if task else text}
            )
            i += 1

        bar_x = indent - 9 if quote else None
        for item in items:
            base = indent + _LIST_STEP * item["level"]
            if item["done"] is not None:
                style = self.styles.get("task", base + _LIST_STEP + 2, quote, bullet_indent=base + 2, bar_x=bar_x)
                bullet = _BOXES[1] if item["done"] else _BOXES[0]
            elif item["number"] is not None:
                label = f"{item['number']}."
                style = self.styles.get("item", base + _LIST_STEP + (5 if len(label) > 2 else 0), quote, bullet_indent=base + 2, bar_x=bar_x)
                bullet = label
            else:
                style = self.styles.get("item", base + _LIST_STEP, quote, bullet_indent=base + 5, bar_x=bar_x)
                bullet = "•" if item["level"] % 2 == 0 else "–"
            out.append(self.paragraph(item["text"], style, quote=quote, bullet=bullet))
        out.append(Spacer(1, 5))
        return i

    def table(self, header: list[str], rows: list[list[str]], indent: float):
        columns = max(1, min(max([len(header)] + [len(r) for r in rows]), 12))
        style = self.styles.get("cell")

        def _row(cells: list[str], bold: bool):
            cells = (cells + [""] * columns)[:columns]
            return [self.paragraph(f"<b>{_inline(c, self.ctx)}</b>" if bold else _inline(c, self.ctx), style, raw=True) for c in cells]

        data = [_row(header, True)] + [_row(r, False) for r in rows]
        available = self.width - indent
        table = Table(data, colWidths=[available / columns] * columns, repeatRows=1, hAlign="LEFT", spaceBefore=4, spaceAfter=10)
        table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.5, _RULE),
                    ("BACKGROUND", (0, 0), (-1, 0), _CODE_BG),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        return _Indented(table, indent) if indent else table


class _Indented(Flowable):
    """Shifts a flowable (a table inside a quote) to the right."""

    def __init__(self, flowable, indent: float):
        super().__init__()
        self.flowable = flowable
        self.indent = indent
        self.spaceBefore = flowable.getSpaceBefore()
        self.spaceAfter = flowable.getSpaceAfter()

    def wrap(self, available_width, available_height):
        width, height = self.flowable.wrap(available_width - self.indent, available_height)
        self.width, self.height = width + self.indent, height
        return self.width, self.height

    def split(self, available_width, available_height):
        return [_Indented(part, self.indent) for part in self.flowable.split(available_width - self.indent, available_height)]

    def draw(self):
        self.flowable.drawOn(self.canv, self.indent, 0)


# --- entry point ------------------------------------------------------------


def render_page_pdf(
    *,
    title: str,
    breadcrumb: list[str],
    updated_line: str,
    content: str,
    embed_label: EmbedLookup,
    base_url: str,
) -> bytes:
    """The page as a PDF. `breadcrumb` is the trail of titles above the page
    the reader is allowed to see (may be empty); `embed_label` says what to
    print for each embedded file, or None where the reader may not see it."""
    _ensure_fonts()
    styles = _Styles()
    ctx = _Ctx(embed=embed_label, base_url=base_url)
    margin = 20 * mm
    width = A4[0] - 2 * margin

    def _head() -> list:
        head: list = []
        if breadcrumb:
            head.append(Paragraph(_plain("  ›  ".join(breadcrumb)), styles.get("crumb")))
        head.append(Paragraph(_plain(title), styles.get("title")))
        head.append(Paragraph(_plain(updated_line), styles.get("meta")))
        head.append(HRFlowable(width="100%", thickness=0.7, color=_RULE, spaceBefore=8, spaceAfter=12))
        return head

    footer_title = title if len(title) <= 80 else title[:77] + "..."

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(_SANS, 8)
        canvas.setFillColor(_MUTED)
        canvas.drawString(margin, 11 * mm, footer_title)
        canvas.drawRightString(A4[0] - margin, 11 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def _build(body: list) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=18 * mm, bottomMargin=20 * mm,
            title=title, author="Nexus",
        )
        doc.build(_head() + body, onFirstPage=_footer, onLaterPages=_footer)
        return buffer.getvalue()

    lines = (content or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    try:
        return _build(_Renderer(ctx, styles, width).blocks(lines))
    except Exception:
        # Something reportlab could not lay out (e.g. a table row taller than
        # a page). The reader still gets the text, just unformatted.
        plain = [Paragraph(_plain(line) or "&nbsp;", styles.get("body")) for line in lines]
        return _build(plain)
