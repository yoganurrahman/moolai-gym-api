"""
Dokumen legal (Syarat & Ketentuan, Disclaimer): isi HTML di settings →
PDF A4 (reportlab).

HTML yang didukung (cukup untuk dokumen legal yang diketik admin):
  h1 h2 h3 p br hr ul ol li b strong i em u a
Tag lain diabaikan (isinya tetap ditampilkan sebagai teks).
"""
import io
import os
from datetime import datetime
from html.parser import HTMLParser
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Image, Paragraph, SimpleDocTemplate, Spacer

LOGO_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "invoice_logo.png")

# doc → (key settings, judul)
LEGAL_DOCS = {
    "terms": ("legal_terms_html", "Syarat & Ketentuan"),
    "disclaimer": ("legal_disclaimer_html", "Disclaimer"),
}

PRIMARY = colors.HexColor("#6C5CE7")
TEXT = colors.HexColor("#2D3436")
MUTED = colors.HexColor("#7A7F87")
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
          "September", "Oktober", "November", "Desember"]

_BASE = dict(fontName="Helvetica", fontSize=10, leading=15, textColor=TEXT)
STYLES = {
    "h1": ParagraphStyle("h1", **{**_BASE, "fontName": "Helvetica-Bold", "fontSize": 17, "leading": 22,
                                   "textColor": PRIMARY, "spaceAfter": 6}),
    "h2": ParagraphStyle("h2", **{**_BASE, "fontName": "Helvetica-Bold", "fontSize": 12.5, "leading": 17,
                                   "spaceBefore": 8, "spaceAfter": 3}),
    "h3": ParagraphStyle("h3", **{**_BASE, "fontName": "Helvetica-Bold", "fontSize": 11, "leading": 15,
                                   "spaceBefore": 6, "spaceAfter": 2}),
    "p": ParagraphStyle("p", **{**_BASE, "spaceAfter": 6}),
    "li": ParagraphStyle("li", **{**_BASE, "leftIndent": 14, "bulletIndent": 3, "spaceAfter": 2}),
    "muted": ParagraphStyle("muted", **{**_BASE, "fontSize": 8.5, "leading": 12, "textColor": MUTED}),
}
_INLINE = {"b": "b", "strong": "b", "i": "i", "em": "i", "u": "u"}
_BLOCKS = {"h1", "h2", "h3", "p", "li", "div"}


def version_of(row: dict) -> str:
    """Versi dokumen dari waktu terakhir diubah (settings)."""
    ts = row.get("updated_at") or row.get("created_at")
    return ts.strftime("%Y%m%d%H%M%S") if ts else "0"


def updated_label(row: dict) -> str:
    ts = row.get("updated_at") or row.get("created_at")
    return f"{ts.day} {MONTHS[ts.month - 1]} {ts.year}" if ts else "-"


class _Converter(HTMLParser):
    """HTML sederhana → flowables reportlab."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.flow = []
        self.buf = []          # markup paragraf yang sedang dibangun
        self.block = None      # tag blok aktif (p/h1/li/...)
        self.lists = []        # stack [jenis, nomor]
        self.open_inline = []
        self.skip = 0          # di dalam <script>/<style>: isi diabaikan

    def _flush(self):
        text = "".join(self.buf).strip()
        self.buf = []
        if not text:
            return
        # Tutup tag inline yang belum ditutup supaya markup reportlab valid
        for tag in reversed(self.open_inline):
            text += f"</{tag}>"
        if self.block == "li" and self.lists:
            kind = self.lists[-1]
            kind[1] += 1
            bullet = f"{kind[1]}." if kind[0] == "ol" else "•"
            indent = 14 * len(self.lists)
            style = ParagraphStyle("li_n", parent=STYLES["li"], leftIndent=indent, bulletIndent=indent - 11)
            self.flow.append(Paragraph(text, style, bulletText=bullet))
        else:
            self.flow.append(Paragraph(text, STYLES.get(self.block or "p", STYLES["p"])))
        # Inline yang masih terbuka dibuka ulang di paragraf berikutnya
        self.buf = [f"<{t}>" for t in self.open_inline]

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in _BLOCKS:
            self._flush()
            self.block = "p" if tag == "div" else tag
        elif tag in ("ul", "ol"):
            self._flush()
            self.lists.append([tag, 0])
        elif tag == "br":
            self.buf.append("<br/>")
        elif tag == "hr":
            self._flush()
            self.flow.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#E3E5EA"),
                                        spaceBefore=4, spaceAfter=8))
        elif tag in _INLINE:
            self.buf.append(f"<{_INLINE[tag]}>")
            self.open_inline.append(_INLINE[tag])
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            if href.startswith(("http://", "https://", "mailto:", "tel:")):
                self.buf.append(f'<link href="{escape(href, {chr(34): "&quot;"})}" color="#6C5CE7"><u>')
                self.open_inline += ["link", "u"]

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCKS:
            self._flush()
            self.block = None
        elif tag in ("ul", "ol"):
            self._flush()
            if self.lists:
                self.lists.pop()
        elif tag in _INLINE and _INLINE[tag] in self.open_inline:
            self._close_inline(_INLINE[tag])
        elif tag == "a" and "link" in self.open_inline:
            self._close_inline("u")
            self._close_inline("link")

    def _close_inline(self, name):
        idx = len(self.open_inline) - 1 - self.open_inline[::-1].index(name)
        for t in reversed(self.open_inline[idx:]):
            self.buf.append(f"</{t}>")
        reopen = self.open_inline[idx + 1:]
        self.open_inline = self.open_inline[:idx]
        for t in reopen:
            self.buf.append(f"<{t}>")
            self.open_inline.append(t)

    def handle_data(self, data):
        if self.skip:
            return
        if not data:
            return
        # Rapatkan spasi/baris baru seperti browser, tapi pertahankan spasi
        # di tepi supaya "kata <b>tebal</b>" tidak menempel
        text = " ".join(data.split())
        if data[:1].isspace():
            text = " " + text
        if data[-1:].isspace() and text.strip():
            text += " "
        self.buf.append(escape(text or " "))

    def close(self):
        super().close()
        self._flush()
        return self.flow


def html_to_flowables(html: str):
    conv = _Converter()
    conv.feed(html or "")
    return conv.close()


def render_legal_pdf(title: str, html: str, *, gym_name: str = "", updated: str = "") -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
        title=title, author=gym_name,
    )
    story = []
    if os.path.exists(LOGO_PATH):
        logo = Image(LOGO_PATH)
        ratio = logo.imageWidth / float(logo.imageHeight)
        logo.drawHeight = 12 * mm
        logo.drawWidth = 12 * mm * ratio
        logo.hAlign = "LEFT"
        story += [logo, Spacer(1, 3 * mm)]
    meta = " · ".join(x for x in (gym_name, f"Berlaku sejak {updated}" if updated else "") if x)
    if meta:
        story += [Paragraph(escape(meta), STYLES["muted"]), Spacer(1, 4 * mm)]

    body = html_to_flowables(html)
    story += body or [Paragraph(f"{escape(title)} belum tersedia.", STYLES["p"])]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(d.leftMargin, 10 * mm, title)
        canvas.drawRightString(A4[0] - d.rightMargin, 10 * mm, f"Halaman {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def load_legal(cursor, doc: str):
    """Baris settings dokumen + nama gym; None bila doc tidak dikenal."""
    if doc not in LEGAL_DOCS:
        return None
    key, title = LEGAL_DOCS[doc]
    cursor.execute("SELECT `value`, created_at, updated_at FROM settings WHERE `key` = %s", (key,))
    row = cursor.fetchone() or {"value": "", "created_at": None, "updated_at": None}
    cursor.execute("SELECT `value` FROM settings WHERE `key` = 'gym_name'")
    gym = cursor.fetchone()
    return {
        "doc": doc,
        "key": key,
        "title": title,
        "html": row.get("value") or "",
        "version": version_of(row),
        "updated_label": updated_label(row),
        "updated_at": (row.get("updated_at") or row.get("created_at") or datetime.now()).isoformat()
        if (row.get("updated_at") or row.get("created_at")) else None,
        "gym_name": (gym or {}).get("value") or "",
    }
