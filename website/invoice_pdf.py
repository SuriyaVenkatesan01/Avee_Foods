"""PDF copy of an order's invoice -- attached to the confirmation email and
offered as a download on the customer's invoice page.

Built with fpdf2's core fonts, which have no rupee glyph, so amounts read
"Rs. 125.00". Shipping a TTF font just for one symbol isn't worth it.
"""
from pathlib import Path

from django.conf import settings
from fpdf import FPDF

GREEN = (31, 77, 43)
GOLD = (224, 161, 6)
MUTED = (110, 120, 105)
LINE = (225, 222, 210)

LOGO = Path(settings.BASE_DIR) / 'static' / 'img' / 'logo-192.png'


def _money(value):
    return f'Rs. {value:,.2f}'


def _latin(text):
    """Core PDF fonts are Latin-1 only; swap anything else for '?'."""
    return str(text or '').replace('—', '-').replace('–', '-') \
        .encode('latin-1', 'replace').decode('latin-1')


class _Invoice(FPDF):
    def footer(self):
        # Keep the email attachment's footer identical to the online A4 invoice.
        footer_height = 20
        self.set_fill_color(*GREEN)
        self.rect(0, self.h - footer_height, self.w, footer_height, style='F')
        self.set_y(self.h - footer_height)
        self.set_font('Helvetica', 'B', 13)
        self.set_text_color(242, 193, 78)
        self.cell(0, footer_height, 'Purity in Every Drop', align='C')


def build_invoice_pdf(order):
    """Return the invoice for `order` as PDF bytes."""
    store = settings.STORE
    pdf = _Invoice(format='A4')
    pdf.set_auto_page_break(auto=True, margin=25)
    pdf.set_margins(15, 15, 15)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    # ---- Header: brand on the left, invoice details on the right ----
    top = pdf.get_y()
    text_x = pdf.l_margin
    if LOGO.exists():
        pdf.image(str(LOGO), x=pdf.l_margin, y=top, w=18, h=18)
        text_x += 22

    pdf.set_xy(text_x, top)
    pdf.set_font('Helvetica', 'B', 16)
    pdf.set_text_color(*GREEN)
    pdf.cell(100, 7, _latin(store['name']), new_x='LEFT', new_y='NEXT')
    pdf.set_font('Helvetica', '', 8)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(95, 4, _latin(store.get('address', '')), new_x='LEFT', new_y='NEXT')
    pdf.cell(95, 4, _latin(f"{store.get('support_phone', '')}  |  {store.get('support_email', '')}"),
             new_x='LEFT', new_y='NEXT')
    ids = [f"FSSAI: {store['fssai_number']}" if store.get('fssai_number') else '',
           f"GSTIN: {store['gst_number']}" if store.get('gst_number') else '']
    pdf.cell(95, 4, _latin('  |  '.join(i for i in ids if i)), new_x='LEFT', new_y='NEXT')
    left_bottom = pdf.get_y()

    pdf.set_xy(pdf.l_margin + width - 70, top)
    pdf.set_font('Helvetica', 'B', 13)
    pdf.set_text_color(*GREEN)
    pdf.cell(70, 7, 'INVOICE', align='R', new_x='LEFT', new_y='NEXT')
    pdf.set_font('Helvetica', '', 9)
    pdf.set_text_color(40, 40, 40)
    for line in (
        f'Invoice no: {order.order_number}',
        f'Date: {order.placed_at:%d/%m/%Y, %I:%M %p}',
        f'Payment: {order.get_payment_status_display()}',
    ):
        pdf.cell(70, 5, _latin(line), align='R', new_x='LEFT', new_y='NEXT')

    pdf.set_y(max(left_bottom, pdf.get_y()) + 3)
    pdf.set_draw_color(*GREEN)
    pdf.set_line_width(0.8)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + width, pdf.get_y())
    pdf.ln(5)

    # ---- Deliver to / shipment, matching the online invoice columns ----
    content_top = pdf.get_y()
    column_width = width / 2 - 5
    pdf.set_font('Helvetica', 'B', 8)
    pdf.set_text_color(*MUTED)
    pdf.cell(column_width, 5, 'DELIVER TO', new_x='LEFT', new_y='NEXT')
    pdf.set_font('Helvetica', 'B', 10)
    pdf.set_text_color(30, 30, 30)
    pdf.cell(column_width, 5, _latin(order.full_name), new_x='LEFT', new_y='NEXT')
    pdf.set_font('Helvetica', '', 9)
    address = [order.address_line1, order.address_line2,
               f'Near {order.landmark}' if order.landmark else '',
               ', '.join(p for p in (order.city, order.district) if p),
               f'{order.state} - {order.pincode}',
               f'Phone: {order.phone}' + (f'  |  {order.email}' if order.email else '')]
    for line in address:
        if line:
            pdf.multi_cell(column_width, 4.6, _latin(line), new_x='LMARGIN', new_y='NEXT')
    left_bottom = pdf.get_y()

    shipment_x = pdf.l_margin + width / 2 + 5
    pdf.set_xy(shipment_x, content_top)
    pdf.set_font('Helvetica', 'B', 8)
    pdf.set_text_color(*MUTED)
    pdf.cell(column_width, 5, 'SHIPMENT', new_x='LEFT', new_y='NEXT')
    pdf.set_font('Helvetica', '', 9)
    pdf.set_text_color(30, 30, 30)
    shipment_lines = []
    if order.courier_name:
        shipment_lines.append(f'Courier: {order.courier_name}')
    if order.tracking_number:
        shipment_lines.append(f'Tracking: {order.tracking_number}')
    if order.expected_delivery:
        shipment_lines.append(f'Expected: {order.expected_delivery:%d %b %Y}')
    if order.delivery_notes:
        shipment_lines.append(order.delivery_notes)
    if not order.courier_name and not order.tracking_number:
        shipment_lines.append('Not dispatched yet.')
    for line in shipment_lines:
        pdf.set_x(shipment_x)
        pdf.multi_cell(column_width, 4.6, _latin(line), new_x='LMARGIN', new_y='NEXT')
    right_bottom = pdf.get_y()
    pdf.set_y(max(left_bottom, right_bottom) + 5)

    # ---- Items ----
    cols = [(width * .07, '#', 'C'), (width * .35, 'Product', 'L'),
            (width * .14, 'Pack', 'L'), (width * .16, 'Rate', 'R'),
            (width * .08, 'Qty', 'C'), (width * .20, 'Amount', 'R')]
    pdf.set_fill_color(*GREEN)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font('Helvetica', 'B', 9)
    for w, label, align in cols:
        pdf.cell(w, 8, label, align=align, fill=True)
    pdf.ln()

    pdf.set_text_color(30, 30, 30)
    pdf.set_font('Helvetica', '', 9)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.2)
    for i, item in enumerate(order.items.all(), start=1):
        values = [str(i), item.product_name, item.variant_label,
                  _money(item.unit_price), str(item.quantity), _money(item.line_total)]
        for (w, _, align), value in zip(cols, values):
            pdf.cell(w, 8, _latin(value), align=align, border='B')
        pdf.ln()

    # ---- Totals ----
    pdf.ln(3)
    label_w, value_w = 40, 32
    x = pdf.l_margin + width - label_w - value_w
    rows = [('Subtotal', order.subtotal),
            ('Delivery', order.shipping_fee)]
    if order.discount:
        rows.append(('Discount', -order.discount))
    pdf.set_font('Helvetica', '', 9)
    for label, value in rows:
        pdf.set_x(x)
        pdf.cell(label_w, 6, label)
        pdf.cell(value_w, 6, 'FREE' if label == 'Delivery' and not value else _money(value),
                 align='R', new_x='LMARGIN', new_y='NEXT')

    pdf.set_x(x)
    pdf.set_draw_color(*GREEN)
    pdf.set_line_width(0.5)
    pdf.line(x, pdf.get_y() + 1, x + label_w + value_w, pdf.get_y() + 1)
    pdf.ln(2)
    pdf.set_x(x)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.set_text_color(*GREEN)
    pdf.cell(label_w, 8, 'Total')
    pdf.cell(value_w, 8, _money(order.total), align='R', new_x='LMARGIN', new_y='NEXT')

    return bytes(pdf.output())


def invoice_filename(order):
    return f'Avee-Foods-Invoice-{order.order_number}.pdf'
