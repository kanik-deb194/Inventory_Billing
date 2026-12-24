"""
PDF documents made on the server with ReportLab (no browser print dialog).

    invoice_pdf(invoice)                -> bytes
    purchase_order_pdf(reorder)         -> bytes   (attached to the supplier email)
    sales_report_pdf(...)               -> bytes
    stock_summary_pdf(...)              -> bytes
    best_sellers_pdf(...)               -> bytes
    pdf_response(data, filename)        -> HttpResponse that downloads the file

All documents share one look: logo header, green palette, page numbers.
A small font with the Taka sign (static/fonts) is embedded so money shows as ৳.
"""

import io
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import escape
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

# ---------------------------------------------------------------------------
# Look and feel
# ---------------------------------------------------------------------------
FOREST = colors.HexColor("#455230")
MOSS = colors.HexColor("#637545")
SAGE = colors.HexColor("#9BA685")
CREAM = colors.HexColor("#EBEBD8")
PAPER = colors.HexColor("#F7F6E9")
INK = colors.HexColor("#2E3820")
MUTED = colors.HexColor("#6B7653")
DANGER = colors.HexColor("#B4483C")
WARN = colors.HexColor("#C08A2E")

_FONTS_READY = False
REGULAR, BOLD, TAKA_FONT = "Helvetica", "Helvetica-Bold", "Helvetica"


def _register_fonts():
    """Use the bundled FreeSans (has ৳). Falls back to Helvetica + 'Tk' if the files are missing."""
    global _FONTS_READY, REGULAR, BOLD, TAKA_FONT
    if _FONTS_READY:
        return
    _FONTS_READY = True
    regular, bold = finders.find("fonts/FreeSans.ttf"), finders.find("fonts/FreeSansBold.ttf")
    if regular and bold:
        try:
            pdfmetrics.registerFont(TTFont("StockSans", regular))
            pdfmetrics.registerFont(TTFont("StockSans-Bold", bold))
            pdfmetrics.registerFontFamily("StockSans", normal="StockSans", bold="StockSans-Bold",
                                          italic="StockSans", boldItalic="StockSans-Bold")
            REGULAR, BOLD, TAKA_FONT = "StockSans", "StockSans-Bold", "StockSans"
        except Exception:  # a broken font file must never break a download
            pass
    # StockTaka: only the ৳ sign, drawn as tall as the digits (the usual ৳ looks tiny next to numbers).
    taka_file = finders.find("fonts/StockTaka.ttf")
    if taka_file and REGULAR == "StockSans":
        try:
            pdfmetrics.registerFont(TTFont("StockTaka", taka_file))
            TAKA_FONT = "StockTaka"
        except Exception:
            pass


def taka():
    """The currency sign as Paragraph markup, in the StockTaka font (a ৳ as tall as the digits)."""
    if TAKA_FONT in ("StockTaka", "StockSans"):
        return f'<font name="{TAKA_FONT}">{escape(settings.CURRENCY)}</font>'
    return "Tk "


def money(value, sign=True):
    value = Decimal(value or 0).quantize(Decimal("0.01"))
    text = f"{value:,.2f}"
    return f"{taka()}{text}" if sign else text


def plain_money(value):
    """Money for chart labels (plain text, no markup)."""
    return f"{Decimal(value or 0):,.0f}"


def _styles():
    _register_fonts()
    base = dict(fontName=REGULAR, textColor=INK, fontSize=9.5, leading=13)
    return {
        "body": ParagraphStyle("body", **base),
        "small": ParagraphStyle("small", **{**base, "fontSize": 8, "leading": 11, "textColor": MUTED}),
        "label": ParagraphStyle("label", **{**base, "fontName": BOLD, "fontSize": 7.5, "leading": 10, "textColor": MUTED}),
        "strong": ParagraphStyle("strong", **{**base, "fontName": BOLD}),
        "right": ParagraphStyle("right", **{**base, "alignment": TA_RIGHT}),
        "right_strong": ParagraphStyle("right_strong", **{**base, "alignment": TA_RIGHT, "fontName": BOLD}),
        "th": ParagraphStyle("th", **{**base, "fontName": BOLD, "fontSize": 8, "textColor": colors.white}),
        "th_right": ParagraphStyle("th_right", **{**base, "fontName": BOLD, "fontSize": 8, "textColor": colors.white, "alignment": TA_RIGHT}),
        "title": ParagraphStyle("title", **{**base, "fontName": BOLD, "fontSize": 20, "leading": 24, "alignment": TA_RIGHT, "textColor": FOREST}),
        "subtitle": ParagraphStyle("subtitle", **{**base, "fontSize": 9, "alignment": TA_RIGHT, "textColor": MUTED}),
        "h2": ParagraphStyle("h2", **{**base, "fontName": BOLD, "fontSize": 12, "leading": 16, "textColor": FOREST, "spaceBefore": 6, "spaceAfter": 6}),
        "big": ParagraphStyle("big", **{**base, "fontName": BOLD, "fontSize": 14, "leading": 18, "alignment": TA_RIGHT, "textColor": FOREST}),
        "brand": ParagraphStyle("brand", **{**base, "fontName": BOLD, "fontSize": 18, "leading": 21, "alignment": TA_LEFT}),
    }


def P(text, style):
    return Paragraph(text, style)


def esc(value):
    return escape(str(value if value is not None else ""))


# ---------------------------------------------------------------------------
# Page frame
# ---------------------------------------------------------------------------
def _header(styles, title, subtitle_lines):
    logo_path = finders.find("images/logo-mark-256.png")
    logo = Image(logo_path, width=17 * mm, height=17 * mm) if logo_path else Spacer(17 * mm, 17 * mm)
    shop = [
        P(f'<font color="#455230">Stock</font><font color="#637545">Ease</font>', styles["brand"]),
        P(esc(settings.SHOP_ADDRESS), styles["small"]),
        P(" · ".join(x for x in [esc(settings.SHOP_PHONE), esc(getattr(settings, "SHOP_EMAIL", ""))] if x), styles["small"]),
    ]
    right = [P(esc(title), styles["title"])] + [P(line, styles["subtitle"]) for line in subtitle_lines]
    table = Table([[logo, shop, right]], colWidths=[20 * mm, 78 * mm, None])
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, 0), 2, MOSS),
    ]))
    return table


def _on_page(canvas, doc):
    width, height = A4
    canvas.saveState()
    # Soft brand band at the top and a footer with page numbers.
    canvas.setFillColor(CREAM)
    canvas.rect(0, height - 8 * mm, width, 8 * mm, stroke=0, fill=1)
    canvas.setFillColor(MOSS)
    canvas.rect(0, height - 8 * mm, width * 0.35, 8 * mm, stroke=0, fill=1)
    canvas.setFont(REGULAR, 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(15 * mm, 10 * mm, f"Generated by {settings.SITE_NAME} on {timezone.localtime():%d %b %Y, %H:%M}")
    canvas.drawRightString(width - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.setStrokeColor(SAGE)
    canvas.setLineWidth(0.5)
    canvas.line(15 * mm, 14 * mm, width - 15 * mm, 14 * mm)
    canvas.restoreState()


def _build(story, title):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=16 * mm, bottomMargin=20 * mm,
        title=title, author=settings.SITE_NAME, creator=settings.SITE_NAME,
    )
    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buffer.getvalue()


def _data_table(header, rows, col_widths, right_cols=(), total_row=None, styles=None):
    """A striped table. header/rows are lists of strings (markup allowed)."""
    styles = styles or _styles()
    data = [[P(h, styles["th_right"] if i in right_cols else styles["th"]) for i, h in enumerate(header)]]
    for row in rows:
        data.append([P(str(c), styles["right"] if i in right_cols else styles["body"]) for i, c in enumerate(row)])
    if total_row:
        data.append([P(str(c), styles["right_strong"] if i in right_cols else styles["strong"]) for i, c in enumerate(total_row)])
    table = Table(data, colWidths=col_widths, repeatRows=1)
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), FOREST),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#D9D9C2")),
    ]
    for r in range(1, len(rows) + 1):
        if r % 2 == 0:
            commands.append(("BACKGROUND", (0, r), (-1, r), PAPER))
    if total_row:
        commands += [("BACKGROUND", (0, -1), (-1, -1), CREAM), ("LINEABOVE", (0, -1), (-1, -1), 1.2, FOREST)]
    if not rows:
        data.append([P("Nothing to show.", styles["small"])] + [""] * (len(header) - 1))
        table = Table(data, colWidths=col_widths, repeatRows=1)
        commands.append(("SPAN", (0, 1), (-1, 1)))
    table.setStyle(TableStyle(commands))
    return table


def _summary_boxes(items, styles):
    """Row of small boxes: [(label, value_markup), ...]."""
    cells = [[P(esc(label).upper(), styles["label"]), P(value, styles["big"])] for label, value in items]
    table = Table([[Table([[c[0]], [c[1]]], colWidths=[None]) for c in cells]], colWidths=[None] * len(cells))
    table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0, colors.white),
        ("BACKGROUND", (0, 0), (-1, -1), PAPER),
        ("LINEAFTER", (0, 0), (-2, -1), 1, colors.white),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def pdf_response(data, filename):
    response = HttpResponse(data, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------------------
# Invoice
# ---------------------------------------------------------------------------
def invoice_pdf(invoice):
    s = _styles()
    customer = invoice.customer
    cashier = invoice.cashier
    story = [
        _header(s, "INVOICE", [f"No. <b>{esc(invoice.number)}</b>", f"{timezone.localtime(invoice.created_at):%d %b %Y, %H:%M}"]),
        Spacer(1, 8 * mm),
    ]
    billed = [P("BILLED TO", s["label"]), P(esc(customer.name if customer else "Walk-in customer"), s["strong"])]
    if customer and customer.phone:
        billed.append(P(esc(customer.phone), s["body"]))
    if customer and customer.email:
        billed.append(P(esc(customer.email), s["body"]))
    served = [P("SERVED BY", s["label"]), P(esc(cashier.get_full_name() or cashier.get_username()), s["strong"]),
              P(esc(cashier.get_role_display()), s["small"])]
    parties = Table([[billed, served]], colWidths=[None, 60 * mm])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [parties, Spacer(1, 6 * mm)]

    rows = []
    for i, item in enumerate(invoice.items.all(), start=1):
        name = esc(item.product_name or (item.product.name if item.product else ""))
        if item.expiry_percent:
            name += f" ({item.expiry_percent}% off, near expiry)"
        rows.append([i, name,
                     money(item.unit_price), item.quantity, money(item.line_total)])
    story.append(_data_table(["#", "Item", "Unit price", "Qty", "Amount"], rows,
                             [10 * mm, None, 32 * mm, 18 * mm, 34 * mm], right_cols=(2, 3, 4), styles=s))
    story.append(Spacer(1, 5 * mm))

    voucher_rows = []
    if invoice.voucher:
        label = f"Voucher: {esc(invoice.voucher.name)} ({invoice.voucher_percent}%)"
        voucher_rows = [[P(label, s["body"]), P("−" + money(invoice.voucher_discount), s["right"])]]
    totals = Table([
        [P("Subtotal", s["body"]), P(money(invoice.subtotal), s["right"])],
        [P("Discount", s["body"]), P("−" + money(invoice.manual_discount), s["right"])],
        *voucher_rows,
        [P("<b>Total</b>", s["strong"]), P(money(invoice.total), s["big"])],
    ], colWidths=[35 * mm, 40 * mm], hAlign="RIGHT")
    totals.setStyle(TableStyle([
        ("LINEABOVE", (0, -1), (-1, -1), 1.4, FOREST), ("BACKGROUND", (0, -1), (-1, -1), CREAM),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(KeepTogether([totals]))
    if invoice.notes:
        story += [Spacer(1, 6 * mm), P("NOTES", s["label"]), P(esc(invoice.notes), s["body"])]
    story += [Spacer(1, 12 * mm),
              P("Thank you for shopping with us! Please keep this invoice for returns and warranty.", s["small"])]
    return _build(story, f"Invoice {invoice.number}")


# ---------------------------------------------------------------------------
# Purchase order (reorder) — attached to the supplier email
# ---------------------------------------------------------------------------
def reorder_reference(reorder):
    return f"PO-{reorder.pk:05d}"


def purchase_order_context(reorder):
    product = reorder.product
    unit_cost = product.cost_price or Decimal("0")
    created = timezone.localtime(reorder.created_at) if reorder.created_at else timezone.localtime()
    return {
        "reference": reorder_reference(reorder),
        "product": product,
        "supplier": reorder.supplier,
        "quantity": reorder.quantity,
        "unit_cost": unit_cost,
        "estimated_total": unit_cost * reorder.quantity,
        "stock_now": product.quantity,
        "reorder_level": product.reorder_level,
        "created": created,
        "deliver_by": (created + timedelta(days=getattr(settings, "REORDER_LEAD_DAYS", 3))).date(),
    }


def purchase_order_pdf(reorder):
    s = _styles()
    c = purchase_order_context(reorder)
    supplier = c["supplier"]
    story = [
        _header(s, "PURCHASE ORDER", [f"Ref. <b>{c['reference']}</b>", f"{c['created']:%d %b %Y}"]),
        Spacer(1, 8 * mm),
    ]
    to = [P("SUPPLIER", s["label"])]
    if supplier:
        to.append(P(esc(supplier.name), s["strong"]))
        if supplier.contact_person:
            to.append(P(f"Attn: {esc(supplier.contact_person)}", s["body"]))
        for line in (supplier.address or "").splitlines():
            if line.strip():
                to.append(P(esc(line), s["body"]))
        contact = " · ".join(esc(x) for x in [supplier.phone, supplier.email] if x)
        if contact:
            to.append(P(contact, s["small"]))
    else:
        to.append(P("No supplier set", s["strong"]))
    ship = [P("DELIVER TO", s["label"]), P(esc(settings.SITE_NAME), s["strong"]), P(esc(settings.SHOP_ADDRESS), s["body"]),
            P(esc(settings.SHOP_PHONE), s["small"]),
            Spacer(1, 3 * mm), P("PLEASE DELIVER BY", s["label"]), P(f"{c['deliver_by']:%d %b %Y}", s["strong"])]
    parties = Table([[to, ship]], colWidths=[None, 65 * mm])
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [parties, Spacer(1, 6 * mm)]

    product = c["product"]
    rows = [[esc(product.sku), esc(product.name), c["quantity"], money(c["unit_cost"]), money(c["estimated_total"])]]
    story.append(_data_table(["SKU", "Item", "Qty", "Unit cost", "Est. total"], rows,
                             [28 * mm, None, 18 * mm, 30 * mm, 34 * mm], right_cols=(2, 3, 4),
                             total_row=["", "", "", "Total", money(c["estimated_total"])], styles=s))
    story += [
        Spacer(1, 6 * mm),
        P("WHY THIS ORDER", s["label"]),
        P(f"Our stock of <b>{esc(product.name)}</b> is down to <b>{c['stock_now']}</b> units "
          f"(reorder level {c['reorder_level']}). This order was created "
          f"{'automatically by our auto-reorder system' if reorder.auto_created else 'by our manager'}.", s["body"]),
        Spacer(1, 4 * mm),
        P("Please confirm the delivery date and price by replying to the email, and quote the reference "
          f"<b>{c['reference']}</b> on your delivery note and bill.", s["body"]),
    ]
    return _build(story, f"Purchase order {c['reference']}")


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def _sales_chart(chart_data, width=180 * mm, height=62 * mm):
    drawing = Drawing(width, height)
    if not chart_data:
        return drawing
    values = [float(d["value"]) for d in chart_data]
    chart = HorizontalLineChart()
    chart.x, chart.y = 14 * mm, 10 * mm
    chart.width, chart.height = width - 18 * mm, height - 16 * mm
    chart.data = [values]
    chart.joinedLines = 1
    chart.lines[0].strokeColor = MOSS
    chart.lines[0].strokeWidth = 2
    chart.valueAxis.valueMin = 0
    top = max(values) or 1
    step = _nice_step(top / 4)
    chart.valueAxis.valueMax = step * 4 if step * 4 >= top else step * 5
    chart.valueAxis.valueStep = step
    chart.valueAxis.labels.fontName = REGULAR
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labels.fillColor = MUTED
    chart.valueAxis.labelTextFormat = lambda v: plain_money(v)
    chart.valueAxis.gridStrokeColor = colors.HexColor("#E1E1CC")
    chart.valueAxis.visibleGrid = 1
    chart.valueAxis.strokeColor = SAGE
    chart.categoryAxis.strokeColor = SAGE
    every = max(1, len(chart_data) // 8)
    chart.categoryAxis.categoryNames = [d["label"] if i % every == 0 else "" for i, d in enumerate(chart_data)]
    chart.categoryAxis.labels.fontName = REGULAR
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.fillColor = MUTED
    drawing.add(chart)
    return drawing


def _bar_chart(labels, values, width=180 * mm, height=60 * mm):
    drawing = Drawing(width, height)
    if not values:
        return drawing
    chart = VerticalBarChart()
    chart.x, chart.y = 14 * mm, 14 * mm
    chart.width, chart.height = width - 18 * mm, height - 20 * mm
    chart.data = [[float(v) for v in values]]
    chart.bars[0].fillColor = MOSS
    chart.bars[0].strokeColor = None
    chart.barSpacing = 2
    chart.valueAxis.valueMin = 0
    chart.valueAxis.labels.fontName = REGULAR
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labels.fillColor = MUTED
    chart.valueAxis.labelTextFormat = lambda v: plain_money(v)
    chart.valueAxis.gridStrokeColor = colors.HexColor("#E1E1CC")
    chart.valueAxis.visibleGrid = 1
    chart.valueAxis.strokeColor = SAGE
    chart.categoryAxis.categoryNames = [(label[:14] + "…") if len(label) > 15 else label for label in labels]
    chart.categoryAxis.labels.fontName = REGULAR
    chart.categoryAxis.labels.fontSize = 6.5
    chart.categoryAxis.labels.angle = 25 if len(labels) > 5 else 0
    chart.categoryAxis.labels.boxAnchor = "ne" if len(labels) > 5 else "n"
    chart.categoryAxis.labels.fillColor = MUTED
    chart.categoryAxis.strokeColor = SAGE
    drawing.add(chart)
    return drawing


def _nice_step(raw):
    if raw <= 0:
        return 1
    magnitude = 10 ** (len(str(int(raw))) - 1)
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * magnitude:
            return m * magnitude
    return 10 * magnitude


def sales_report_pdf(date_from, date_to, invoices, totals, chart_data):
    s = _styles()
    story = [
        _header(s, "SALES REPORT", [f"{date_from:%d %b %Y} – {date_to:%d %b %Y}"]),
        Spacer(1, 6 * mm),
        _summary_boxes([("Revenue", money(totals["revenue"])), ("Invoices", str(totals["count"])),
                        ("Average sale", money(totals["average"]))], s),
        Spacer(1, 6 * mm),
        P("Revenue per day", s["h2"]),
        _sales_chart(chart_data),
        Spacer(1, 4 * mm),
        P("Invoices", s["h2"]),
    ]
    rows = []
    for inv in invoices[:500]:
        rows.append([esc(inv.number), f"{timezone.localtime(inv.created_at):%d %b %Y %H:%M}",
                     esc(inv.customer.name if inv.customer else "Walk-in"),
                     esc(inv.cashier.get_full_name() or inv.cashier.get_username()), money(inv.total)])
    story.append(_data_table(["Invoice", "Date", "Customer", "Cashier", "Total"], rows,
                             [26 * mm, 34 * mm, None, 36 * mm, 30 * mm], right_cols=(4,),
                             total_row=["", "", "", "Total", money(totals["revenue"])], styles=s))
    if totals["count"] > 500:
        story.append(P(f"Showing the latest 500 of {totals['count']} invoices. Use Excel export for all rows.", s["small"]))
    return _build(story, "Sales report")


def stock_summary_pdf(summary, by_category, low_stock):
    s = _styles()
    story = [
        _header(s, "STOCK SUMMARY", [f"{timezone.localdate():%d %b %Y}"]),
        Spacer(1, 6 * mm),
        _summary_boxes([("Products", str(summary["total_products"])), ("Units in stock", f"{summary['total_units']:,}"),
                        ("Stock value", money(summary["stock_value"])), ("Low / out", f"{summary['low_stock_count']} / {summary['out_of_stock_count']}")], s),
        Spacer(1, 6 * mm),
        P("Stock value by category", s["h2"]),
        _bar_chart([row["name"] or "Uncategorised" for row in by_category], [row["value"] for row in by_category]),
        Spacer(1, 2 * mm),
        _data_table(["Category", "Products", "Units", "Stock value"],
                    [[esc(r["name"] or "Uncategorised"), r["products"], f"{r['units']:,}", money(r["value"])] for r in by_category],
                    [None, 26 * mm, 26 * mm, 38 * mm], right_cols=(1, 2, 3),
                    total_row=["Total", summary["total_products"], f"{summary['total_units']:,}", money(summary["stock_value"])], styles=s),
        Spacer(1, 6 * mm),
        P("Needs restocking", s["h2"]),
        _data_table(["SKU", "Product", "Supplier", "In stock", "Reorder at"],
                    [[esc(p.sku), esc(p.name), esc(p.supplier.name if p.supplier else "—"),
                      f'<font color="#B4483C"><b>{p.quantity}</b></font>' if p.quantity == 0 else p.quantity, p.reorder_level]
                     for p in low_stock],
                    [26 * mm, None, 44 * mm, 20 * mm, 22 * mm], right_cols=(3, 4), styles=s),
    ]
    return _build(story, "Stock summary")


def best_sellers_pdf(items, period_label):
    s = _styles()
    story = [
        _header(s, "BEST SELLERS", [esc(period_label)]),
        Spacer(1, 6 * mm),
        P("Units sold", s["h2"]),
        _bar_chart([r["product_name"] for r in items], [r["total_qty"] for r in items]),
        Spacer(1, 2 * mm),
        _data_table(["#", "Product", "Units sold", "Revenue"],
                    [[i, esc(r["product_name"]), r["total_qty"], money(r["total_revenue"])] for i, r in enumerate(items, 1)],
                    [10 * mm, None, 28 * mm, 38 * mm], right_cols=(2, 3), styles=s),
    ]
    return _build(story, "Best sellers")


__all__ = [
    "invoice_pdf", "purchase_order_pdf", "purchase_order_context", "reorder_reference", "sales_report_pdf",
    "stock_summary_pdf", "best_sellers_pdf", "pdf_response",
]
