"""
Invoice PDF transaksi (dipakai member & CMS — satu template).

load_invoice_data(cursor, transaction_id) → dict | None
render_invoice_pdf(data) → bytes (A4)

Angka diambil persis dari kolom transaksi/item (net_amount per baris = dasar
pajak), jadi invoice selalu sama dengan detail di aplikasi.
"""
import io
import json
import os
from datetime import datetime, timedelta

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from app.tasks.nightly_jobs import PENDING_TRANSACTION_TTL_HOURS

LOGO_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "invoice_logo.png")

PRIMARY = colors.HexColor("#6C5CE7")
TEXT = colors.HexColor("#2D3436")
MUTED = colors.HexColor("#7A7F87")
BORDER = colors.HexColor("#E3E5EA")
SOFT = colors.HexColor("#F4F3FE")

STATUS = {
    "paid": ("LUNAS", colors.HexColor("#2E7D32")),
    "pending": ("BELUM DIBAYAR", colors.HexColor("#E65100")),
    "failed": ("DIBATALKAN", colors.HexColor("#C62828")),
    "refunded": ("DIKEMBALIKAN", colors.HexColor("#E65100")),
    "partial": ("SEBAGIAN", colors.HexColor("#E65100")),
}
METHODS = {
    "cash": "Tunai", "qris": "QRIS", "transfer": "Transfer Bank", "card": "Kartu",
    "ewallet": "E-Wallet", "other": "Lainnya",
}
ITEM_TYPES = {
    "product": "Produk", "membership": "Membership", "class_pass": "Paket Kelas",
    "pt_package": "Paket PT", "rental": "Sewa",
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def rp(v) -> str:
    n = round(_num(v))
    s = f"{abs(n):,}".replace(",", ".")
    return f"-Rp {s}" if n < 0 else f"Rp {s}"


def _dt(v, with_time=True) -> str:
    if not v:
        return "-"
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v)
        except ValueError:
            return v
    text = f"{v.day} {MONTHS[v.month - 1]} {v.year}"
    return f"{text}, {v:%H:%M}" if with_time and isinstance(v, datetime) else text


def _json(v, default):
    if v is None or v == "":
        return default
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


def load_invoice_data(cursor, transaction_id: int):
    """Transaksi + item + cabang + pelanggan + identitas gym (settings)."""
    cursor.execute(
        """
        SELECT t.*, b.name AS branch_name, b.code AS branch_code, b.address AS branch_address,
               b.city AS branch_city, b.phone AS branch_phone, b.email AS branch_email,
               cashier.name AS staff_name,
               u.name AS member_name, u.email AS member_email, u.phone AS member_phone
        FROM transactions t
        LEFT JOIN branches b ON b.id = t.branch_id
        LEFT JOIN users cashier ON cashier.id = t.staff_id
        LEFT JOIN users u ON u.id = t.user_id
        WHERE t.id = %s
        """,
        (transaction_id,),
    )
    trx = cursor.fetchone()
    if not trx:
        return None
    cursor.execute(
        """
        SELECT ti.*,
               (SELECT u.name FROM trainers tr JOIN users u ON u.id = tr.user_id
                WHERE tr.id = JSON_UNQUOTE(JSON_EXTRACT(ti.metadata, '$.trainer_id'))) AS trainer_name
        FROM transaction_items ti WHERE ti.transaction_id = %s ORDER BY ti.id
        """,
        (transaction_id,),
    )
    trx["items"] = cursor.fetchall()
    cursor.execute(
        "SELECT `key`, `value` FROM settings WHERE `key` IN "
        "('gym_name', 'gym_address', 'gym_phone', 'gym_email', 'tax_name')"
    )
    trx["settings"] = {r["key"]: r["value"] for r in cursor.fetchall()}
    return trx


def invoice_filename(trx: dict) -> str:
    return f"Invoice-{trx.get('transaction_code') or trx['id']}.pdf"


def _styles():
    base = dict(fontName="Helvetica", fontSize=9, leading=12, textColor=TEXT)
    return {
        "body": ParagraphStyle("body", **base),
        "muted": ParagraphStyle("muted", **{**base, "textColor": MUTED, "fontSize": 8, "leading": 10.5}),
        "bold": ParagraphStyle("bold", **{**base, "fontName": "Helvetica-Bold"}),
        "label": ParagraphStyle("label", **{**base, "fontName": "Helvetica-Bold", "fontSize": 7.5,
                                            "textColor": MUTED, "leading": 10}),
        "title": ParagraphStyle("title", **{**base, "fontName": "Helvetica-Bold", "fontSize": 20,
                                            "leading": 24, "textColor": PRIMARY, "alignment": TA_RIGHT}),
        "right": ParagraphStyle("right", **{**base, "alignment": TA_RIGHT}),
        "right_muted": ParagraphStyle("right_muted", **{**base, "alignment": TA_RIGHT, "textColor": MUTED,
                                                        "fontSize": 8, "leading": 10.5}),
        "right_bold": ParagraphStyle("right_bold", **{**base, "alignment": TA_RIGHT, "fontName": "Helvetica-Bold"}),
    }


def _p(text, style):
    return Paragraph(text, style)


def _esc(v) -> str:
    return escape(str(v)) if v not in (None, "") else ""


def render_invoice_pdf(trx: dict) -> bytes:
    st = _styles()
    settings = trx.get("settings") or {}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
        title=f"Invoice {trx.get('transaction_code') or ''}", author=settings.get("gym_name") or "",
    )
    width = A4[0] - doc.leftMargin - doc.rightMargin
    story = []

    # ── Header: logo + identitas gym | INVOICE + nomor + status ──
    status_label, status_color = STATUS.get(trx.get("payment_status"), ("-", MUTED))
    gym_name = settings.get("gym_name") or ""
    gym_lines = [f"<b>{_esc(gym_name)}</b>" if gym_name else ""]
    if trx.get("branch_name"):
        gym_lines.append(f"Cabang {_esc(trx['branch_name'])}")
    address = trx.get("branch_address") or settings.get("gym_address")
    if address:
        city = trx.get("branch_city")
        gym_lines.append(_esc(address) + (f", {_esc(city)}" if city and city not in address else ""))
    contact = " · ".join(
        x for x in (trx.get("branch_phone") or settings.get("gym_phone"),
                    trx.get("branch_email") or settings.get("gym_email")) if x
    )
    if contact:
        gym_lines.append(_esc(contact))

    left = []
    if os.path.exists(LOGO_PATH):
        logo = Image(LOGO_PATH)
        ratio = logo.imageWidth / float(logo.imageHeight)
        logo.drawHeight = 16 * mm
        logo.drawWidth = 16 * mm * ratio
        logo.hAlign = "LEFT"
        left.append(logo)
        left.append(Spacer(1, 2 * mm))
    left.append(_p("<br/>".join(x for x in gym_lines if x), st["muted"]))

    status_tbl = Table([[_p(f"<font color='white'><b>{status_label}</b></font>",
                            ParagraphStyle("s", parent=st["body"], fontSize=8, alignment=1))]],
                       colWidths=[34 * mm])
    status_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), status_color),
        ("ROUNDEDCORNERS", [3, 3, 3, 3]),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    status_tbl.hAlign = "RIGHT"
    right = [
        _p("INVOICE", st["title"]),
        Spacer(1, 1 * mm),
        _p(f"<b>{_esc(trx.get('transaction_code') or '#' + str(trx['id']))}</b>", st["right"]),
        _p(_dt(trx.get("created_at")), st["right_muted"]),
        Spacer(1, 2 * mm),
        status_tbl,
    ]
    header = Table([[left, right]], colWidths=[width * 0.55, width * 0.45])
    header.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    story += [header, Spacer(1, 6 * mm)]

    # ── Ditagihkan kepada | Info pembayaran ──
    name = trx.get("member_name") or trx.get("customer_name") or "Walk-in Customer"
    bill = [_p("DITAGIHKAN KEPADA", st["label"]), _p(f"<b>{_esc(name)}</b>", st["body"])]
    for line in (trx.get("member_email") or trx.get("customer_email"),
                 trx.get("member_phone") or trx.get("customer_phone")):
        if line:
            bill.append(_p(_esc(line), st["muted"]))
    if not trx.get("user_id"):
        bill.append(_p("Pelanggan walk-in", st["muted"]))

    status = trx.get("payment_status")
    info_rows = [("Tanggal", _dt(trx.get("created_at"))),
                 ("Metode", METHODS.get(trx.get("payment_method"), trx.get("payment_method") or "-"))]
    if status == "paid" or trx.get("paid_at"):
        info_rows.append(("Dibayar", _dt(trx.get("paid_at"))))
    if status == "pending" and trx.get("created_at"):
        deadline = trx["created_at"] + timedelta(hours=PENDING_TRANSACTION_TTL_HOURS)
        info_rows.append(("Bayar sebelum", _dt(deadline)))
    if trx.get("staff_name"):
        info_rows.append(("Kasir", trx["staff_name"]))
    if status == "refunded":
        info_rows.append(("Refund", f"{rp(trx.get('refund_amount'))} · {_dt(trx.get('refunded_at'), False)}"))
    if status == "failed" and trx.get("failure_reason"):
        info_rows.append(("Keterangan", trx["failure_reason"]))
    info = Table(
        [[_p(k, st["muted"]), _p(_esc(v), st["right"])] for k, v in info_rows],
        # Lebar sel dikurangi padding kiri/kanan kotak (2 × 4 mm)
        colWidths=[26 * mm, width * 0.45 - 8 * mm - 26 * mm],
    )
    info.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]))
    parties = Table([[bill, info]], colWidths=[width * 0.55, width * 0.45])
    parties.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), SOFT),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
    ]))
    story += [parties, Spacer(1, 6 * mm)]

    # ── Tabel item ──
    col = [8 * mm, None, 12 * mm, 28 * mm, 26 * mm, 30 * mm]
    col[1] = width - sum(c for c in col if c)
    rows = [[_p("<b>No</b>", st["label"]), _p("<b>ITEM</b>", st["label"]),
             _p("<b>QTY</b>", ParagraphStyle("lc", parent=st["label"], alignment=1)),
             _p("<b>HARGA</b>", ParagraphStyle("lr", parent=st["label"], alignment=TA_RIGHT)),
             _p("<b>DISKON</b>", ParagraphStyle("lr2", parent=st["label"], alignment=TA_RIGHT)),
             _p("<b>JUMLAH</b>", ParagraphStyle("lr3", parent=st["label"], alignment=TA_RIGHT))]]
    for i, it in enumerate(trx.get("items") or [], start=1):
        qty = int(it.get("quantity") or 1)
        gross = _num(it.get("unit_price")) * qty
        net = _num(it.get("net_amount")) if it.get("net_amount") is not None else _num(it.get("subtotal"))
        discount = max(0.0, gross - net)
        sub = [ITEM_TYPES.get(it.get("item_type"), it.get("item_type") or "")]
        if it.get("trainer_name"):
            sub.append(f"Trainer {it['trainer_name']}")
        lines = [f"<b>{_esc(it.get('item_name'))}</b>", f"<font size=7.5 color='#7A7F87'>{_esc(' · '.join(sub))}</font>"]
        for d in _json(it.get("discount_breakdown"), []):
            if _num(d.get("amount")) <= 0:
                continue
            label = (f"Voucher {d.get('code') or ''}" if d.get("type") == "voucher"
                     else "Potongan poin" if d.get("type") == "points"
                     else f"Promo {d.get('name') or ''}" if d.get("type") == "promo"
                     else d.get("name") or "Diskon")
            lines.append(f"<font size=7.5 color='#2E7D32'>{_esc(label)} -{rp(d['amount'])}</font>")
        if _num(it.get("discount_amount")) > 0:
            lines.append(f"<font size=7.5 color='#2E7D32'>Diskon item -{rp(it['discount_amount'])}</font>")
        rows.append([
            _p(str(i), st["muted"]),
            _p("<br/>".join(lines), st["body"]),
            _p(str(qty), ParagraphStyle("c", parent=st["body"], alignment=1)),
            _p(rp(it.get("unit_price")), st["right"]),
            _p(f"-{rp(discount)}" if discount > 0 else "-", st["right_muted"]),
            _p(f"<b>{rp(net)}</b>", st["right"]),
        ])
    items_tbl = Table(rows, colWidths=col, repeatRows=1)
    items_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, PRIMARY),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    story += [items_tbl, Spacer(1, 4 * mm)]

    # ── Ringkasan ──
    breakdown = _json(trx.get("discount_breakdown"), {}) or {}
    promo_names = ", ".join(p.get("name") or "" for p in breakdown.get("promos") or [] if p.get("name"))
    voucher_codes = ", ".join(v.get("code") or "" for v in breakdown.get("vouchers") or [] if v.get("code"))
    promo = _num(trx.get("promo_discount"))
    voucher = _num(trx.get("voucher_discount"))
    points = _num(trx.get("points_discount"))
    manual = max(0.0, _num(trx.get("discount_amount")) - promo - voucher - points)
    summary = [("Subtotal", rp(trx.get("subtotal")), None)]
    if promo > 0:
        summary.append((f"Diskon promo{f' ({promo_names})' if promo_names else ''}", f"-{rp(promo)}", "#2E7D32"))
    if voucher > 0:
        summary.append((f"Diskon voucher{f' ({voucher_codes})' if voucher_codes else ''}", f"-{rp(voucher)}", "#2E7D32"))
    if points > 0:
        summary.append((f"Potongan poin ({int(trx.get('points_used') or 0):,} poin)".replace(",", "."),
                        f"-{rp(points)}", "#2E7D32"))
    if manual > 0:
        summary.append(("Diskon", f"-{rp(manual)}", "#2E7D32"))
    if _num(trx.get("tax_amount")) > 0 or _num(trx.get("service_charge_amount")) > 0:
        summary.append(("Dasar pengenaan pajak", rp(trx.get("subtotal_after_discount")), None))
    if _num(trx.get("tax_amount")) > 0:
        tax_name = settings.get("tax_name") or "Pajak"
        summary.append((f"{tax_name} ({_num(trx.get('tax_percentage')):g}%)", rp(trx.get("tax_amount")), None))
    if _num(trx.get("service_charge_amount")) > 0:
        summary.append((f"Service charge ({_num(trx.get('service_charge_percentage')):g}%)",
                        rp(trx.get("service_charge_amount")), None))

    srows = []
    for label, value, color in summary:
        vs = ParagraphStyle("v", parent=st["right"], textColor=colors.HexColor(color) if color else TEXT)
        srows.append([_p(_esc(label), st["muted"]), _p(value, vs)])
    srows.append([_p("<b>TOTAL</b>", st["bold"]),
                  _p(f"<b>{rp(trx.get('grand_total'))}</b>",
                     ParagraphStyle("t", parent=st["right"], fontSize=12, leading=15, textColor=PRIMARY))])
    if status in ("paid", "refunded"):
        srows.append([_p("Dibayar", st["muted"]), _p(rp(trx.get("paid_amount") or trx.get("grand_total")), st["right"])])
    if status == "refunded":
        srows.append([_p("Dikembalikan", st["muted"]),
                      _p(f"-{rp(trx.get('refund_amount'))}", ParagraphStyle("r", parent=st["right"],
                                                                         textColor=colors.HexColor("#C62828")))])
    sw = 82 * mm
    stbl = Table(srows, colWidths=[sw - 34 * mm, 34 * mm])
    total_row = len(summary)
    stbl.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LINEABOVE", (0, total_row), (-1, total_row), 0.8, PRIMARY),
        ("TOPPADDING", (0, total_row), (-1, total_row), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    wrap = Table([["", stbl]], colWidths=[width - sw, sw])
    wrap.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [wrap, Spacer(1, 8 * mm)]

    # ── Catatan & kaki ──
    notes = (trx.get("notes") or "").strip()
    if notes:
        story += [_p("CATATAN", st["label"]), _p(_esc(notes).replace("\n", "<br/>"), st["body"]), Spacer(1, 5 * mm)]
    story.append(_p(
        "Invoice ini dibuat otomatis oleh sistem dan sah tanpa tanda tangan. "
        f"Dicetak {_dt(datetime.now())}.",
        st["muted"],
    ))

    doc.build(story)
    return buf.getvalue()
