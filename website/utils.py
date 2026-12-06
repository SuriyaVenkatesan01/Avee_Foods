"""Small helpers shared by the checkout and payment views."""

import hashlib
import logging
import re
import secrets
import string
from decimal import Decimal
from io import BytesIO
from urllib.parse import quote, urlsplit

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, send_mail
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse

logger = logging.getLogger(__name__)


def upi_payment_uri(order):
    """Build a `upi://pay` deep link that opens GPay / PhonePe / Paytm.

    Tapping this on a phone pre-fills the payee, amount and order number, so
    the customer cannot pay the wrong amount to the wrong VPA by accident.
    """
    cfg = settings.STORE
    params = {
        'pa': cfg['upi_id'],
        'pn': cfg['upi_payee'],
        'am': f'{order.total:.2f}',
        'cu': 'INR',
        'tn': f'Avee Foods order {order.order_number}',
        'tr': order.order_number,
    }
    query = '&'.join(f'{k}={quote(str(v))}' for k, v in params.items())
    return f'upi://pay?{query}'


def upi_qr_svg(uri):
    """Render `uri` as an inline SVG QR code the customer can scan.

    Returns an empty string when the optional `qrcode` package is missing so a
    fresh deployment shows the UPI ID and the deep link instead of erroring.
    """
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ''

    img = qrcode.make(
        uri,
        image_factory=qrcode.image.svg.SvgPathImage,
        box_size=10,
        border=2,
    )
    buffer = BytesIO()
    img.save(buffer)
    svg = buffer.getvalue().decode('utf-8')

    # Drop the XML prolog (invalid inside HTML) and the fixed mm size so the
    # QR scales to whatever box the payment page gives it.
    svg = svg.split('?>', 1)[-1].strip()
    return re.sub(r'(width|height)="[\d.]+mm"',
                  lambda m: m.group(1) + '="100%"', svg, count=2)


def build_order_from_cart(order, cart):
    """Freeze cart lines onto the order and lock in the totals.

    Prices are copied, not referenced, so a later price change never rewrites
    an order the customer already paid for.
    """
    from .models import OrderItem  # local import avoids a circular import

    items = []
    for line in cart.line_items:
        variant = line.variant
        items.append(OrderItem(
            order=order,
            variant=variant,
            product=variant.product,
            product_name=variant.product.name,
            variant_label=variant.label,
            sku=variant.sku,
            unit_price=variant.price,
            quantity=line.quantity,
            line_total=variant.price * line.quantity,
        ))
    OrderItem.objects.bulk_create(items)

    order.subtotal = sum((i.line_total for i in items), Decimal('0.00'))
    order.shipping_fee = cart.shipping_fee
    order.total = order.subtotal + order.shipping_fee - order.discount
    order.save()
    return order


def reduce_stock(order):
    """Take the ordered quantity out of stock, never going below zero."""
    for item in order.items.select_related('variant__product'):
        variant = item.variant
        if variant and variant.product and variant.product.stock_managed:
            variant.stock = max(0, variant.stock - item.quantity)
            variant.save(update_fields=['stock'])


def restore_stock(order):
    """Put stock back when an order is cancelled."""
    for item in order.items.select_related('variant__product'):
        variant = item.variant
        if variant and variant.product and variant.product.stock_managed:
            variant.stock = variant.stock + item.quantity
            variant.save(update_fields=['stock'])


def owns_order(request, order):
    """Can this visitor see this order without typing the phone number?"""
    if request.user.is_authenticated and order.user_id == request.user.pk:
        return True
    if order.order_number in request.session.get('my_orders', []):
        return True
    return False


def remember_order(request, order):
    """Let a guest reopen their own order from the same browser."""
    orders = request.session.get('my_orders', [])
    if order.order_number not in orders:
        orders.append(order.order_number)
        request.session['my_orders'] = orders[-25:]


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

def mail_configured():
    """Is real SMTP set up? The console backend only prints to the log.

    Without EMAIL_HOST_PASSWORD settings falls back to the console backend, so
    on a deploy every "sent" email silently went nowhere. Local DEBUG runs keep
    printing to the console as before.
    """
    if settings.EMAIL_BACKEND.endswith('console.EmailBackend'):
        if not settings.DEBUG:
            logger.error('Email not sent: EMAIL_HOST_PASSWORD is not set on this server')
            return False
        logger.warning('EMAIL_HOST_PASSWORD not set: email only printed below, NOT sent')
    return True


def send_order_confirmation(order, payment_update=False):
    """Email the customer an order confirmation or a newly paid update.

    Never raises: a mail server that is down or misconfigured must not lose an
    order that has already been paid for and written to the database.
    """
    if not order.email or not mail_configured():
        return False

    context = {
        'order': order,
        'payment_update': payment_update,
        'payment_failed': payment_update and order.payment_status == 'failed',
        'items': list(order.items.all()),
        'store': settings.STORE,
        'site_url': settings.SITE_URL,
        'site_host': urlsplit(settings.SITE_URL).netloc,
        # Mail clients load images from the live site, never from localhost
        'logo_url': f"{settings.SITE_URL}{static('img/logo-192.png')}",
        # Straight to this order's tracking page (a guest confirms their
        # mobile number once), plus the general page as a fallback
        'order_url': f'{settings.SITE_URL}{order.get_absolute_url()}',
        'invoice_url': f"{settings.SITE_URL}{reverse('website:order_invoice', args=[order.order_number])}",
        'track_url': f"{settings.SITE_URL}{reverse('website:track_order')}",
    }
    if payment_update and order.payment_status == 'failed':
        subject = f'Payment not completed for Order {order.order_number} - {settings.STORE["name"]}'
    elif payment_update:
        subject = f'Payment received for Order {order.order_number} - {settings.STORE["name"]}'
    else:
        subject = f'Thank you! Order {order.order_number} confirmed - {settings.STORE["name"]}'
    text = render_to_string('website/email/order_confirmation.txt', context)
    html = render_to_string('website/email/order_confirmation.html', context)

    # The office gets a hidden copy, so the customer only sees their own address
    company = getattr(settings, 'COMPANY_EMAIL', '')
    bcc = [company] if company and company.lower() != order.email.lower() else []
    # Customer replies land in the office inbox
    reply_to = settings.STORE.get('support_email') or company

    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=text,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[order.email],
            bcc=bcc,
            reply_to=[reply_to] if reply_to else None,
        )
        message.attach_alternative(html, 'text/html')
        _attach_invoice(message, order)
        message.send(fail_silently=False)
        email_kind = 'payment confirmation' if payment_update else 'order confirmation'
        logger.info('%s for %s sent successfully to %s', email_kind, order.order_number, order.email)
        return True
    except Exception:
        logger.exception('Could not send order confirmation %s to %s', order.order_number, order.email)
        return False


def _attach_invoice(message, order):
    """Attach the PDF invoice. A PDF problem must never stop the email."""
    from .invoice_pdf import build_invoice_pdf, invoice_filename

    try:
        message.attach(invoice_filename(order), build_invoice_pdf(order), 'application/pdf')
    except Exception:
        logger.exception('Could not build the invoice PDF for %s', order.order_number)


def send_tracking_otp(email, code, order_count):
    """Email a one-time code before showing someone their orders."""
    subject = f'{code} is your Avee Foods tracking code'
    body = render_to_string('website/email/tracking_otp.txt', {
        'code': code,
        'order_count': order_count,
        'minutes': settings.ORDER_OTP_TTL_SECONDS // 60,
        'store': settings.STORE,
    })
    return _send(subject, body, [email], context='tracking OTP')


def _send(subject, body, recipients, context=''):
    if not mail_configured():
        return False
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipients,
            fail_silently=False,
        )
        logger.info('Email (%s) sent successfully to %s', context, recipients)
        return True
    except Exception:
        logger.exception('Could not send mail (%s) to %s', context, recipients)
        return False


# ---------------------------------------------------------------------------
# Tracking one-time codes
# ---------------------------------------------------------------------------

def generate_otp():
    length = settings.ORDER_OTP_LENGTH
    return ''.join(secrets.choice(string.digits) for _ in range(length))


def hash_otp(code):
    """Only the hash goes in the session, never the code itself."""
    salted = f'{settings.SECRET_KEY}:{code}'
    return hashlib.sha256(salted.encode()).hexdigest()


def mask_email(email):
    """ab***@gmail.com -- enough to recognise, not enough to harvest."""
    if not email or '@' not in email:
        return ''
    name, domain = email.split('@', 1)
    keep = name[:2] if len(name) > 2 else name[:1]
    return f'{keep}{"*" * max(3, len(name) - len(keep))}@{domain}'
