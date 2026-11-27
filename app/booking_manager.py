import random
import re
from datetime import datetime, timedelta
from typing import Any, Optional

from app.memory_manager import normalize_vi


BOOKING_TRIGGERS = [
    "dat phong", "book phong", "dat cho toi", "dat toi", "dat giup", "dat luon",
    "giu phong", "chot phong", "muon dat", "book giup", "dat 1 phong", "dat 2 phong",
    "dat 3 phong", "dat khach san", "dat resort", "book khach san", "dang ky phong",
    "chon hang phong", "lay phong", "chot hang phong", "lay hang phong",
]

CONFIRM_TRIGGERS = [
    "xac nhan", "chot di", "chot don", "chot luon", "ok dat di", "dong y dat",
    "dat luon di", "ok em dat", "ok chot", "xac nhan dat", "confirm", "chot phong nay",
    "chot luon di", "ok lay phong nay",
]

PAYMENT_OPTIONS_TRIGGERS = [
    "chuyen khoan hay tien mat", "tien mat hay chuyen khoan", "cach thanh toan",
    "phuong thuc thanh toan", "hinh thuc thanh toan", "thanh toan nhu the nao",
    "thanh toan sao", "chuyen khoan can lam gi", "tien mat can lam gi",
    "thanh toan the nao", "tra tien nhu the nao", "co nhan tien mat",
]

PAYMENT_CASH_TRIGGERS = [
    "thanh toan tien mat", "tra tien mat", "chon tien mat", "dung tien mat",
    "tra tai khach san", "thanh toan tai khach san", "thanh toan khi nhan phong",
    "tra khi nhan phong", "dong tien mat", "toi muon tra tien mat", "tien mat di",
]

PAYMENT_TRANSFER_TRIGGERS = [
    "chuyen khoan", "chuyen tien", "thanh toan", "ngan hang", "so tai khoan", "stk", "quet ma",
    "ma qr", "vietqr", "muon ck", "ck luon", "gui stk", "thong tin chuyen khoan",
    "tra tien", "ma dau", "qr dau", "gui ma", "cho xin ma", "xin stk",
    "vcb", "vietcombank", "mb bank", "mbbank", "techcombank", "bidv", "agribank", "acb", "vpbank", "tpbank",
]

PAYMENT_COMPLETED_TRIGGERS = [
    "da chuyen khoan", "chuyen khoan xong", "chuyen khoan thanh cong", "da ck",
    "ck xong", "ck roi", "chuyen xong roi", "da thanh toan", "thanh toan xong",
    "thanh toan thanh cong", "gui ma check in", "gui qr check in", "lay ma qr",
    "chuyen tien roi", "da chuyen tien",
]

CANCEL_TRIGGERS = [
    "huy dat", "khong dat nua", "thoi khong dat", "huy don", "bo dat", "dung dat",
    "huy phong", "muon huy", "huy truc tiep", "huy giup", "huy luon", "huy booking",
    "huy cho toi", "huy cho anh", "huy cho chi", "huy cho minh",
]

STATUS_TRIGGERS = [
    "xem don dat", "xem don", "don cua toi", "ma dat phong", "lich su dat", "toi da dat",
    "don dat cua toi", "phong da dat", "kiem tra don", "kiem tra dat phong", "booking cua toi",
]

MODIFY_TRIGGERS = [
    "doi ngay", "sua ngay", "doi lich", "doi phong", "doi hang phong", "doi so phong",
    "doi so khach", "chinh sua don", "thay doi ngay", "thay doi phong", "tang len", "giam xuong",
    "doi sang", "sua sang", "chuyen sang",
]

GREETING_WORDS = {
    "chao", "xin chao", "hi", "hello", "alo", "hey", "chao em", "chao ban",
    "chao ad", "chao minh anh", "hello em", "hi em", "chao shop", "chao haibooking",
}

THANKS_WORDS = {
    "cam on", "thank", "thanks", "thank you", "cam on em", "cam on ban",
    "ok cam on", "tam biet", "bye",
}


def build_room_options(hotel: dict[str, Any], party_type: str = "", num_guests: str = "") -> list[dict[str, Any]]:
    """Build structured room tiers with realistic per-tier pricing & recommendation tag."""
    base_price = int(hotel.get("price_vnd") or 1_500_000)
    raw_rooms = [r.strip() for r in (hotel.get("room_types") or "Superior, Deluxe, Suite").split(",") if r.strip()]
    if not raw_rooms:
        raw_rooms = ["Superior Room", "Deluxe Room", "Junior Suite"]

    # Price multipliers by room tier keyword or position
    pos_mults = [1.0, 1.2, 1.45, 1.85, 2.3]
    party_norm = normalize_vi(f"{party_type} {num_guests}")
    is_family = any(k in party_norm for k in ("gia dinh", "tre em", "be", "4 nguoi", "3 nguoi", "nhom"))
    is_couple = any(k in party_norm for k in ("cap doi", "trang mat", "2 nguoi", "vo chong", "lang man"))
    is_business = any(k in party_norm for k in ("cong tac", "1 nguoi", "business"))

    options: list[dict[str, Any]] = []
    for i, rname in enumerate(raw_rooms):
        rn = normalize_vi(rname)
        mult = pos_mults[min(i, len(pos_mults) - 1)]
        if any(k in rn for k in ("presidential", "royal", "penthouse", "residence", "grand opera", "5-bedroom")):
            mult = max(mult, 2.2)
            note = "Hạng phòng thượng hạng rộng rãi, không gian riêng biệt đẳng cấp VIP"
        elif any(k in rn for k in ("pool villa", "villa", "bungalow", "pavilion")):
            mult = max(mult, 1.75)
            note = "Biệt thự / Bungalow riêng tư, cực lý tưởng cho nghỉ dưỡng & trải nghiệm đặc biệt"
        elif any(k in rn for k in ("family", "connecting", "2-bedroom", "3-bedroom")):
            mult = max(mult, 1.55)
            note = "Không gian rộng cho gia đình / nhóm bạn, thoải mái sinh hoạt chung"
        elif any(k in rn for k in ("suite", "duplex", "club", "executive")):
            mult = max(mult, 1.45)
            note = "Có khu tiếp khách riêng hoặc đặc quyền tầng cao, rất thoải mái cho kỳ nghỉ chất lượng"
        elif any(k in rn for k in ("deluxe", "ocean", "sea", "lake", "river", "mountain", "premier", "balcony")):
            mult = max(mult, 1.18)
            note = "Hạng phòng được khách chọn nhiều nhất — diện tích đẹp, view thoáng, cân bằng chi phí"
        else:
            note = "Hạng phòng tiêu chuẩn đầy đủ tiện nghi, tối ưu ngân sách"

        tier_price = int(round((base_price * mult) / 50_000) * 50_000)
        options.append(
            {
                "name": rname,
                "price_vnd": tier_price,
                "price_display": f"{tier_price:,} VNĐ/đêm".replace(",", "."),
                "note": note,
                "recommended": False,
            }
        )

    # Mark 1 smart recommended room based on customer context
    rec_idx = min(1, len(options) - 1)  # Default: 2nd tier (usually Deluxe / Ocean View)
    if is_family:
        for i, o in enumerate(options):
            rn = normalize_vi(o["name"])
            if any(k in rn for k in ("family", "connecting", "villa", "suite", "2-bedroom")):
                rec_idx = i
                break
    elif is_couple:
        for i, o in enumerate(options):
            rn = normalize_vi(o["name"])
            if any(k in rn for k in ("honeymoon", "deluxe", "ocean", "pool villa", "suite", "balcony")):
                rec_idx = i
                break
    elif is_business:
        for i, o in enumerate(options):
            rn = normalize_vi(o["name"])
            if any(k in rn for k in ("executive", "club", "deluxe", "premier")):
                rec_idx = i
                break

    options[rec_idx]["recommended"] = True
    return options


def detect_intent(
    user_message: str,
    booking_draft: dict[str, Any],
    last_hotels: list[dict[str, Any]],
    has_unpaid_booking: bool = False,
) -> str:
    norm = normalize_vi(user_message)
    clean_short = re.sub(r"[^\w\s]", "", norm).strip()

    if clean_short in GREETING_WORDS or (
        len(clean_short.split()) <= 4
        and any(clean_short.startswith(g) for g in ("xin chao", "chao em", "chao ban", "chao minh anh", "chao haibooking", "hello", "hi "))
    ):
        if not any(w in norm for w in ("tim", "khach san", "resort", "dat", "gia", "sao", "di ", "chuyen khoan")):
            return "greeting"

    if clean_short in THANKS_WORDS:
        return "thanks"

    if any(t in norm for t in PAYMENT_COMPLETED_TRIGGERS):
        return "payment_completed"

    if any(t in norm for t in PAYMENT_OPTIONS_TRIGGERS):
        return "payment_options"

    if any(t in norm for t in PAYMENT_CASH_TRIGGERS):
        return "payment_cash"

    if any(t in norm for t in PAYMENT_TRANSFER_TRIGGERS):
        return "payment_transfer"

    if any(t in norm for t in STATUS_TRIGGERS):
        return "booking_status"

    if any(t in norm for t in MODIFY_TRIGGERS) and (booking_draft.get("hotel_id") or last_hotels):
        return "booking_modify"

    # Distinguish "chính sách hủy phòng thế nào / phí hủy" (FAQ) from actually cancelling a booking ("tôi muốn hủy trực tiếp", "hủy phòng giúp tôi")
    is_policy_question = any(p in norm for p in ("chinh sach", "phi huy", "quy dinh", "co mat phi", "truoc bao nhieu", "duoc hoan"))
    if not is_policy_question and any(t in norm for t in CANCEL_TRIGGERS):
        return "booking_cancel"

    is_draft_active = bool(booking_draft.get("active"))

    if is_draft_active and any(t in norm for t in CONFIRM_TRIGGERS):
        return "booking_confirm"

    if any(t in norm for t in BOOKING_TRIGGERS):
        return "booking"

    # Distinguish questions (address, directions, amenities, hotel intro/review, general knowledge) BEFORE assuming draft continuation!
    HOTEL_INFO_QUESTION_TRIGGERS = (
        "o duong nao", "duong nao", "dia chi", "o dau", "vi tri", "nam o dau",
        "gan gi", "co gan bien", "gan bien khong", "cach bien", "co gan trung tam", "gan trung tam khong",
        "cach san bay", "bao xa", "chi duong", "di duong nao", "cach di", "di chuyen",
        "co ho boi", "co be boi", "co an sang", "co buffet", "co spa", "co bai bien",
        "co dua don", "tien ich", "hang phong nao", "gia bao nhieu", "may sao",
    )
    HOTEL_INTRO_TRIGGERS = (
        "gioi thieu", "review", "danh gia", "chi tiet", "tu van ve", "cho biet ve",
        "thong tin ve", "co dep khong", "co tot khong", "co on khong", "the nao",
    )
    TRAVEL_FOOD_TRIGGERS = (
        "an gi", "thuc an", "do an", "mon ngon", "dac san", "quan an", "nha hang ngon",
        "choi gi", "di dau", "nen di dau", "diem tham quan", "check in o dau",
        "lich trinh", "mua nao dep", "thoi tiet", "khu vuc nao nen o",
    )
    has_hotel_info_q = any(k in norm for k in HOTEL_INFO_QUESTION_TRIGGERS)
    has_hotel_intro_q = any(k in norm for k in HOTEL_INTRO_TRIGGERS)
    has_travel_food_q = any(k in norm for k in TRAVEL_FOOD_TRIGGERS)
    is_broad_category_search = bool(
        re.search(r"\b(?:khach san|resort|can ho|homestay|villa|cho nghi|phong)\s+(?:o|tai|gan|khu|view|dep|gia|5 sao|4 sao|3 sao)\b", norm)
        or any(k in norm for k in ("tim khach san", "tim resort", "tim can ho", "so sanh", "nhung khach san", "cac khach san"))
    )

    if has_travel_food_q and not any(w in norm for w in ("dat phong", "book phong", "tim khach san")):
        return "travel_guide"

    if has_hotel_info_q and not is_broad_category_search and (booking_draft.get("hotel_id") or last_hotels):
        return "hotel_detail"

    if has_hotel_intro_q and not is_broad_category_search:
        return "hotel_detail"

    is_general_question = (
        "?" in user_message
        or any(
            k in norm
            for k in (
                "la gi", "la ai", "tai sao", "vi sao", "nhu the nao", "the nao",
                "o dau", "duong nao", "chi duong", "cach lam", "giai thich",
                "thoi tiet", "nhiet do", "mua nao", "an gi", "choi gi", "dac san",
                "lich su", "dia ly", "khoa hoc", "tieng anh", "dich ", "tinh ",
                "bao nhieu km", "may gio", "tu van giup", "cho hoi", "hoi ti",
            )
        )
    )

    # Detect date/guest/year corrections or room picks while draft is active (ONLY when NOT asking a question!)
    if is_draft_active and not is_general_question and not has_hotel_info_q:
        has_phone = bool(re.search(r"(?:0|\+84)\d{8,10}", norm.replace(" ", "").replace(".", "").replace("-", "")))
        has_date = bool(
            re.search(
                r"\b\d{1,2}[/-]\d{1,2}\b|\bngay\s*\d{1,2}\b|\b202[5-9]\b|\bngay mai\b|\bcuoi tuan\b|\b\d+\s*dem\b|\bnhan phong\b|\btra phong\b",
                norm,
            )
        )
        has_room_or_guest = bool(re.search(r"\b\d+\s*(?:phong|nguoi|khach|be|tre em)\b|\bso khach\s*\d+\b", norm))
        has_ordinal = bool(re.search(r"\b(?:so|thu|cai)\s*[1-6]\b|\bdau tien\b|\bthu hai\b|\bthu ba\b", norm))
        has_room_word = any(k in norm for k in ("standard", "superior", "deluxe", "suite", "villa", "bungalow", "executive", "family", "premier", "classic", "goi y"))
        has_search_switch = any(
            w in norm
            for w in ("tim khach san", "goi y them", "re hon", "o ha noi", "o da nang", "o phu quoc", "o sai gon", "o nha trang", "o da lat")
        )
        if not has_search_switch and (has_phone or has_date or has_room_or_guest or has_ordinal or has_room_word):
            return "booking"

    if any(w in norm for w in ("so sanh", "khac nhau", "nen chon cai nao", "giua 2")):
        return "compare"

    if any(
        w in norm
        for w in (
            "chinh sach", "huy phong", "tre em", "thu cung", "nhan phong som",
            "tra phong muon", "dat coc", "hoa don", "vat", "giay to",
            "phan biet hang phong", "gui hanh ly", "check in", "check out",
            "quy luat", "noi quy", "quy dinh", "luat le", "luu y khi o",
            "cam gi", "hut thuoc", "sau rieng", "phieu nay", "ma nay",
            "de lam gi", "lam cai gi", "dung de lam gi", "dung sao", "xuat trinh",
        )
    ):
        return "policy_faq"

    if any(w in norm for w in ("an gi", "dac san", "choi gi", "mua nao dep", "thoi tiet", "lich trinh", "khu vuc nao nen o")) and not any(
        w in norm for w in ("khach san", "resort", "phong", "trieu")
    ):
        return "travel_guide"

    if last_hotels and any(
        w in norm
        for w in ("o do", "cho do", "khach san do", "resort do", "thu 1", "thu 2", "thu 3", "so 1", "so 2", "so 3", "dau tien", "thu hai", "thu ba")
    ):
        return "hotel_detail"

    # General omniscient Q&A when user is NOT asking to search for hotels/resorts
    has_hotel_search_words = any(
        w in norm
        for w in (
            "khach san", "resort", "homestay", "villa", "can ho", "condotel", "nha nghi", "cho nghi",
            "phong", "tim ", "goi y", "sao", "trieu", "gia", "gan bien", "ho boi",
            "flc", "vinpearl", "muong thanh", "anantara", "intercontinental", "marriott", "sheraton",
            "novotel", "pullman", "melia", "fusion", "avani", "maia", "anya", "fleur", "hilton", "hyatt", "sofitel", "metropole",
            "quy nhon", "da nang", "phu quoc", "nha trang", "da lat", "sa pa", "ha noi", "sai gon", "hoi an", "hue", "vung tau", "ha long",
        )
    )
    if not has_hotel_search_words:
        return "general_qa"

    return "hotel_search"


KNOWN_HOTEL_BRANDS = (
    "flc", "vinpearl", "muong thanh", "anantara", "intercontinental", "jw marriott", "marriott",
    "sheraton", "novotel", "pullman", "melia", "fusion", "avani", "maia", "anya", "fleur de lys",
    "hilton", "hyatt", "sofitel", "metropole", "six senses", "banyan tree", "lotte", "caravelle",
    "majestic", "new world", "nikko", "radisson", "crowne plaza", "holiday inn", "mercure",
    "citadines", "wyndham", "alma", "amiana", "ana mandara", "premier village", "regent",
    "salinda", "la veranda", "sailing club", "silk path", "coupole", "topas", "pistachio",
    "delight", "seahorse", "victoria", "azerai", "emergalda", "flamingo", "ttc", "ky co",
    "grand mercure", "sala", "tms", "altara", "le meridien", "park hyatt", "capella", "aman",
)


def find_hotels_by_brand(
    user_message: str,
    all_hotels: list[dict[str, Any]],
    preferred_city: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    """If the user mentions a specific hotel brand (e.g. 'flc', 'vinpearl', 'muong thanh'), return all matches (preferring remembered city)."""
    norm = normalize_vi(user_message)
    matched_brand = ""
    for brand in KNOWN_HOTEL_BRANDS:
        if re.search(rf"\b{re.escape(brand)}\b", norm):
            matched_brand = brand
            break
    if not matched_brand:
        return "", []

    city_norm = normalize_vi(preferred_city) if preferred_city else ""
    in_city = [
        h for h in all_hotels
        if matched_brand in normalize_vi(h["name"]) and (not city_norm or city_norm in normalize_vi(h["city"]))
    ]
    if in_city:
        in_city.sort(key=lambda x: (-int(x.get("stars") or 0), -int(x.get("price_vnd") or 0)))
        return matched_brand, in_city
    anywhere = [h for h in all_hotels if matched_brand in normalize_vi(h["name"])]
    anywhere.sort(key=lambda x: (-int(x.get("stars") or 0), -int(x.get("price_vnd") or 0)))
    return matched_brand, anywhere


def _match_hotel_in_text(
    user_message: str,
    last_hotels: list[dict[str, Any]],
    all_hotels: list[dict[str, Any]],
    preferred_city: str = "",
) -> Optional[dict[str, Any]]:
    norm = normalize_vi(user_message)

    id_match = re.search(r"\bVN\d{3}\b", user_message.upper())
    if id_match:
        hid = id_match.group(0)
        for h in all_hotels:
            if h["hotel_id"] == hid:
                return h

    ordinal_patterns = [
        (0, r"\b(?:dau tien|thu nhat|thu 1|so 1|cai 1|chon 1|khach san 1)\b"),
        (1, r"\b(?:thu hai|thu 2|so 2|cai 2|chon 2|khach san 2)\b"),
        (2, r"\b(?:thu ba|thu 3|so 3|cai 3|chon 3|khach san 3)\b"),
        (3, r"\b(?:thu tu|thu 4|so 4|cai 4|chon 4|khach san 4)\b"),
        (4, r"\b(?:thu nam|thu 5|so 5|cai 5|chon 5|khach san 5)\b"),
    ]
    for idx, pat in ordinal_patterns:
        if re.search(pat, norm) and idx < len(last_hotels):
            if "hang phong" not in norm:
                return last_hotels[idx]

    # Brand-aware match FIRST (handles "flc", "vinpearl", "muong thanh", "anya" cleanly!)
    _, brand_matches = find_hotels_by_brand(user_message, all_hotels, preferred_city=preferred_city)
    if brand_matches:
        # Prefer exact token overlap if user also specified "luxury" / "city" / "beach"
        best_b = max(
            brand_matches,
            key=lambda h: sum(1 for t in normalize_vi(h["name"]).split() if len(t) >= 3 and re.search(rf"\b{re.escape(t)}\b", norm)),
        )
        return best_b

    stop_words = {"hotel", "resort", "spa", "beach", "grand", "luxury", "vietnam", "khach", "san", "boutique", "villas", "villa"}
    city_norm = normalize_vi(preferred_city) if preferred_city else ""
    for pool in (last_hotels, all_hotels):
        best_match = None
        best_score = 0.0
        for h in pool:
            h_norm = normalize_vi(h["name"])
            if len(h_norm) >= 5 and h_norm in norm:
                return h
            distinct_tokens = [t for t in h_norm.split() if len(t) >= 3 and t not in stop_words]
            if not distinct_tokens:
                continue
            hits = sum(1 for t in distinct_tokens if re.search(rf"\b{re.escape(t)}\b", norm))
            min_needed = 1 if (pool is last_hotels and len(distinct_tokens) <= 2) else 2
            if hits >= min_needed:
                sc = hits + (0.5 if city_norm and city_norm in normalize_vi(h["city"]) else 0.0)
                if sc > best_score:
                    best_score = sc
                    best_match = h
        if best_match:
            return best_match

    return None


def _resolve_day_only(day_num: int, ref_dt: datetime) -> datetime:
    """Resolve a day-of-month like 'ngày 23' to current month (or next month if already past)."""
    year, month = ref_dt.year, ref_dt.month
    if day_num < ref_dt.day:
        month += 1
        if month > 12:
            month = 1
            year += 1
    # Clamp day safely
    for d in range(day_num, 27, -1):
        try:
            return datetime(year, month, d)
        except ValueError:
            continue
    return datetime(year, month, min(day_num, 28))


def update_booking_draft(
    draft: dict[str, Any],
    user_message: str,
    profile: dict[str, Any],
    last_hotels: list[dict[str, Any]],
    all_hotels: list[dict[str, Any]],
) -> dict[str, Any]:
    """Extract booking fields (hotel, room tier, natural Vietnamese dates, guests, name, phone) into active draft."""
    new_draft = dict(draft or {})
    new_draft["active"] = True
    norm = normalize_vi(user_message)
    now = datetime.now()

    # 1. Hotel resolution
    matched_hotel = _match_hotel_in_text(user_message, last_hotels, all_hotels)
    if matched_hotel:
        # Only reset room_type if switching to a different hotel
        if new_draft.get("hotel_id") != matched_hotel["hotel_id"]:
            new_draft.pop("room_type", None)
        new_draft["hotel_id"] = matched_hotel["hotel_id"]
        new_draft["hotel_name"] = matched_hotel["name"]
        new_draft["city"] = matched_hotel["city"]
        new_draft["price_vnd"] = matched_hotel["price_vnd"]
        new_draft["price_display"] = matched_hotel["price_display"]
        new_draft["available_rooms"] = matched_hotel.get("room_types", "")
    elif not new_draft.get("hotel_id") and len(last_hotels) == 1:
        h = last_hotels[0]
        new_draft["hotel_id"] = h["hotel_id"]
        new_draft["hotel_name"] = h["name"]
        new_draft["city"] = h["city"]
        new_draft["price_vnd"] = h["price_vnd"]
        new_draft["price_display"] = h["price_display"]
        new_draft["available_rooms"] = h.get("room_types", "")

    # 2. Guests extraction (handles "số khách 2", "2 người lớn", "2 khách", "vợ chồng", "2 người")
    guest_parts = []
    adult_m = re.search(r"(?:\b(\d+)\s*(?:nguoi lon|nguoi|khach)\b|\bso\s*(?:khach|nguoi)\s*(?:la|:)?\s*(\d+)\b)", norm)
    child_m = re.search(r"\b(\d+)\s*(?:tre em|be|em be|nho)\b", norm)
    if adult_m:
        cnt = adult_m.group(1) or adult_m.group(2)
        guest_parts.append(f"{cnt} người lớn")
    if child_m:
        guest_parts.append(f"{child_m.group(1)} trẻ em")
    if guest_parts:
        new_draft["num_guests"] = ", ".join(guest_parts)

    # 3. Room count
    room_m = re.search(r"\b(\d+)\s*phong\b", norm)
    if room_m:
        new_draft["num_rooms"] = max(1, min(20, int(room_m.group(1))))
    elif not new_draft.get("num_rooms"):
        new_draft["num_rooms"] = 1

    # 4. Build room options for selected hotel & match user's room choice!
    selected_hotel_obj = next((h for h in all_hotels if h["hotel_id"] == new_draft.get("hotel_id")), None)
    if selected_hotel_obj:
        room_opts = build_room_options(
            selected_hotel_obj,
            party_type=profile.get("party_type", ""),
            num_guests=new_draft.get("num_guests", ""),
        )
        new_draft["room_options"] = room_opts

        # Check if user picked "phòng gợi ý" / "hạng phòng bạn tư vấn"
        if any(p in norm for p in ("phong goi y", "hang phong goi y", "theo goi y", "tu van luon", "chot hang phong do", "lay phong goi y")):
            rec = next((o for o in room_opts if o["recommended"]), room_opts[0])
            new_draft["room_type"] = rec["name"]
            new_draft["price_vnd"] = rec["price_vnd"]
            new_draft["price_display"] = rec["price_display"]
        else:
            # Match by explicit room name (longest match first so "Executive Deluxe" beats "Deluxe"!)
            sorted_opts = sorted(room_opts, key=lambda o: -len(o["name"]))
            picked = None
            for o in sorted_opts:
                onorm = normalize_vi(o["name"])
                if onorm in norm:
                    picked = o
                    break
            if not picked:
                for o in sorted_opts:
                    toks = [t for t in normalize_vi(o["name"]).split() if len(t) >= 4 and t not in {"room", "view", "phong", "city", "garden"}]
                    if toks and all(re.search(rf"\b{re.escape(t)}\b", norm) for t in toks):
                        picked = o
                        break
            if not picked:
                # Match "hạng phòng số 2" / "loại 2"
                rt_ord = re.search(r"(?:hang phong|loai phong|loai|option)\s*(?:so|thu)?\s*([1-6])\b", norm)
                if rt_ord:
                    idx = int(rt_ord.group(1)) - 1
                    if 0 <= idx < len(room_opts):
                        picked = room_opts[idx]
            if picked:
                new_draft["room_type"] = picked["name"]
                new_draft["price_vnd"] = picked["price_vnd"]
                new_draft["price_display"] = picked["price_display"]

    # 5. Smart Vietnamese Date Parsing!
    # Case A: Year-only correction like "2026 chứ" or "năm 2026"
    year_only_m = re.search(r"\b(202[5-9])\b", norm)
    explicit_dates = re.findall(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", norm)

    if len(explicit_dates) >= 2:
        d1, m1, y1 = explicit_dates[0]
        d2, m2, y2 = explicit_dates[1]
        year = int(y1) if y1 else (int(year_only_m.group(1)) if year_only_m else now.year)
        if year < 100:
            year += 2000
        if 1 <= int(m1) <= 12 and 1 <= int(m2) <= 12:
            new_draft["check_in"] = f"{int(d1):02d}/{int(m1):02d}/{year}"
            new_draft["check_out"] = f"{int(d2):02d}/{int(m2):02d}/{year}"
            try:
                dt1 = datetime(year, int(m1), int(d1))
                dt2 = datetime(year, int(m2), int(d2))
                if dt2 > dt1:
                    new_draft["nights"] = (dt2 - dt1).days
            except ValueError:
                pass
    elif len(explicit_dates) == 1:
        d1, m1, y1 = explicit_dates[0]
        year = int(y1) if y1 else (int(year_only_m.group(1)) if year_only_m else now.year)
        if year < 100:
            year += 2000
        if 1 <= int(m1) <= 12:
            new_draft["check_in"] = f"{int(d1):02d}/{int(m1):02d}/{year}"
    else:
        # Case B: Natural Vietnamese day-only patterns:
        #   "ngày 23 nhận phòng, ngày 24 trả phòng"
        #   "nhận phòng ngày 23 trả phòng ngày 24"
        #   "từ ngày 23 đến ngày 25"
        #   "ngày 23 tháng 12"
        month_mention = re.search(r"thang\s*(\d{1,2})\b", norm)
        ref_dt = now
        if month_mention and 1 <= int(month_mention.group(1)) <= 12:
            m_val = int(month_mention.group(1))
            y_val = int(year_only_m.group(1)) if year_only_m else now.year
            ref_dt = datetime(y_val, m_val, 1)

        ci_day_m = re.search(r"(?:ngay\s*(\d{1,2})\s*nhan phong|nhan phong\s*(?:ngay\s*)?(\d{1,2})\b|tu\s*(?:ngay\s*)?(\d{1,2})\b)", norm)
        co_day_m = re.search(r"(?:ngay\s*(\d{1,2})\s*tra phong|tra phong\s*(?:ngay\s*)?(\d{1,2})\b|den\s*(?:ngay\s*)?(\d{1,2})\b)", norm)

        if ci_day_m:
            ci_d = int(next(g for g in ci_day_m.groups() if g is not None))
            if 1 <= ci_d <= 31:
                dt1 = _resolve_day_only(ci_d, ref_dt)
                new_draft["check_in"] = dt1.strftime("%d/%m/%Y")
                if co_day_m:
                    co_d = int(next(g for g in co_day_m.groups() if g is not None))
                    if 1 <= co_d <= 31:
                        dt2 = _resolve_day_only(co_d, dt1)
                        if dt2 <= dt1:
                            # Roll check_out to next month if co_d <= ci_d
                            nxt_m = dt1.month + 1 if dt1.month < 12 else 1
                            nxt_y = dt1.year if dt1.month < 12 else dt1.year + 1
                            dt2 = datetime(nxt_y, nxt_m, min(co_d, 28))
                        new_draft["check_out"] = dt2.strftime("%d/%m/%Y")
                        new_draft["nights"] = max(1, (dt2 - dt1).days)
        elif "ngay mai" in norm:
            new_draft["check_in"] = (now + timedelta(days=1)).strftime("%d/%m/%Y")
        elif "hom nay" in norm or "toi nay" in norm:
            new_draft["check_in"] = now.strftime("%d/%m/%Y")
        elif year_only_m and new_draft.get("check_in"):
            # Update year on existing check_in & check_out
            new_y = year_only_m.group(1)
            for k in ("check_in", "check_out"):
                if new_draft.get(k) and re.match(r"\d{2}/\d{2}/\d{4}", new_draft[k]):
                    new_draft[k] = new_draft[k][:6] + new_y

    # Nights mention
    night_m = re.search(r"\b(\d+)\s*dem\b", norm)
    if night_m:
        new_draft["nights"] = max(1, min(30, int(night_m.group(1))))

    # Auto-compute check_out from check_in + nights
    if new_draft.get("check_in") and new_draft.get("nights") and not new_draft.get("check_out"):
        try:
            dt1 = datetime.strptime(new_draft["check_in"], "%d/%m/%Y")
            dt2 = dt1 + timedelta(days=int(new_draft["nights"]))
            new_draft["check_out"] = dt2.strftime("%d/%m/%Y")
        except ValueError:
            pass
    elif new_draft.get("check_in") and new_draft.get("check_out") and not new_draft.get("nights"):
        try:
            dt1 = datetime.strptime(new_draft["check_in"], "%d/%m/%Y")
            dt2 = datetime.strptime(new_draft["check_out"], "%d/%m/%Y")
            if dt2 > dt1:
                new_draft["nights"] = (dt2 - dt1).days
        except ValueError:
            pass

    # 6. Phone & Name
    compact_phone = re.sub(r"[\s.-]", "", user_message)
    phone_m = re.search(r"(?:\+84|0)(?:3|5|7|8|9)\d{8}\b", compact_phone)
    if phone_m:
        new_draft["guest_phone"] = phone_m.group(0)

    if profile.get("user_name") and not new_draft.get("guest_name"):
        new_draft["guest_name"] = profile["user_name"]
    name_m = re.search(
        r"(?:họ\s*tên|ho\s*ten|tên|ten)\s*(?:tôi|mình|em|anh|chị|chi)?\s*(?:là|la|:)?\s*([A-ZÀ-Ỹa-zà-ỹĐđ]{2,20}(?:\s+[A-ZÀ-Ỹa-zà-ỹĐđ]{2,20}){0,3})",
        user_message,
        flags=re.IGNORECASE,
    )
    if name_m:
        cand = name_m.group(1).strip()
        bad = {"dat", "đặt", "phong", "phòng", "muon", "muốn", "cho", "di", "đi", "ngay", "ngày", "dem", "đêm", "nguoi", "người", "khach", "khách", "san", "sạn", "sdt", "sđt"}
        tokens = [t for t in cand.split() if t.lower() not in bad]
        if tokens:
            new_draft["guest_name"] = " ".join(tokens).title()

    if "chuyen khoan" in norm or "ck" in norm:
        new_draft["payment_method"] = "bank_transfer"

    return new_draft


def get_missing_booking_fields(draft: dict[str, Any]) -> list[str]:
    missing = []
    if not draft.get("hotel_id"):
        missing.append("khách sạn cụ thể muốn đặt")
    if draft.get("hotel_id") and not draft.get("room_type"):
        missing.append("hạng phòng muốn chốt")
    if not draft.get("check_in"):
        missing.append("ngày nhận phòng")
    if not draft.get("nights") and not draft.get("check_out"):
        missing.append("ngày trả phòng (hoặc số đêm)")
    if not draft.get("guest_name"):
        missing.append("họ tên người đặt")
    if not draft.get("guest_phone"):
        missing.append("số điện thoại liên hệ")
    return missing


def is_draft_ready_to_confirm(draft: dict[str, Any]) -> bool:
    return bool(
        draft.get("hotel_id")
        and draft.get("room_type")
        and draft.get("check_in")
        and (draft.get("nights") or draft.get("check_out"))
        and draft.get("guest_name")
        and draft.get("guest_phone")
    )


def generate_booking_code() -> str:
    return f"HBK-{datetime.now().strftime('%m%d')}-{random.randint(1000, 9999)}"


def compute_estimated_total(draft: dict[str, Any]) -> int:
    price = int(draft.get("price_vnd") or 0)
    nights = int(draft.get("nights") or 1)
    rooms = int(draft.get("num_rooms") or 1)
    return price * nights * rooms


def build_booking_widget(draft: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Build an interactive UI card for the chat bubble so guests can pick room tier & lock booking in 1 click."""
    if not draft.get("active") or not draft.get("hotel_id"):
        return None
    nights = int(draft.get("nights") or 1)
    rooms = int(draft.get("num_rooms") or 1)
    est = compute_estimated_total(draft)
    return {
        "hotel_id": draft["hotel_id"],
        "hotel_name": draft.get("hotel_name", ""),
        "city": draft.get("city", ""),
        "selected_room": draft.get("room_type") or "",
        "room_options": draft.get("room_options") or [],
        "num_rooms": rooms,
        "num_guests": draft.get("num_guests") or "2 người lớn",
        "check_in": draft.get("check_in") or "",
        "check_out": draft.get("check_out") or "",
        "nights": nights,
        "price_vnd": int(draft.get("price_vnd") or 0),
        "price_display": draft.get("price_display") or "",
        "total_price": est,
        "total_display": f"{est:,} VNĐ".replace(",", "."),
        "guest_name": draft.get("guest_name") or "",
        "guest_phone": draft.get("guest_phone") or "",
        "missing_fields": get_missing_booking_fields(draft),
        "ready_to_pay": bool(draft.get("hotel_id") and draft.get("room_type") and draft.get("check_in")),
    }


def format_booking_state_for_prompt(
    intent: str,
    draft: dict[str, Any],
    confirmed_bookings: list[dict[str, Any]],
    payment_request: Optional[dict[str, Any]] = None,
    checkin_pass: Optional[dict[str, Any]] = None,
) -> str:
    today_str = datetime.now().strftime("%d/%m/%Y")
    lines = [
        f"### 📅 NGÀY HIỆN TẠI CỦA HỆ THỐNG: **{today_str}** (LUÔN dùng đúng năm {datetime.now().year}, tuyệt đối KHÔNG tự bịa tháng > 12 hay năm cũ!)",
        f"### Ý ĐỊNH HIỆN TẠI CỦA KHÁCH HÀNG (INTENT): `{intent}`",
    ]

    if checkin_pass:
        lines.append(
            "### ✅ THANH TOÁN CHUYỂN KHOẢN THÀNH CÔNG — ĐÃ PHÁT HÀNH MÃ QR CHECK-IN HAIBOOKING:\n"
            f"- Mã đặt phòng: **{checkin_pass['booking_code']}** | Mã Check-in: **{checkin_pass['checkin_token']}**\n"
            f"- Khách sạn: {checkin_pass['hotel_name']} ({checkin_pass['city']})\n"
            f"- Hạng phòng: **{checkin_pass['room_type']}** | {checkin_pass['num_rooms']} phòng | {checkin_pass['num_guests']}\n"
            f"- Thời gian: {checkin_pass['check_in']} → {checkin_pass['check_out']} ({checkin_pass['nights']} đêm)\n"
            f"- Tổng đã thanh toán: **{checkin_pass['total_display']}** (ĐÃ THANH TOÁN)\n"
            f"- Khách hàng: {checkin_pass['guest_name']} — SĐT: {checkin_pass['guest_phone']}\n"
            "→ Chúc mừng khách đã thanh toán thành công trên Haibooking và mời dùng Mã QR Check-in ngay bên dưới để nhận phòng tại lễ tân."
        )
    elif payment_request:
        lines.append(
            "### 💳 HỆ THỐNG ĐÃ CHỐT ĐƠN CHỜ CHUYỂN KHOẢN (VIETQR HAIBOOKING):\n"
            f"- Mã đơn: **{payment_request['booking_code']}**\n"
            f"- Khách sạn: **{payment_request['hotel_name']}** — Hạng phòng đã chốt: **{payment_request['room_type']}** ({payment_request['num_rooms']} phòng, {payment_request['nights']} đêm)\n"
            f"- Thời gian: {payment_request['check_in']} → {payment_request['check_out']}\n"
            f"- Tổng cần chuyển khoản: **{payment_request['amount_display']}**\n"
            f"- Ngân hàng: {payment_request['bank_name']} | STK: `{payment_request['account_number']}` | Nội dung: `{payment_request['transfer_memo']}`\n"
            "→ Xác nhận rõ phòng & hạng phòng đã chốt, mời khách quét mã VietQR ngay bên dưới và bấm nút 'Tôi đã chuyển khoản xong' để nhận Mã QR Check-in."
        )
    elif draft.get("active"):
        missing = get_missing_booking_fields(draft)
        collected = []
        if draft.get("hotel_name"):
            collected.append(f"- Khách sạn: **{draft['hotel_name']}** ({draft.get('city', '')})")
        if draft.get("room_type"):
            collected.append(f"- Hạng phòng ĐÃ CHỐT: **{draft['room_type']}** ({draft.get('price_display', '')})")
        else:
            collected.append("- Hạng phòng: **CHƯA CHỌN**")
        if draft.get("num_rooms"):
            collected.append(f"- Số phòng: {draft['num_rooms']} phòng")
        if draft.get("num_guests"):
            collected.append(f"- Số khách: {draft['num_guests']}")
        if draft.get("check_in"):
            collected.append(f"- Ngày nhận phòng: **{draft['check_in']}**")
        if draft.get("check_out"):
            collected.append(f"- Ngày trả phòng: **{draft['check_out']}**")
        if draft.get("nights"):
            collected.append(f"- Số đêm: **{draft['nights']} đêm**")
        if draft.get("guest_name"):
            collected.append(f"- Tên khách: {draft['guest_name']}")
        if draft.get("guest_phone"):
            collected.append(f"- SĐT: {draft['guest_phone']}")

        est = compute_estimated_total(draft)
        if est > 0:
            collected.append(f"- Tổng tiền tạm tính: **{est:,} VNĐ**".replace(",", "."))

        block = "### 📝 PHIẾU ĐẶT PHÒNG ĐANG XỬ LÝ TRÊN HAIBOOKING:\n" + "\n".join(collected)

        room_opts = draft.get("room_options") or []
        if room_opts and not draft.get("room_type"):
            opt_lines = []
            for idx, o in enumerate(room_opts, 1):
                tag = " ⭐ (KHUYÊN DÙNG)" if o.get("recommended") else ""
                opt_lines.append(f"  {idx}. **{o['name']}** — {o['price_display']}{tag}: {o['note']}")
            block += (
                "\n\n### 🛏️ CÁC HẠNG PHÒNG HIỆN CÓ ĐỂ TƯ VẤN & CHỐT CHO KHÁCH:\n"
                + "\n".join(opt_lines)
                + "\n→ BẮT BUỘC: Hãy **tư vấn cụ thể các hạng phòng trên**, chủ động **đề xuất 1 hạng phòng phù hợp nhất (có dấu ⭐)** kèm lý do và tổng tiền dự kiến, rồi mời khách chọn/bấm trực tiếp hạng phòng muốn chốt (cùng họ tên + SĐT nếu chưa có) để Haibooking khóa phòng & gửi VietQR ngay!"
            )
        elif missing:
            block += (
                f"\n- **Còn thiếu**: {', '.join(missing)}.\n"
                "→ BẮT BUỘC: Xác nhận ngắn gọn các thông tin đã ghi nhận đúng ngày/tháng/năm ở trên (KHÔNG bao giờ nói 'chúng tôi sẽ liên hệ lại với khách sạn'), sau đó hỏi lịch sự đúng phần còn thiếu để chốt đơn & xuất VietQR ngay lập tức!"
            )
        else:
            block += (
                "\n- **ĐÃ ĐỦ TOÀN BỘ THÔNG TIN!** Hãy tóm tắt đầy đủ phiếu đặt phòng (tên KS, hạng phòng đã chốt, ngày nhận → trả phòng, số khách, tổng tiền) và mời khách bấm **'Chốt & Chuyển khoản VietQR'** hoặc nhắn **'chuyển khoản'** để nhận mã VietQR thanh toán & mã QR Check-in ngay!"
            )
        lines.append(block)

    if confirmed_bookings:
        b_lines = []
        for b in confirmed_bookings[:3]:
            st = "Đã thanh toán ✅ (có QR Check-in)" if b.get("payment_status") == "paid" else "Chờ chuyển khoản ⏳"
            b_lines.append(
                f"- [{b['booking_code']}] {b['hotel_name']} ({b['room_type']}, {b['num_rooms']} phòng, {b['check_in']} → {b['check_out']}, {b['total_price']:,}đ) — {st}".replace(",", ".")
            )
        lines.append("### 📋 CÁC ĐƠN ĐẶT PHÒNG ĐÃ LƯU:\n" + "\n".join(b_lines))

    return "\n\n".join(lines)


def build_quick_replies(
    intent: str,
    booking_draft: dict[str, Any],
    last_hotels: list[dict[str, Any]],
    payment_request: Optional[dict[str, Any]] = None,
    checkin_pass: Optional[dict[str, Any]] = None,
    cash_voucher: Optional[dict[str, Any]] = None,
) -> list[str]:
    """Return 2-3 smart contextual follow-up suggestions tailored to the current conversation state."""
    if checkin_pass:
        return [
            "📜 Nội quy & quy định khách sạn",
            "📍 Khách sạn này ở đường nào?",
            "🍽️ Gần khách sạn có gì ăn ngon?",
        ]
    if payment_request:
        return [
            "✅ Tôi đã chuyển khoản xong",
            "📜 Nội quy & quy định khách sạn",
            "✕ Tôi muốn hủy trực tiếp",
        ]
    if cash_voucher:
        return [
            "📋 Phiếu này để làm gì?",
            "📜 Nội quy & quy định khách sạn",
            "💳 Đổi sang chuyển khoản VietQR",
        ]
    if intent in ("booking", "booking_confirm", "booking_modify") and booking_draft.get("hotel_id"):
        return [
            "💳 Thanh toán VietQR",
            "💵 Tiền mặt tại khách sạn",
            "📍 Ở đường nào vậy?",
        ]
    if intent == "hotel_detail":
        return [
            "🛎️ Đặt phòng khách sạn này",
            "⚖️ So sánh các khách sạn vừa xem",
            "🍽️ Gần đây có đặc sản gì ngon?",
        ]
    if intent == "compare":
        return [
            "🛎️ Đặt phòng khách sạn số 1",
            "🛎️ Đặt phòng khách sạn số 2",
            "💳 Hướng dẫn thanh toán VietQR",
        ]
    if last_hotels and intent in ("hotel_search", "travel_guide"):
        first_name = last_hotels[0].get("name", "khách sạn số 1")
        return [
            f"🛎️ Đặt phòng {first_name}",
            "⚖️ So sánh 2 khách sạn đầu",
            "📍 Khách sạn số 1 ở đường nào?",
        ]
    return [
        "🏖️ Tìm resort 5 sao Quy Nhơn",
        "💍 Resort Pool Villa Phú Quốc",
        "🎫 Xem đơn đặt của tôi",
    ]
