import hashlib
import hmac
import uuid
import qrcode
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import DepositTransaction, DepositItem, PointRate, QRReceipt


def generate_hmac_signature(receipt_code: str, points_value: int) -> str:
    """Creates a 16-character tamper-proof signature for the QR payload."""
    message = f"{receipt_code}:{points_value}".encode('utf-8')
    secret = settings.QR_HMAC_SECRET.encode('utf-8')
    return hmac.new(secret, message, hashlib.sha256).hexdigest()[:16]


def build_qr_payload(receipt_code: str, points_value: int) -> tuple[str, str]:
    sig = generate_hmac_signature(receipt_code, points_value)
    payload = f"{receipt_code}|{points_value}|{sig}"
    return payload, sig


def verify_and_redeem_qr(raw_payload: str, admin_username: str = "Admin") -> dict:
    """Validates cryptographic signature and prevents double-redemption."""
    try:
        receipt_code, points_str, provided_sig = raw_payload.strip().split('|')
        points_value = int(points_str)
    except ValueError:
        return {"valid": False, "error": "Malformed QR code format."}

    expected_sig = generate_hmac_signature(receipt_code, points_value)
    if not hmac.compare_digest(provided_sig, expected_sig):
        return {"valid": False, "error": "Invalid signature! Possible forged QR code."}

    with transaction.atomic():
        try:
            receipt = QRReceipt.objects.select_for_update().get(receipt_code=receipt_code)
        except QRReceipt.DoesNotExist:
            return {"valid": False, "error": "Receipt not found in database."}

        if receipt.status == 'REDEEMED':
            return {
                "valid": False,
                "error": f"Already redeemed on {receipt.redeemed_at.strftime('%Y-%m-%d %H:%M')}."
            }
        if receipt.status != 'UNCLAIMED':
            return {"valid": False, "error": f"Receipt status is {receipt.status}."}

        receipt.status = 'REDEEMED'
        receipt.redeemed_at = timezone.now()
        receipt.redeemed_by = admin_username
        receipt.save()

    return {
        "valid": True,
        "receipt_code": receipt.receipt_code,
        "points_redeemed": receipt.points_value,
        "redeemed_at": receipt.redeemed_at.isoformat(),
    }


def print_58mm_qr_receipt(receipt: QRReceipt, qr_payload: str) -> bool:
    """Sends formatted text + QR code image to the 58mm embedded thermal printer."""
    """Saves a local QR preview for testing and sends receipt to the 58mm thermal printer."""
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
    qr.add_data(qr_payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("1")
    img.save("latest_qr_receipt.png")
    
    try:
        from escpos.printer import Serial
        # 58mm embedded TTL/USB serial printers commonly run at 9600 or 115200 baud
        printer = Serial(devfile=settings.PRINTER_DEVICE_PATH, baudrate=9600, timeout=2)

        printer.set(align='center', bold=True, width=2, height=2)
        printer.text("BOTTLE REWARD\n")
        printer.set(align='center', bold=False, width=1, height=1)
        printer.text("Eco-Recycling Kiosk Receipt\n")
        printer.text("--------------------------------\n")

        printer.set(align='left')
        printer.text(f"Receipt : {receipt.receipt_code}\n")
        printer.text(f"Date    : {receipt.issued_at.strftime('%Y-%m-%d %H:%M')}\n")
        printer.text(f"Bottles : {receipt.transaction.total_items} pcs\n")

        printer.set(align='center', bold=True, width=2, height=2)
        printer.text(f"\nPOINTS: {receipt.points_value}\n\n")

        qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=2)
        qr.add_data(qr_payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("1")
        printer.image(img)

        printer.set(align='center', bold=False, width=1, height=1)
        printer.text("\nPresent at redemption counter.\n")
        printer.text("Valid for one-time claim only.\n\n\n")
        printer.cut()
        printer.close()
        return True
    except Exception as exc:
        # Keeps transaction saved in DB even if printer is out of paper so admin can reprint
        print(f"[Printer Warning] {exc}")
        return False