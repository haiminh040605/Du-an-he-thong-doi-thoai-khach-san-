"""Haibooking Payment (VietQR Bank Transfer) & Check-in QR Pass Generator."""
import hashlib
import io
import secrets
from typing import Any

import qrcode
from qrcode.constants import ERROR_CORRECT_M

# Haibooking Official Demo Transfer Account (VietQR EMVCo compatible)
BANK_INFO = {
    "bank_name": "MB Bank (Ngân hàng Quân Đội)",
    "bank_short": "MBBank",
    "bank_bin": "970422",
    "account_number": "888866669999",
    "account_name": "CONG TY TNHH HAIBOOKING VIETNAM",
    "branch": "Chi nhánh Sở Giao Dịch TP.HCM",
}


def _tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def _crc16_ccitt(data: str) -> str:
    crc = 0xFFFF
    for ch in data.encode("utf-8"):
        crc ^= ch << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def build_vietqr_payload(amount: int, memo: str) -> str:
    """Generate EMVCo VietQR standard payload string (Napas 247)."""
    beneficiary_info = _tlv("00", BANK_INFO["bank_bin"]) + _tlv("01", BANK_INFO["account_number"])
    merchant_acct = (
        _tlv("00", "A000000727")
        + _tlv("01", beneficiary_info)
        + _tlv("02", "QRIBFTTA")
    )
    additional = _tlv("08", memo[:50])
    payload_no_crc = (
        _tlv("00", "01")
        + _tlv("01", "12")
        + _tlv("38", merchant_acct)
        + _tlv("53", "704")
        + (_tlv("54", str(max(0, int(amount)))) if amount > 0 else "")
        + _tlv("58", "VN")
        + _tlv("62", additional)
        + "6304"
    )
    return payload_no_crc + _crc16_ccitt(payload_no_crc)


def generate_checkin_token(booking_code: str, hotel_id: str) -> str:
    nonce = secrets.token_hex(6)
    digest = hashlib.sha256(f"HAIBOOKING:{booking_code}:{hotel_id}:{nonce}".encode("utf-8")).hexdigest()[:12].upper()
    return f"HBK-{digest}"


def render_qr_png(payload: str, fill_color: str = "#0f252c", back_color: str = "#ffffff") -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=9,
        border=3,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill_color, back_color=back_color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_transfer_info(booking: dict[str, Any]) -> dict[str, Any]:
    code = booking["booking_code"]
    amount = int(booking.get("total_price") or booking.get("price_per_night") or 0)
    memo = booking.get("transfer_memo") or f"HAIBOOKING {code}"
    return {
        "booking_code": code,
        "hotel_name": booking["hotel_name"],
        "room_type": booking.get("room_type", "Deluxe"),
        "nights": booking.get("nights", 1),
        "num_rooms": booking.get("num_rooms", 1),
        "check_in": booking.get("check_in", ""),
        "check_out": booking.get("check_out", ""),
        "guest_name": booking.get("guest_name", ""),
        "guest_phone": booking.get("guest_phone", ""),
        "amount": amount,
        "amount_display": f"{amount:,} VNĐ".replace(",", "."),
        "bank_name": BANK_INFO["bank_name"],
        "account_number": BANK_INFO["account_number"],
        "account_name": BANK_INFO["account_name"],
        "transfer_memo": memo,
        "qr_url": f"/api/payments/{code}/transfer-qr",
        "payment_status": booking.get("payment_status", "pending_payment"),
    }


def build_checkin_pass(
    booking: dict[str, Any],
    base_url: str = "http://127.0.0.1:8000",
    hotel_address: str = "",
) -> dict[str, Any]:
    code = booking["booking_code"]
    token = booking.get("checkin_token") or ""
    verify_url = f"{base_url.rstrip('/')}/checkin/{code}?token={token}"
    price_per_night = int(booking.get("price_per_night") or 0)
    total_price = int(booking.get("total_price") or 0)
    return {
        "invoice_no": f"HD-{code}",
        "booking_code": code,
        "checkin_token": token,
        "hotel_id": booking["hotel_id"],
        "hotel_name": booking["hotel_name"],
        "hotel_address": hotel_address,
        "city": booking.get("city", ""),
        "room_type": booking.get("room_type", "Deluxe"),
        "num_rooms": booking.get("num_rooms", 1),
        "num_guests": booking.get("num_guests", "2 người lớn"),
        "check_in": booking.get("check_in", ""),
        "check_out": booking.get("check_out", ""),
        "nights": booking.get("nights", 1),
        "price_per_night": price_per_night,
        "price_per_night_display": f"{price_per_night:,} VNĐ/đêm".replace(",", "."),
        "total_price": total_price,
        "total_display": f"{total_price:,} VNĐ".replace(",", "."),
        "guest_name": booking.get("guest_name", ""),
        "guest_phone": booking.get("guest_phone", ""),
        "payment_method_label": "Chuyển khoản VietQR — MB Bank",
        "payment_status": booking.get("payment_status", "paid"),
        "paid_at": booking.get("paid_at", ""),
        "qr_url": f"/api/bookings/{code}/checkin-qr",
        "verify_url": verify_url,
    }
