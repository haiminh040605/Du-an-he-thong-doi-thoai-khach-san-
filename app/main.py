import re
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.booking_manager import (
    _match_hotel_in_text,
    build_booking_widget,
    build_quick_replies,
    build_room_options,
    compute_estimated_total,
    detect_intent,
    find_hotels_by_brand,
    format_booking_state_for_prompt,
    generate_booking_code,
    is_draft_ready_to_confirm,
    update_booking_draft,
)
from app.config import BASE_DIR, settings
from app.database import ChatDatabase
from app.llm_client import UnifiedLLMClient
from app.memory_manager import (
    build_contextual_search,
    format_memory_context,
    merge_profile,
    update_rolling_summary,
)
from app.payment_service import (
    build_checkin_pass,
    build_transfer_info,
    build_vietqr_payload,
    generate_checkin_token,
    render_qr_png,
)
from app.prompts import build_system_prompt
from app.rag_engine import HybridHotelRAG

app = FastAPI(title="Haibooking — AI Hotel Concierge & Booking Platform", version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = ChatDatabase(settings.database_path)
rag = HybridHotelRAG(
    settings.hotels_csv_path,
    settings.faq_json_path,
    settings.travel_guide_json_path,
    settings.hf_dialogues_path,
    settings.hf_playbooks_path,
    settings.hf_tripadvisor_path,
    settings.hf_manifest_path,
)
llm = UnifiedLLMClient(settings)

STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>"
    "<stop offset='0%' stop-color='#0f252c'/><stop offset='100%' stop-color='#194854'/></linearGradient></defs>"
    "<rect width='64' height='64' rx='16' fill='url(#g)'/>"
    "<text x='50%' y='55%' dominant-baseline='middle' text-anchor='middle' font-family='Arial,sans-serif' font-weight='800' font-size='30' fill='#e3be6f'>HB</text>"
    "</svg>"
)


class CreateSessionRequest(BaseModel):
    title: str = "Cuộc trò chuyện mới"


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=4000)
    user_name: Optional[str] = None
    user_phone: Optional[str] = None


class DirectBookingRequest(BaseModel):
    hotel_id: str
    room_type: str = "Deluxe"
    num_rooms: int = Field(1, ge=1, le=20)
    num_guests: str = "2 người lớn"
    check_in: str
    check_out: str
    nights: int = Field(1, ge=1, le=30)
    guest_name: str = Field(..., min_length=1)
    guest_phone: str = Field(..., min_length=8)
    payment_method: str = "bank_transfer"
    special_requests: str = ""
    session_id: Optional[str] = None


class ConfirmPaymentRequest(BaseModel):
    session_id: Optional[str] = None


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    account: str = Field(..., min_length=4, max_length=120)
    phone: str = ""
    password: str = Field(..., min_length=4, max_length=120)


class LoginRequest(BaseModel):
    account: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=120)


class SettingsUpdateRequest(BaseModel):
    LLM_PROVIDER: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_BASE_URL: Optional[str] = None
    OPENAI_MODEL: Optional[str] = None
    OLLAMA_BASE_URL: Optional[str] = None
    OLLAMA_MODEL: Optional[str] = None


def _pick_hotel_image(hotel: dict[str, Any]) -> str:
    blob = (hotel.get("city", "") + " " + hotel.get("region", "") + " " + hotel.get("amenities", "") + " " + hotel.get("description", "")).lower()
    if any(k in blob for k in ("sa pa", "đà lạt", "tây nguyên", "mộc châu", "hà giang", "mai châu", "tam đảo", "măng đen", "núi", "rừng thông")):
        return "/static/images/dest-mountain.jpg"
    if any(k in blob for k in ("biển", "phú quốc", "nha trang", "đà nẵng", "quy nhơn", "vũng tàu", "hồ tràm", "cam ranh", "phan thiết", "mũi né", "côn đảo", "hạ long", "cát bà", "phú yên")):
        return "/static/images/dest-coastal.jpg"
    return "/static/images/dest-heritage.jpg"


def _enrich_hotel_for_web(h: dict[str, Any]) -> dict[str, Any]:
    return {
        "hotel_id": h["hotel_id"],
        "name": h["name"],
        "city": h["city"],
        "region": h["region"],
        "district": h["district"],
        "address": h["address"],
        "stars": h["stars"],
        "price_vnd": h["price_vnd"],
        "price_display": h["price_display"],
        "room_types": h["room_types"],
        "amenities": h["amenities"],
        "nearby": h["nearby"],
        "policy": h["policy"],
        "description": h["description"],
        "image_url": _pick_hotel_image(h),
    }


def _recover_hotel_from_history(
    draft: dict[str, Any],
    last_hotels: list[dict[str, Any]],
    recent_messages: list[dict[str, Any]],
) -> Optional[dict[str, Any]]:
    """Guaranteed hotel recovery: draft -> last_hotels -> previous message sources -> hotel name in recent chat text."""
    # 1. From draft
    if draft.get("hotel_id") and draft["hotel_id"] in rag.hotels_by_id:
        return rag.hotels_by_id[draft["hotel_id"]]
    # 2. From last_hotels
    for lh in last_hotels or []:
        hid = lh.get("hotel_id")
        if hid and hid in rag.hotels_by_id:
            return rag.hotels_by_id[hid]
    # 3. From previous messages' RAG sources (most recent first!)
    for msg in reversed(recent_messages or []):
        src = msg.get("sources") or {}
        for h in src.get("hotels") or []:
            hid = h.get("hotel_id")
            if hid and hid in rag.hotels_by_id:
                return rag.hotels_by_id[hid]
        bw = src.get("booking_widget") or {}
        if bw.get("hotel_id") and bw["hotel_id"] in rag.hotels_by_id:
            return rag.hotels_by_id[bw["hotel_id"]]
        pr = src.get("payment_request") or {}
        if pr.get("booking_code"):
            bk = db.get_booking(pr["booking_code"])
            if bk and bk["hotel_id"] in rag.hotels_by_id:
                return rag.hotels_by_id[bk["hotel_id"]]
    # 4. Scan recent message text for any exact hotel name
    from app.memory_manager import normalize_vi
    for msg in reversed(recent_messages or []):
        txt_norm = normalize_vi(msg.get("content", ""))
        for h in rag.hotels:
            if len(h["_norm_name"]) >= 8 and h["_norm_name"] in txt_norm:
                return h
    return None


def _create_booking_from_draft(
    session_id: str,
    draft: dict[str, Any],
    profile: dict[str, Any],
    last_hotels: list[dict[str, Any]],
    payment_method: str = "bank_transfer",
    recent_messages: Optional[list[dict[str, Any]]] = None,
) -> Optional[dict[str, Any]]:
    hotel_obj = _recover_hotel_from_history(draft, last_hotels, recent_messages or [])
    if not hotel_obj:
        return None

    nights = int(draft.get("nights") or 1)
    rooms = int(draft.get("num_rooms") or 1)
    check_in = draft.get("check_in") or (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y")
    check_out = draft.get("check_out")
    if not check_out:
        try:
            dt1 = datetime.strptime(check_in, "%d/%m/%Y")
            check_out = (dt1 + timedelta(days=nights)).strftime("%d/%m/%Y")
        except ValueError:
            check_out = f"(sau {nights} đêm)"

    room_type = draft.get("room_type") or (
        hotel_obj["room_types"].split(",")[0].strip() if hotel_obj.get("room_types") else "Deluxe"
    )
    price = int(draft.get("price_vnd") or hotel_obj["price_vnd"])
    code = generate_booking_code()
    is_cash = payment_method == "cash_at_hotel"
    return db.create_booking(
        {
            "booking_code": code,
            "session_id": session_id,
            "hotel_id": hotel_obj["hotel_id"],
            "hotel_name": hotel_obj["name"],
            "city": hotel_obj["city"],
            "room_type": room_type,
            "num_rooms": rooms,
            "num_guests": draft.get("num_guests") or "2 người lớn",
            "check_in": check_in,
            "check_out": check_out,
            "nights": nights,
            "price_per_night": price,
            "total_price": price * nights * rooms,
            "guest_name": draft.get("guest_name") or profile.get("user_name") or "Quý khách Haibooking",
            "guest_phone": draft.get("guest_phone") or "Cập nhật khi nhận phòng",
            "status": "confirmed" if is_cash else "pending_payment",
            "payment_method": payment_method,
            "payment_status": "pay_at_hotel" if is_cash else "pending_payment",
            "transfer_memo": f"HAIBOOKING {code}",
        }
    )


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")


@app.get("/")
async def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.post("/api/auth/register")
async def auth_register(req: RegisterRequest):
    try:
        user = db.register_user(req.full_name, req.account, req.password, req.phone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "user": user}


@app.post("/api/auth/login")
async def auth_login(req: LoginRequest):
    user = db.login_user(req.account, req.password)
    if not user:
        raise HTTPException(status_code=401, detail="Sai email/SĐT hoặc mật khẩu.")
    return {"status": "ok", "user": user}


@app.get("/api/auth/me")
async def auth_me(request: Request):
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "").strip() if auth_header.startswith("Bearer ") else ""
    user = db.get_user_by_token(token)
    if not user:
        return {"user": None}
    return {"user": user}


@app.get("/api/stats")
async def get_stats():
    ollama_models = await llm.list_ollama_models()
    return {
        "brand": "Haibooking",
        "datasets": rag.stats(),
        "llm": settings.public_dict(),
        "ollama_models": ollama_models,
    }


@app.get("/api/settings")
async def get_settings():
    data = settings.public_dict()
    data["ollama_models"] = await llm.list_ollama_models()
    return data


@app.post("/api/settings")
async def update_settings(req: SettingsUpdateRequest):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    for secret_key in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
        if secret_key in updates and updates[secret_key] == "":
            updates.pop(secret_key)
    settings.update_env(updates)
    return {"status": "ok", "settings": settings.public_dict()}


@app.get("/api/hotels/cities")
async def list_popular_cities():
    counts: dict[str, int] = {}
    for h in rag.hotels:
        c = h["city"]
        counts[c] = counts.get(c, 0) + 1
    ordered = sorted(counts.items(), key=lambda x: -x[1])
    featured = []
    for city, cnt in ordered[:12]:
        sample = next((h for h in rag.hotels if h["city"] == city), None)
        featured.append(
            {
                "city": city,
                "count": cnt,
                "region": sample["region"] if sample else "",
                "image_url": _pick_hotel_image(sample) if sample else "/static/images/dest-coastal.jpg",
            }
        )
    all_cities = [c for c, _ in ordered]
    return {"featured": featured, "all_cities": all_cities}


@app.get("/api/hotels/catalog")
async def get_hotel_catalog(
    q: str = "",
    city: str = "",
    region: str = "",
    stars: Optional[int] = None,
    max_price: Optional[int] = None,
    sort: str = "featured",
    page: int = 1,
    page_size: int = 12,
):
    from app.memory_manager import normalize_vi

    q_norm = normalize_vi(q) if q else ""
    city_norm = normalize_vi(city) if city else ""
    region_norm = normalize_vi(region) if region else ""

    filtered = []
    for h in rag.hotels:
        if city_norm and city_norm not in h["_norm_city"]:
            continue
        if region_norm and region_norm not in h["_norm_region"]:
            continue
        if stars and h["stars"] != stars:
            continue
        if max_price and h["price_vnd"] > max_price:
            continue
        if q_norm and not all(tok in h["_norm_blob"] for tok in q_norm.split()):
            continue
        filtered.append(h)

    if sort == "price_asc":
        filtered.sort(key=lambda x: (x["price_vnd"], -x["stars"]))
    elif sort == "price_desc":
        filtered.sort(key=lambda x: (-x["price_vnd"], -x["stars"]))
    elif sort == "stars_desc":
        filtered.sort(key=lambda x: (-x["stars"], x["price_vnd"]))
    else:
        # Featured: prioritize rich handcrafted entries (VN001..VN060) & 5-star icons first
        filtered.sort(key=lambda x: (-(1 if len(x["description"]) > 110 else 0), -x["stars"], x["hotel_id"]))

    total = len(filtered)
    start = max(0, (page - 1) * page_size)
    page_items = [_enrich_hotel_for_web(h) for h in filtered[start : start + page_size]]
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "hotels": page_items,
    }


@app.get("/api/hotels/{hotel_id}")
async def get_hotel_detail(hotel_id: str):
    h = rag.hotels_by_id.get(hotel_id.upper())
    if not h:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách sạn.")
    return _enrich_hotel_for_web(h)


@app.get("/api/sessions")
async def list_sessions():
    return {"sessions": db.list_sessions()}


@app.post("/api/sessions")
async def create_session(req: CreateSessionRequest):
    session = db.create_session(title=req.title)
    return {"session": session}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    ok = db.delete_session(session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên hội thoại.")
    return {"status": "deleted", "session_id": session_id}


@app.get("/api/sessions/{session_id}/messages")
async def get_session_messages(session_id: str):
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên hội thoại.")
    messages = db.get_messages(session_id)
    return {"session": session, "messages": messages}


@app.get("/api/bookings")
async def list_bookings(session_id: Optional[str] = None, request: Request = None):
    base_url = str(request.base_url).rstrip("/") if request else "http://127.0.0.1:8000"
    rows = db.list_bookings(session_id)
    enriched = []
    for b in rows:
        item = dict(b)
        item["transfer_info"] = build_transfer_info(b)
        if b.get("payment_status") == "paid" and b.get("checkin_token"):
            item["checkin_pass"] = build_checkin_pass(b, base_url=base_url)
        enriched.append(item)
    return {"bookings": enriched}


@app.post("/api/bookings/direct")
async def create_direct_booking(req: DirectBookingRequest):
    hotel = rag.hotels_by_id.get(req.hotel_id.upper())
    if not hotel:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách sạn.")

    code = generate_booking_code()
    price = int(hotel["price_vnd"])
    total = price * req.nights * req.num_rooms
    is_cash = req.payment_method == "cash_at_hotel"
    booking = db.create_booking(
        {
            "booking_code": code,
            "session_id": req.session_id or "web-direct",
            "hotel_id": hotel["hotel_id"],
            "hotel_name": hotel["name"],
            "city": hotel["city"],
            "room_type": req.room_type,
            "num_rooms": req.num_rooms,
            "num_guests": req.num_guests,
            "check_in": req.check_in,
            "check_out": req.check_out,
            "nights": req.nights,
            "price_per_night": price,
            "total_price": total,
            "guest_name": req.guest_name.strip(),
            "guest_phone": req.guest_phone.strip(),
            "special_requests": req.special_requests.strip(),
            "status": "confirmed" if is_cash else "pending_payment",
            "payment_method": req.payment_method,
            "payment_status": "pay_at_hotel" if is_cash else "pending_payment",
            "transfer_memo": f"HAIBOOKING {code}",
        }
    )
    return {
        "booking": booking,
        "transfer_info": build_transfer_info(booking),
        "cash_voucher": booking if is_cash else None,
    }


@app.get("/api/payments/{booking_code}/transfer-qr")
async def get_transfer_qr(booking_code: str):
    booking = db.get_booking(booking_code)
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn đặt phòng.")
    memo = booking.get("transfer_memo") or f"HAIBOOKING {booking_code}"
    payload = build_vietqr_payload(int(booking.get("total_price") or 0), memo)
    png_bytes = render_qr_png(payload, fill_color="#0f252c", back_color="#ffffff")
    return Response(content=png_bytes, media_type="image/png")


@app.post("/api/payments/{booking_code}/confirm")
async def confirm_payment(booking_code: str, request: Request, req: ConfirmPaymentRequest | None = None):
    booking = db.get_booking(booking_code)
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn đặt phòng.")

    base_url = str(request.base_url).rstrip("/")
    if booking.get("payment_status") == "paid" and booking.get("checkin_token"):
        paid_booking = booking
    else:
        token = generate_checkin_token(booking_code, booking["hotel_id"])
        paid_booking = db.mark_booking_paid(booking_code, token)
        if not paid_booking:
            raise HTTPException(status_code=500, detail="Không thể cập nhật thanh toán.")

    checkin_pass = build_checkin_pass(paid_booking, base_url=base_url)

    # Also log confirmation message into the chat session if requested
    target_sid = (req.session_id if req and req.session_id else None) or paid_booking.get("session_id")
    chat_msg = None
    if target_sid and target_sid != "web-direct" and db.get_session(target_sid):
        msg_text = (
            f"🎉 **Haibooking đã nhận được chuyển khoản thành công!**\n\n"
            f"Đơn đặt phòng **`{checkin_pass['booking_code']}`** tại **{checkin_pass['hotel_name']}** "
            f"({checkin_pass['room_type']} · {checkin_pass['check_in']} → {checkin_pass['check_out']}) đã được xác nhận **ĐÃ THANH TOÁN ({checkin_pass['total_display']})**.\n\n"
            "Dưới đây là **Mã QR Check-in điện tử** của anh/chị — khi đến quầy lễ tân khách sạn chỉ cần đưa mã này cùng CCCD để nhận phòng siêu tốc ạ!"
        )
        chat_msg = db.add_message(
            target_sid,
            "assistant",
            msg_text,
            sources={"intent": "payment_completed", "checkin_pass": checkin_pass, "provider": "Haibooking Payment System"},
        )
        db.update_session_state(target_sid, booking_draft={})

    return {
        "status": "paid",
        "booking": paid_booking,
        "checkin_pass": checkin_pass,
        "chat_message": chat_msg,
    }


@app.get("/api/bookings/{booking_code}/checkin-qr")
async def get_checkin_qr(booking_code: str, request: Request):
    booking = db.get_booking(booking_code)
    if not booking or booking.get("payment_status") != "paid" or not booking.get("checkin_token"):
        raise HTTPException(status_code=404, detail="Đơn chưa thanh toán hoặc chưa có mã QR Check-in.")
    base_url = str(request.base_url).rstrip("/")
    pass_info = build_checkin_pass(booking, base_url=base_url)
    png_bytes = render_qr_png(pass_info["verify_url"], fill_color="#0d3b2e", back_color="#fffdf8")
    return Response(content=png_bytes, media_type="image/png")


@app.post("/api/bookings/{booking_code}/cancel")
async def cancel_booking_endpoint(booking_code: str):
    booking = db.get_booking(booking_code)
    if not booking:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn đặt phòng.")
    cancelled = db.cancel_latest_booking(booking["session_id"], booking_code)
    if not cancelled:
        raise HTTPException(status_code=400, detail="Đơn đặt phòng này đã được hủy trước đó.")
    return {"status": "cancelled", "booking": cancelled}


@app.get("/checkin/{booking_code}", response_class=HTMLResponse)
async def verify_checkin_page(booking_code: str, token: str = ""):
    booking = db.get_booking(booking_code)
    if not booking or booking.get("status") == "cancelled" or booking.get("payment_status") != "paid" or (token and token != booking.get("checkin_token")):
        return HTMLResponse(
            content="""
            <!DOCTYPE html><html lang='vi'><head><meta charset='UTF-8'><title>Hóa đơn & QR Check-in - Haibooking</title>
            <style>body{font-family:system-ui,sans-serif;background:#f6f4ef;display:grid;place-items:center;min-height:100vh;margin:0}
            .card{background:#fff;padding:32px;border-radius:18px;max-width:460px;text-align:center;box-shadow:0 14px 40px rgba(0,0,0,.09)}
            h1{color:#b91c1c;margin-bottom:8px}</style></head>
            <body><div class='card'><h1>❌ Mã QR không hợp lệ hoặc đơn đã hủy</h1><p>Đơn đặt phòng không tồn tại, đã bị hủy hoặc chưa hoàn tất thanh toán trên Haibooking.</p></div></body></html>
            """,
            status_code=404,
        )

    hotel_obj = rag.hotels_by_id.get(booking["hotel_id"], {})
    hotel_addr = hotel_obj.get("address", booking["city"])
    unit_str = f"{int(booking['price_per_night']):,} VNĐ/đêm".replace(",", ".")
    total_str = f"{int(booking['total_price']):,} VNĐ".replace(",", ".")
    paid_time = (booking.get("paid_at") or "")[:19].replace("T", " ")
    html = f"""
    <!DOCTYPE html>
    <html lang="vi">
    <head>
      <meta charset="UTF-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1.0" />
      <title>Hóa Đơn Thanh Toán &amp; QR Check-in — {booking['booking_code']} | Haibooking</title>
      <style>
        body {{ font-family: "Be Vietnam Pro", system-ui, sans-serif; background: #0f252c; margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 20px; }}
        .pass {{ background: #fffdf8; width: min(560px, 100%); border-radius: 22px; overflow: hidden; box-shadow: 0 24px 64px rgba(0,0,0,.35); }}
        .top {{ background: linear-gradient(135deg, #0d3b2e, #155e63); color: #fff; padding: 24px 26px; display: flex; justify-content: space-between; align-items: center; gap: 12px; }}
        .badge {{ display: inline-block; background: #22c55e; color: #052e16; font-weight: 700; font-size: 11.5px; padding: 5px 12px; border-radius: 999px; }}
        .top h1 {{ margin: 0; font-size: 20px; letter-spacing: 0.02em; }}
        .top p {{ margin: 4px 0 0; opacity: .88; font-size: 12.5px; }}
        .body {{ padding: 24px 26px; }}
        .qr-strip {{ display: flex; align-items: center; gap: 18px; background: #f3faf6; border: 1.5px solid #22a06b; border-radius: 14px; padding: 14px; margin-bottom: 18px; }}
        .qr-strip img {{ width: 132px; height: 132px; border-radius: 8px; background: #fff; padding: 6px; border: 1px solid #d1fae5; }}
        .row {{ display: flex; justify-content: space-between; padding: 9px 0; border-bottom: 1px dashed #e5e0d5; font-size: 13.5px; gap: 12px; }}
        .row span:first-child {{ color: #64747b; }}
        .row span:last-child {{ font-weight: 600; color: #11242b; text-align: right; }}
        .total-row {{ display: flex; justify-content: space-between; padding: 14px 0 6px; font-size: 16px; font-weight: 800; color: #0e603d; }}
        .actions {{ display: flex; gap: 10px; justify-content: center; padding: 10px 26px 24px; }}
        .btn {{ background: #0f252c; color: #ebd08f; border: none; border-radius: 10px; padding: 10px 18px; font-weight: 700; font-size: 13px; cursor: pointer; text-decoration: none; }}
        @media print {{ body {{ background: #fff; padding: 0; }} .actions {{ display: none; }} .pass {{ box-shadow: none; border: 1px solid #ccc; }} }}
      </style>
    </head>
    <body>
      <div class="pass">
        <div class="top">
          <div>
            <h1>🧾 HÓA ĐƠN THANH TOÁN &amp; HAIBOOKING E-CHECKIN</h1>
            <p>Số hóa đơn: HD-{booking['booking_code']} · Thẻ nhận phòng điện tử</p>
          </div>
          <div class="badge">✅ ĐÃ THANH TOÁN</div>
        </div>
        <div class="body">
          <div class="qr-strip">
            <img src="/api/bookings/{booking['booking_code']}/checkin-qr" alt="QR Check-in" />
            <div>
              <div style="font-size:12px;color:#0e603d;font-weight:700;">MÃ QR CHECK-IN TẠI KHÁCH SẠN</div>
              <div style="font-size:18px;font-weight:800;color:#0f252c;font-family:monospace;margin:4px 0;">{booking['checkin_token']}</div>
              <div style="font-size:12.5px;color:#374151;line-height:1.5;">Xuất trình hóa đơn &amp; mã QR này cùng CCCD bản gốc tại quầy lễ tân <strong>{booking['hotel_name']}</strong> để nhận phòng ngay lập tức.</div>
            </div>
          </div>
          <div class="row"><span>Mã đặt phòng</span><span>{booking['booking_code']}</span></div>
          <div class="row"><span>Khách sạn</span><span>{booking['hotel_name']}</span></div>
          <div class="row"><span>Địa chỉ</span><span>{hotel_addr}</span></div>
          <div class="row"><span>Hạng phòng</span><span>{booking['room_type']} × {booking['num_rooms']} phòng</span></div>
          <div class="row"><span>Số khách</span><span>{booking['num_guests']}</span></div>
          <div class="row"><span>Nhận / Trả phòng</span><span>14:00 {booking['check_in']} → 12:00 {booking['check_out']} ({booking['nights']} đêm)</span></div>
          <div class="row"><span>Khách hàng</span><span>{booking['guest_name']} ({booking['guest_phone']})</span></div>
          <div class="row"><span>Hình thức thanh toán</span><span>Chuyển khoản VietQR — MB Bank ({paid_time})</span></div>
          <div class="row"><span>Đơn giá</span><span>{unit_str} × {booking['nights']} đêm × {booking['num_rooms']} phòng</span></div>
          <div class="total-row"><span>TỔNG ĐÃ THANH TOÁN (Gồm VAT &amp; phí)</span><span>{total_str}</span></div>
        </div>
        <div class="actions">
          <button class="btn" onclick="window.print()">🖨️ In hóa đơn / Lưu PDF</button>
          <a class="btn" style="background:#0e7a57;color:#fff;" href="/api/bookings/{booking['booking_code']}/checkin-qr" download="Haibooking-QR-{booking['booking_code']}.png">⬇️ Tải mã QR Check-in</a>
        </div>
      </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    user_msg = req.message.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Tin nhắn không được để trống.")

    base_url = str(request.base_url).rstrip("/")
    session = db.get_session(req.session_id) if req.session_id else None
    if not session:
        auto_title = user_msg[:45] + ("..." if len(user_msg) > 45 else "")
        session = db.create_session(title=auto_title)
    session_id = session["id"]

    recent_messages = db.get_messages(session_id, limit=settings.memory_window_turns * 2)
    last_hotels = session.get("last_hotels", [])
    booking_draft = dict(session.get("booking_draft") or {})
    confirmed_bookings = session.get("bookings", [])
    unpaid_booking = db.get_latest_unpaid_booking(session_id)

    # 1. Detect customer intent (including payment_transfer & payment_completed!)
    intent = detect_intent(user_msg, booking_draft, last_hotels, has_unpaid_booking=bool(unpaid_booking))

    # 2. Contextual search & preference memory update
    ctx = build_contextual_search(user_msg, session["profile"], last_hotels, recent_messages)
    updated_profile = merge_profile(session["profile"], ctx["signals"])
    if req.user_name and not updated_profile.get("user_name"):
        updated_profile["user_name"] = req.user_name.strip()
    if req.user_phone and not booking_draft.get("guest_phone"):
        booking_draft["guest_phone"] = req.user_phone.strip()

    # 3. Handle Booking & Payment State Machine (Bank Transfer VietQR + Cash at Hotel + Check-in QR + 1-Step Cancel)
    payment_request: Optional[dict[str, Any]] = None
    cash_voucher: Optional[dict[str, Any]] = None
    payment_choice_widget: Optional[dict[str, Any]] = None
    checkin_pass: Optional[dict[str, Any]] = None
    cancelled_booking: Optional[dict[str, Any]] = None
    pinned_ids = list(ctx["pinned_hotel_ids"])

    if intent == "booking_cancel":
        code_m = re.search(r"\b(?:HBK|BK)-\d{4}-\d{4}\b", user_msg.upper())
        cancelled_booking = db.cancel_latest_booking(session_id, code_m.group(0) if code_m else None)
        confirmed_bookings = db.list_bookings(session_id)
        booking_draft = {}

    elif intent == "payment_options":
        # Show clear side-by-side comparison of Bank Transfer (VietQR -> QR Check-in) vs Cash at Hotel!
        hotel_summary = booking_draft.get("hotel_name") or (last_hotels[0]["name"] if last_hotels else "")
        payment_choice_widget = {
            "hotel_name": hotel_summary,
            "room_type": booking_draft.get("room_type") or "",
            "total_display": (
                f"{compute_estimated_total(booking_draft):,} VNĐ".replace(",", ".")
                if compute_estimated_total(booking_draft) > 0
                else ""
            ),
        }

    elif intent == "payment_completed":
        target = unpaid_booking
        if not target:
            target = _create_booking_from_draft(
                session_id, booking_draft, updated_profile, last_hotels, payment_method="bank_transfer", recent_messages=recent_messages
            )
        if target:
            token = generate_checkin_token(target["booking_code"], target["hotel_id"])
            paid_row = db.mark_booking_paid(target["booking_code"], token)
            if paid_row:
                checkin_pass = build_checkin_pass(paid_row, base_url=base_url)
                booking_draft = {}
                confirmed_bookings = db.list_bookings(session_id)

    elif intent == "payment_cash":
        booking_draft = update_booking_draft(booking_draft, user_msg, updated_profile, last_hotels, rag.hotels)
        target = _create_booking_from_draft(
            session_id, booking_draft, updated_profile, last_hotels, payment_method="cash_at_hotel", recent_messages=recent_messages
        )
        if target:
            cash_voucher = dict(target)
            cash_voucher["total_display"] = f"{int(target['total_price']):,} VNĐ".replace(",", ".")
            booking_draft = {}
            confirmed_bookings = db.list_bookings(session_id)

    elif intent == "payment_transfer":
        booking_draft = update_booking_draft(booking_draft, user_msg, updated_profile, last_hotels, rag.hotels)
        target = unpaid_booking
        if not target:
            target = _create_booking_from_draft(
                session_id, booking_draft, updated_profile, last_hotels, payment_method="bank_transfer", recent_messages=recent_messages
            )
        if target:
            payment_request = build_transfer_info(target)
            booking_draft = {}
            confirmed_bookings = db.list_bookings(session_id)

    elif intent in ("booking", "booking_confirm", "booking_modify"):
        booking_draft = update_booking_draft(booking_draft, user_msg, updated_profile, last_hotels, rag.hotels)
        if not booking_draft.get("hotel_id"):
            recovered = _recover_hotel_from_history(booking_draft, last_hotels, recent_messages)
            if recovered:
                booking_draft = update_booking_draft(booking_draft, recovered["hotel_id"], updated_profile, [recovered], rag.hotels)
        if booking_draft.get("hotel_id") and booking_draft["hotel_id"] not in pinned_ids:
            pinned_ids.insert(0, booking_draft["hotel_id"])

        if intent == "booking_confirm" and is_draft_ready_to_confirm(booking_draft):
            created = _create_booking_from_draft(
                session_id, booking_draft, updated_profile, last_hotels, payment_method="bank_transfer", recent_messages=recent_messages
            )
            if created:
                payment_request = build_transfer_info(created)
                booking_draft = {}
                confirmed_bookings = db.list_bookings(session_id)

    # Brand-aware boost: if user mentions a specific brand (e.g. "tôi thấy có flc gần biển nữa mà"), pin ALL matching hotels of that brand in the remembered city!
    remembered_city = ctx["filters"].get("city") or updated_profile.get("city") or (last_hotels[0]["city"] if last_hotels else "")
    mentioned_brand, brand_hotels = find_hotels_by_brand(user_msg, rag.hotels, preferred_city=remembered_city)
    if brand_hotels and intent in ("hotel_search", "hotel_detail", "compare"):
        for bh in reversed(brand_hotels[:4]):
            if bh["hotel_id"] not in pinned_ids:
                pinned_ids.insert(0, bh["hotel_id"])
        if intent == "hotel_detail" and len(brand_hotels) >= 2 and not any(
            k in user_msg.lower() for k in ("luxury", "city", "beach", "đường nào", "địa chỉ")
        ):
            intent = "hotel_search"

    if intent == "hotel_detail":
        matched_h = _match_hotel_in_text(user_msg, last_hotels, rag.hotels, preferred_city=remembered_city)
        active_h = matched_h or _recover_hotel_from_history(booking_draft, last_hotels, recent_messages)
        if active_h and active_h["hotel_id"] not in pinned_ids:
            pinned_ids.insert(0, active_h["hotel_id"])

    # 4. Intent-aware Hybrid RAG across 724 hotels + FAQ + Travel Guides + 3 Hugging Face datasets
    rag_result = (
        {"hotels": [], "faqs": [], "travel_guides": [], "hf_dialogues": [], "hf_playbooks": [], "hf_reviews": [], "relaxed_note": ""}
        if intent == "general_qa"
        else rag.retrieve(
            ctx["enriched_query"],
            intent=intent,
            filters=ctx["filters"],
            pinned_hotel_ids=pinned_ids,
            last_hotels=last_hotels,
            top_k_hotels=settings.rag_top_k_hotels,
            top_k_knowledge=settings.rag_top_k_knowledge,
        )
    )

    # Enrich rag_result with exact ground-truth facts so the AI converses naturally like a real human concierge (NOT industrial templates!)
    if brand_hotels and intent in ("hotel_search", "hotel_detail", "compare"):
        rag_result["hotels"] = brand_hotels[:4]
        rag_result["extra_facts"] = (
            f"Khách vừa nhắc tới thương hiệu {mentioned_brand.upper()} tại {remembered_city or 'Việt Nam'}. "
            f"Hãy đồng tình tự nhiên, giới thiệu ngắn gọn những điểm đáng chú ý của các khách sạn {mentioned_brand.upper()} trong danh sách bên dưới và hỏi thêm gu/ngân sách của khách."
        )
    elif intent == "hotel_detail":
        matched_h = _match_hotel_in_text(user_msg, last_hotels, rag.hotels, preferred_city=remembered_city)
        active_h = matched_h or _recover_hotel_from_history(booking_draft, last_hotels, recent_messages)
        if active_h:
            rag_result["hotels"] = [active_h]
            maps_q = f"{active_h['name']} {active_h['address']}".replace(" ", "+")
            rag_result["extra_facts"] = (
                f"Khách đang hỏi trực tiếp về **{active_h['name']}** (Địa chỉ: {active_h['address']}, Gần: {active_h.get('nearby')}, "
                f"Link bản đồ: https://www.google.com/maps/search/?api=1&query={maps_q}). "
                "Hãy trò chuyện tư vấn chân thật, gần gũi đúng trọng tâm câu hỏi của khách (vị trí/hạng phòng/tiện ích/cảm nhận) rồi hỏi xem có hợp ý không."
            )
    elif intent == "hotel_search" and rag_result.get("hotels"):
        missing_prefs = []
        if not updated_profile.get("party_type"):
            missing_prefs.append("đi cùng gia đình, cặp đôi hay nhóm bạn")
        if not updated_profile.get("budget_max") and not updated_profile.get("budget_min"):
            missing_prefs.append("ngân sách dự kiến khoảng bao nhiêu/đêm")
        if missing_prefs:
            rag_result["extra_facts"] = (
                "KHÔNG liệt kê khô khan kiểu công nghiệp! Hãy trò chuyện tự nhiên như tư vấn viên thân thiện: "
                "gợi mở nhẹ nhàng 2–3 lựa chọn nổi bật theo từng phong cách từ danh sách khách sạn bên dưới, "
                f"sau đó hỏi khéo khách thêm về {', '.join(missing_prefs)} để em lọc sát gu nhất."
            )
    elif intent == "policy_faq":
        from app.memory_manager import normalize_vi
        norm_q = normalize_vi(user_msg)
        latest_bk = confirmed_bookings[0] if confirmed_bookings else None
        if any(k in norm_q for k in ("phieu nay", "ma nay", "hoa don nay", "qr nay", "de lam gi", "lam cai gi", "dung de lam gi", "dung sao", "xuat trinh")):
            code_txt = f"{latest_bk['booking_code']} tại {latest_bk['hotel_name']} (hình thức: {latest_bk['payment_method']})" if latest_bk else "đơn đặt phòng Haibooking"
            rag_result["extra_facts"] = (
                f"Khách đang hỏi về công dụng của phiếu/mã giữ phòng ({code_txt}). "
                "Giải thích tự nhiên, dễ hiểu: phiếu này là xác nhận giữ phòng chính thức từ Haibooking (đã khóa hạng phòng & giá); "
                "khi tới quầy lễ tân chỉ cần đưa mã này + CCCD bản gốc để nhận phòng (nếu là phiếu tiền mặt thì trả trực tiếp tại quầy và giữ phòng tiêu chuẩn đến 18:00)."
            )
        elif any(k in norm_q for k in ("quy luat", "noi quy", "quy dinh", "luat le", "luu y khi o", "cam gi", "hut thuoc", "sau rieng")):
            rag_result["extra_facts"] = (
                "Khách hỏi về nội quy/quy định tại khách sạn. Chia sẻ tự nhiên, dễ nhớ các lưu ý chính: "
                "nhận phòng 14:00 & trả phòng 12:00; mang CCCD/Hộ chiếu bản gốc; KS 4-5 sao thường đặt cọc 500k-1tr/đêm (hoàn lại khi check-out); "
                "cấm hút thuốc & đồ nặng mùi (sầu riêng, mắm) trong phòng; giữ yên tĩnh sau 22:00; đa số không nhận thú cưng; trẻ dưới 6 tuổi thường miễn phí ngủ chung bố mẹ."
            )
    elif intent == "travel_guide" and not rag_result.get("travel_guides") and remembered_city:
        from app.memory_manager import normalize_vi
        rc_norm = normalize_vi(remembered_city)
        matched_g = next((g for g in rag.travel_guides if normalize_vi(g["city"]) in rc_norm or rc_norm in normalize_vi(g["city"])), None)
        if matched_g:
            rag_result["travel_guides"] = [matched_g]

    # 5. Build Haibooking grounded system prompt
    booking_context = format_booking_state_for_prompt(
        intent=intent,
        draft=booking_draft,
        confirmed_bookings=confirmed_bookings,
        payment_request=payment_request,
        checkin_pass=checkin_pass,
    )
    memory_context = format_memory_context(updated_profile, session["summary"], last_hotels)
    system_prompt = build_system_prompt(booking_context, memory_context, rag_result)

    # 6. Generate 100% accurate, ultra-concise transactional replies (card-first, zero walls of text!)
    who = updated_profile.get("user_name") or "anh/chị"
    deterministic_reply: Optional[str] = None
    comparison_widget: Optional[list[dict[str, Any]]] = None
    bookings_summary_widget: Optional[list[dict[str, Any]]] = None

    if intent == "booking_status":
        all_bks = db.list_bookings(session_id) or db.list_bookings()
        active_bks = all_bks[:5]
        if active_bks:
            bookings_summary_widget = [
                {
                    "booking_code": b["booking_code"],
                    "hotel_name": b["hotel_name"],
                    "room_type": b["room_type"],
                    "check_in": b["check_in"],
                    "check_out": b["check_out"],
                    "total_display": f"{int(b['total_price']):,} VNĐ".replace(",", "."),
                    "status": b["status"],
                    "payment_status": b["payment_status"],
                    "payment_method": b["payment_method"],
                }
                for b in active_bks
            ]
            deterministic_reply = (
                f"🎫 **Danh sách đơn đặt phòng gần nhất của {who} trên Haibooking ({len(active_bks)} đơn):**\n"
                "Anh/chị có thể bấm mở **Mã QR Check-in**, thanh toán **VietQR** hoặc hủy trực tiếp ngay bên dưới ạ!"
            )
        else:
            deterministic_reply = (
                f"Dạ {who}, hiện tại chưa có đơn đặt phòng nào trên hệ thống ạ. Anh/chị muốn em tìm khách sạn ở điểm đến nào không?"
            )
    elif intent == "compare":
        pool = rag_result["hotels"] if len(rag_result["hotels"]) >= 2 else (last_hotels or rag_result["hotels"])
        top_cmp = pool[:3]
        if len(top_cmp) >= 2:
            comparison_widget = [
                {
                    "hotel_id": h["hotel_id"],
                    "name": h["name"],
                    "stars": h["stars"],
                    "price_display": h["price_display"],
                    "city": h["city"],
                    "district": h["district"],
                    "room_types": h.get("room_types", ""),
                    "amenities": ", ".join([a.strip() for a in (h.get("amenities") or "").split(",") if a.strip()][:3]),
                }
                for h in top_cmp
            ]
            best_val = min(top_cmp, key=lambda x: x["price_vnd"])
            top_lux = max(top_cmp, key=lambda x: (x["stars"], x["price_vnd"]))
            deterministic_reply = (
                f"⚖️ Em đã đặt bảng **so sánh nhanh {len(top_cmp)} khách sạn** ngay bên dưới để {who} dễ chọn ạ:\n"
                f"- **Tiết kiệm nhất**: **{best_val['name']}** ({best_val['price_display']}).\n"
                f"- **Sang trọng nhất**: **{top_lux['name']}** ({top_lux['stars']}★ · {top_lux['price_display']}).\n"
                "Anh/chị bấm **Chốt phòng này** trên thẻ tương ứng để em giữ phòng ngay nhé!"
            )
    elif intent == "booking_modify" and booking_draft.get("hotel_id"):
        room_info = f" · hạng **{booking_draft['room_type']}**" if booking_draft.get("room_type") else ""
        date_info = (
            f" ({booking_draft['check_in']} → {booking_draft['check_out']})"
            if booking_draft.get("check_in") and booking_draft.get("check_out")
            else ""
        )
        deterministic_reply = (
            f"✅ Em đã **cập nhật lại thông tin phòng** tại **{booking_draft['hotel_name']}**{room_info}{date_info} "
            f"({booking_draft.get('num_rooms', 1)} phòng · {booking_draft.get('num_guests', '2 người lớn')}) cho {who} rồi ạ!\n"
            "Anh/chị kiểm tra lại tổng tiền và chọn phương thức thanh toán bên dưới nhé!"
        )
    elif intent == "payment_options":
        deterministic_reply = (
            f"Dạ {who}, **Haibooking** hỗ trợ 2 cách thanh toán nhanh gọn ạ:\n"
            "- **💳 Chuyển khoản VietQR**: Quét mã ngay → nhận **Hóa đơn & Mã QR Check-in** tức thì.\n"
            "- **💵 Tiền mặt tại khách sạn**: Cấp **Mã giữ phòng** ngay, trả tiền trực tiếp khi nhận phòng.\n\n"
            "Anh/chị bấm chọn ngay bên dưới nhé!"
        )
    elif intent == "payment_cash" and cash_voucher:
        deterministic_reply = (
            f"✅ Đã giữ phòng thành công (**Thanh toán tiền mặt tại lễ tân**) cho {who} — Mã **`{cash_voucher['booking_code']}`**.\n"
            "Anh/chị chỉ cần đưa mã bên dưới + CCCD cho lễ tân khi nhận phòng nhé!"
        )
    elif intent == "payment_transfer" and payment_request:
        deterministic_reply = (
            f"💳 **Haibooking** đã tạo mã **VietQR** cho đơn **`{payment_request['booking_code']}`** ({payment_request['hotel_name']} · **{payment_request['amount_display']}**).\n"
            "Anh/chị quét mã bên dưới, chuyển khoản xong bấm **\"✅ Tôi đã chuyển khoản xong\"** để nhận ngay **Hóa đơn & Mã QR Check-in** ạ!"
        )
    elif intent == "payment_transfer" and not payment_request:
        deterministic_reply = (
            f"Dạ {who}, anh/chị chọn **tên khách sạn** muốn đặt trước để **Haibooking** xuất ngay mã **VietQR** nhé!"
        )
    elif intent == "payment_cash" and not cash_voucher:
        deterministic_reply = (
            f"Dạ {who}, anh/chị chọn **tên khách sạn** muốn đặt trước để **Haibooking** xuất **Mã giữ phòng tiền mặt** nhé!"
        )
    elif intent == "booking_cancel":
        if cancelled_booking:
            refund_note = " (hoàn tiền 100% trong 5–15 phút)" if cancelled_booking.get("payment_status") == "paid" else " (miễn phí 0 VNĐ)"
            deterministic_reply = (
                f"✅ Đã hủy trực tiếp đơn **`{cancelled_booking['booking_code']}`** tại **{cancelled_booking['hotel_name']}**{refund_note}.\n"
                "Anh/chị muốn tìm khách sạn khác cứ nhắn em nhé!"
            )
        else:
            deterministic_reply = (
                f"✅ Đã hủy yêu cầu đặt phòng hiện tại cho {who} (miễn phí 0 VNĐ). Cần tìm phòng khác cứ nhắn em nhé!"
            )
    elif intent == "payment_completed" and checkin_pass:
        hotel_addr = rag.hotels_by_id.get(checkin_pass["hotel_id"], {}).get("address", checkin_pass["city"])
        checkin_pass["hotel_address"] = hotel_addr
        deterministic_reply = (
            f"🎉 **Thanh toán thành công!** Hóa đơn **`{checkin_pass['invoice_no']}`** & **Mã QR Check-in** cho đơn **`{checkin_pass['booking_code']}`** đã sẵn sàng bên dưới.\n"
            "Khi đến khách sạn anh/chị chỉ cần đưa mã QR này + CCCD cho lễ tân là nhận phòng ngay ạ!"
        )
    elif intent == "payment_completed" and not checkin_pass:
        deterministic_reply = (
            f"Dạ {who}, em chưa thấy đơn nào đang chờ thanh toán. Anh/chị nhắn tên **khách sạn muốn đặt** để em tạo đơn ngay nhé!"
        )
    elif intent in ("booking", "booking_confirm") and booking_draft.get("hotel_id") and not payment_request:
        room_info = f" · hạng **{booking_draft['room_type']}**" if booking_draft.get("room_type") else ""
        date_info = (
            f" ({booking_draft['check_in']} → {booking_draft['check_out']})"
            if booking_draft.get("check_in") and booking_draft.get("check_out")
            else ""
        )
        deterministic_reply = (
            f"Dạ em đã chốt tạm **{booking_draft['hotel_name']}**{room_info}{date_info} cho {who} ạ.\n"
            "Anh/chị chọn **hạng phòng** và bấm **💳 Chuyển khoản VietQR** hoặc **💵 Tiền mặt tại KS** ngay trên thẻ bên dưới nhé!"
        )

    if deterministic_reply:
        reply_text = deterministic_reply
        provider_used = "Haibooking Booking & Payment Engine"
    else:
        try:
            reply_text, provider_used = await llm.generate(
                system_prompt=system_prompt,
                history=recent_messages,
                user_message=user_msg,
                rag_result=rag_result,
                profile=updated_profile,
                intent=intent,
                booking_draft=booking_draft,
                payment_request=payment_request,
                checkin_pass=checkin_pass,
                confirmed_bookings=confirmed_bookings,
                last_hotels=last_hotels,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Lỗi kết nối AI: {exc}") from exc

    # 7. Persist messages & updated session state in SQLite
    booking_widget = (
        build_booking_widget(booking_draft)
        if (intent in ("booking", "booking_confirm", "booking_modify") and not payment_request and not checkin_pass and not cash_voucher and not payment_choice_widget)
        else None
    )
    quick_replies = build_quick_replies(
        intent=intent,
        booking_draft=booking_draft,
        last_hotels=rag_result["hotels"] or last_hotels,
        payment_request=payment_request,
        checkin_pass=checkin_pass,
        cash_voucher=cash_voucher,
    )
    db.add_message(session_id, "user", user_msg)
    is_transactional_ui = bool(deterministic_reply) and intent != "hotel_search"
    sources_payload: dict[str, Any] = {
        "intent": intent,
        "hotels": [] if (is_transactional_ui or intent in ("booking", "booking_confirm", "booking_modify", "booking_cancel", "booking_status", "compare", "payment_options", "payment_transfer", "payment_cash", "payment_completed")) else (brand_hotels[:4] if brand_hotels else rag_result["hotels"][:4]),
        "faqs": [] if is_transactional_ui else [{"id": f["id"], "title": f["title"]} for f in rag_result["faqs"]],
        "travel_guides": [] if is_transactional_ui else [{"id": g["id"], "city": g["city"]} for g in rag_result["travel_guides"]],
        "hf_sources": [] if is_transactional_ui else list(
            dict.fromkeys(
                [d["source"] for d in rag_result.get("hf_dialogues", [])]
                + [p["source"] for p in rag_result.get("hf_playbooks", [])]
                + [r["source"] for r in rag_result.get("hf_reviews", [])]
            )
        ),
        "booking_widget": booking_widget,
        "comparison_widget": comparison_widget,
        "bookings_summary_widget": bookings_summary_widget,
        "payment_choice_widget": payment_choice_widget,
        "payment_request": payment_request,
        "cash_voucher": cash_voucher,
        "checkin_pass": checkin_pass,
        "quick_replies": quick_replies,
        "provider": provider_used,
    }
    assistant_msg = db.add_message(session_id, "assistant", reply_text, sources=sources_payload)

    new_title = session["title"]
    if session["title"] == "Cuộc trò chuyện mới":
        new_title = user_msg[:45] + ("..." if len(user_msg) > 45 else "")

    new_last_hotels = (
        rag_result["hotels"][:6]
        if (rag_result["hotels"] and intent not in ("travel_guide", "payment_options", "payment_transfer", "payment_cash", "payment_completed", "booking_status", "booking_cancel"))
        else last_hotels
    )
    new_summary = update_rolling_summary(session["summary"], user_msg, reply_text, updated_profile)
    db.update_session_state(
        session_id,
        title=new_title,
        summary=new_summary,
        profile=updated_profile,
        last_hotels=new_last_hotels,
        booking_draft=booking_draft,
    )

    updated_session = db.get_session(session_id)
    return {
        "session_id": session_id,
        "session": updated_session,
        "message": assistant_msg,
        "provider": provider_used,
        "intent": intent,
    }
