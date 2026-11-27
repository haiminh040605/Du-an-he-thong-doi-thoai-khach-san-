import re
import unicodedata
from typing import Any


def normalize_vi(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


CITY_ALIASES: dict[str, list[str]] = {
    "Hà Nội": ["ha noi", "hanoi", "hn", "thu do", "hoan kiem", "tay ho", "ba dinh"],
    "TP. Hồ Chí Minh": ["ho chi minh", "sai gon", "saigon", "tphcm", "tp hcm", "hcm", "quan 1", "quan 3"],
    "Đà Nẵng": ["da nang", "danang", "my khe", "son tra", "ngu hanh son"],
    "Hội An": ["hoi an", "hoian", "pho co hoi an", "cua dai", "an bang"],
    "Huế": ["hue", "co do hue", "lang co", "song huong"],
    "Sa Pa": ["sa pa", "sapa", "fansipan"],
    "Hạ Long": ["ha long", "halong", "bai chay", "tuan chau", "vinh ha long"],
    "Ninh Bình": ["ninh binh", "tam coc", "trang an", "hoa lu"],
    "Nha Trang": ["nha trang", "nhatrang", "hon tre", "ninh van", "tran phu"],
    "Cam Ranh": ["cam ranh", "bai dai cam ranh"],
    "Đà Lạt": ["da lat", "dalat", "tuyen lam", "xuan huong"],
    "Phú Quốc": ["phu quoc", "phuquoc", "bai khem", "bai truong", "duong dong", "an thoi", "ganh dau"],
    "Quy Nhơn": ["quy nhon", "qui nhon", "quynhon", "quinhon", "binh dinh", "eo gio", "ky co", "nhon ly", "ghenh rang"],
    "Phú Yên": ["phu yen", "tuy hoa", "song cau"],
    "Phan Thiết": ["phan thiet", "mui ne", "ham tien", "ke ga"],
    "Vũng Tàu": ["vung tau", "vungtau", "bai sau", "thuy van"],
    "Hồ Tràm": ["ho tram", "binh chau", "xuyen moc"],
    "Côn Đảo": ["con dao", "condao"],
    "Cần Thơ": ["can tho", "cantho", "ninh kieu", "cai rang"],
    "Cát Bà": ["cat ba", "catba"],
    "Hải Phòng": ["hai phong", "haiphong", "do son"],
    "Hà Giang": ["ha giang", "quan ba", "meo vac"],
    "Mộc Châu": ["moc chau"],
    "Mai Châu": ["mai chau", "kim boi"],
    "Tam Đảo": ["tam dao", "dai lai", "vinh phuc"],
    "Quảng Bình": ["quang binh", "dong hoi", "phong nha"],
    "Măng Đen": ["mang den", "kon tum"],
    "Buôn Ma Thuột": ["buon ma thuot", "dak lak"],
    "Ninh Thuận": ["ninh thuan", "phan rang", "vinh hy", "ninh chu"],
    "Sầm Sơn": ["sam son", "thanh hoa", "pu luong"],
    "Cửa Lò": ["cua lo", "nghe an"],
    "Lý Sơn": ["ly son", "quang ngai"],
    "Bắc Ninh": ["bac ninh"],
}

REGION_ALIASES: dict[str, list[str]] = {
    "Miền Bắc": ["mien bac", "phia bac", "tay bac", "dong bac"],
    "Miền Trung": ["mien trung", "duyen hai mien trung"],
    "Miền Nam": ["mien nam", "phia nam", "mien tay", "dong nam bo"],
    "Tây Nguyên": ["tay nguyen", "cao nguyen"],
}

PARTY_KEYWORDS: dict[str, list[str]] = {
    "Cặp đôi / Tuần trăng mật": ["cap doi", "trang mat", "honeymoon", "nguoi yeu", "vo chong", "lang man", "ky niem", "2 nguoi"],
    "Gia đình có trẻ em": ["gia dinh", "tre em", "con nho", "em be", "bo me", "ong ba", "ca nha", "nha minh"],
    "Nhóm bạn": ["nhom ban", "ban be", "team", "hoi ban", "dong nguoi"],
    "Đi công tác": ["cong tac", "business", "hoi nghi", "lam viec", "di hop", "xuat hoa don"],
    "Đi một mình (Solo)": ["mot minh", "1 minh", "solo", "chua lanh"],
}

AMENITY_KEYWORDS: dict[str, list[str]] = {
    "hồ bơi vô cực": ["ho boi vo cuc", "be boi vo cuc", "infinity pool"],
    "bể bơi nước nóng / bốn mùa": ["nuoc nong", "nuoc am", "bon mua", "be boi trong nha"],
    "bãi biển riêng / sát biển": ["bai bien rieng", "sat bien", "gan bien", "view bien", "huong bien", "mat bien"],
    "spa / onsen / tắm khoáng": ["spa", "massage", "onsen", "khoang nong", "tam bun", "wellness"],
    "villa có hồ bơi riêng": ["pool villa", "biet thu", "villa", "ho boi rieng"],
    "sân golf": ["golf", "san golf"],
    "khu vui chơi trẻ em": ["tre em", "kids club", "cau truot"],
    "đưa đón sân bay / shuttle bus": ["dua don", "san bay", "shuttle", "xe bus"],
    "sky bar / rooftop": ["sky bar", "rooftop", "tang thuong", "bar"],
    "gần trung tâm / phố cổ / chợ đêm": ["trung tam", "pho co", "cho dem", "di bo"],
}


def extract_query_signals(text: str) -> dict[str, Any]:
    norm = normalize_vi(text)
    signals: dict[str, Any] = {}

    # Name extraction (e.g., "mình tên Hùng", "em là Lan", "tôi tên Đức")
    name_match = re.search(
        r"(?:tôi tên|mình tên|em tên|anh tên|chị tên|tên tôi là|tên mình là|mình là)\s+([A-ZÀ-Ỹa-zà-ỹĐđ]{2,15}(?:\s+[A-ZÀ-Ỹa-zà-ỹĐđ]{2,15})?)",
        text,
        flags=re.IGNORECASE,
    )
    if name_match:
        candidate = name_match.group(1).strip()
        stop_names = {"muốn", "cần", "đang", "đi", "tìm", "hỏi", "thích", "có", "ở"}
        if candidate.lower().split()[0] not in stop_names:
            signals["user_name"] = candidate.title()

    # Hotel ID direct mention (VN001..VN724)
    hotel_ids = re.findall(r"\bVN\d{3}\b", text.upper())
    if hotel_ids:
        signals["hotel_ids"] = list(dict.fromkeys(hotel_ids))

    # City detection
    for city, aliases in CITY_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", norm) for a in aliases):
            signals["city"] = city
            break

    # Region detection
    for region, aliases in REGION_ALIASES.items():
        if any(a in norm for a in aliases):
            signals["region"] = region
            break

    # Star rating detection
    star_match = re.search(r"\b([3-6])\s*(?:sao|\*)", norm)
    if star_match:
        signals["stars"] = int(star_match.group(1))

    # Price extraction in VND (triệu / tr / k / nghìn)
    def to_vnd(val_str: str, unit: str) -> int:
        val = float(val_str.replace(",", "."))
        if unit in ("tr", "trieu", "m"):
            return int(val * 1_000_000)
        if unit in ("k", "nghin", "ngan"):
            return int(val * 1_000)
        return int(val)

    range_match = re.search(
        r"(?:tu|khoang)?\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin)?\s*(?:-|den|toi)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin)",
        norm,
    )
    if range_match:
        u2 = range_match.group(4)
        u1 = range_match.group(2) or u2
        signals["budget_min"] = to_vnd(range_match.group(1), u1)
        signals["budget_max"] = to_vnd(range_match.group(3), u2)
    else:
        max_match = re.search(
            r"(?:duoi|toi da|khong qua|tam|khoang|ngan sach|gia|<=)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin)",
            norm,
        )
        if max_match:
            val = to_vnd(max_match.group(1), max_match.group(2))
            if any(w in norm for w in ["tam", "khoang", "ngan sach"]):
                signals["budget_min"] = int(val * 0.6)
                signals["budget_max"] = int(val * 1.25)
            else:
                signals["budget_max"] = val
        else:
            min_match = re.search(
                r"(?:tren|tu|toi thieu|>=)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin)",
                norm,
            )
            if min_match:
                signals["budget_min"] = to_vnd(min_match.group(1), min_match.group(2))

    # Relative budget adjustment ("rẻ hơn", "cao cấp hơn")
    if any(w in norm for w in ["re hon", "thap hon", "tiet kiem hon", "mem hon", "binh dan"]):
        signals["price_intent"] = "cheaper"
    elif any(w in norm for w in ["cao cap hon", "sang hon", "dat hon", "xin hon", "sieu sang", "vip"]):
        signals["price_intent"] = "luxury"

    # Party type
    for party, kws in PARTY_KEYWORDS.items():
        if any(k in norm for k in kws):
            signals["party_type"] = party
            break

    # Amenities
    found_amenities = [
        label for label, kws in AMENITY_KEYWORDS.items() if any(k in norm for k in kws)
    ]
    if found_amenities:
        signals["amenities"] = found_amenities

    # Follow-up ordinal / pronoun reference ("cái thứ 2", "khách sạn đầu tiên", "ở đó", "chỗ đó")
    ordinal_map = {
        0: ["dau tien", "thu nhat", "so 1", "cai 1", "chon 1", "top 1"],
        1: ["thu hai", "thu 2", "so 2", "cai 2", "chon 2"],
        2: ["thu ba", "thu 3", "so 3", "cai 3", "chon 3"],
        3: ["thu tu", "thu 4", "so 4", "cai 4"],
        4: ["thu nam", "thu 5", "so 5", "cai 5"],
    }
    for idx, phrases in ordinal_map.items():
        if any(p in norm for p in phrases):
            signals["ref_hotel_index"] = idx
            break

    pronoun_refs = [
        "o do", "cho do", "khach san do", "resort do", "noi do", "cai do", "ben do",
        "no co", "gia cua no", "phong o day", "o day co", "chinh sach huy", "nhan phong",
        "tra phong", "an sang", "thu cung", "tre em", "so sanh", "con cho nao khac",
        "them lua chon", "goi y them", "re hon", "cao cap hon",
    ]
    if any(p in norm for p in pronoun_refs):
        signals["is_followup"] = True

    return signals


def merge_profile(existing: dict[str, Any], new_signals: dict[str, Any]) -> dict[str, Any]:
    profile = dict(existing or {})
    for field in ("user_name", "city", "region", "stars", "party_type"):
        if field in new_signals:
            profile[field] = new_signals[field]
            if field == "city":
                profile.pop("region", None)

    if "budget_max" in new_signals:
        profile["budget_max"] = new_signals["budget_max"]
    if "budget_min" in new_signals:
        profile["budget_min"] = new_signals["budget_min"]

    if "amenities" in new_signals:
        prev = list(profile.get("amenities", []))
        for am in new_signals["amenities"]:
            if am not in prev:
                prev.append(am)
        profile["amenities"] = prev[-6:]

    return profile


def build_contextual_search(
    user_message: str,
    profile: dict[str, Any],
    last_hotels: list[dict[str, Any]],
    recent_messages: list[dict[str, Any]],
) -> dict[str, Any]:
    """Combine current message with conversation memory so follow-ups retrieve accurately."""
    signals = extract_query_signals(user_message)
    effective_filters: dict[str, Any] = {}
    pinned_hotel_ids: list[str] = list(signals.get("hotel_ids", []))

    # Resolve ordinal references ("cái thứ 2")
    if "ref_hotel_index" in signals and last_hotels:
        idx = signals["ref_hotel_index"]
        if 0 <= idx < len(last_hotels):
            pinned_hotel_ids.append(last_hotels[idx]["hotel_id"])

    # If user mentions a previously discussed hotel by partial name
    norm_msg = normalize_vi(user_message)
    for h in last_hotels:
        h_norm = normalize_vi(h["name"])
        short_tokens = [t for t in h_norm.split() if len(t) >= 4 and t not in {"hotel", "resort", "grand", "luxury", "beach", "hanoi", "saigon", "danang"}]
        if h_norm in norm_msg or (len(short_tokens) >= 2 and sum(1 for t in short_tokens if t in norm_msg) >= 2):
            if h["hotel_id"] not in pinned_hotel_ids:
                pinned_hotel_ids.append(h["hotel_id"])

    # Carry over remembered city/region/stars/budget when asking follow-up or refining search
    is_followup = bool(signals.get("is_followup")) or (
        "city" not in signals and "region" not in signals and not pinned_hotel_ids and len(user_message.split()) <= 16
    )

    if "city" in signals:
        effective_filters["city"] = signals["city"]
    elif is_followup and profile.get("city") and "region" not in signals:
        effective_filters["city"] = profile["city"]

    if "region" in signals:
        effective_filters["region"] = signals["region"]
    elif is_followup and "city" not in effective_filters and profile.get("region"):
        effective_filters["region"] = profile["region"]

    if "stars" in signals:
        effective_filters["stars"] = signals["stars"]
    elif is_followup and profile.get("stars") and signals.get("price_intent") != "cheaper":
        effective_filters["stars"] = profile["stars"]

    if "budget_max" in signals:
        effective_filters["budget_max"] = signals["budget_max"]
    elif signals.get("price_intent") == "cheaper" and last_hotels:
        min_last = min(h.get("price_vnd", 0) for h in last_hotels if h.get("price_vnd"))
        if min_last > 0:
            effective_filters["budget_max"] = int(min_last * 0.9)
    elif is_followup and profile.get("budget_max") and signals.get("price_intent") != "luxury":
        effective_filters["budget_max"] = profile["budget_max"]

    if "budget_min" in signals:
        effective_filters["budget_min"] = signals["budget_min"]
    elif signals.get("price_intent") == "luxury" and last_hotels:
        max_last = max(h.get("price_vnd", 0) for h in last_hotels if h.get("price_vnd"))
        if max_last > 0:
            effective_filters["budget_min"] = int(max_last * 1.05)

    if "amenities" in signals:
        effective_filters["amenities"] = signals["amenities"]
    if "price_intent" in signals:
        effective_filters["price_intent"] = signals["price_intent"]

    # If user is asking about "ở đó / khách sạn đó / so sánh" without naming a new city, pin recent hotels
    if not pinned_hotel_ids and signals.get("is_followup") and last_hotels:
        if any(w in norm_msg for w in ["o do", "cho do", "khach san do", "resort do", "so sanh", "cai nao", "giua"]):
            pinned_hotel_ids = [h["hotel_id"] for h in last_hotels[:4]]

    # Build enriched semantic search query
    query_parts = [user_message]
    if effective_filters.get("city") and normalize_vi(effective_filters["city"]) not in norm_msg:
        query_parts.append(effective_filters["city"])
    if pinned_hotel_ids:
        for h in last_hotels:
            if h["hotel_id"] in pinned_hotel_ids:
                query_parts.append(h["name"])
    elif is_followup and recent_messages:
        last_user = next((m["content"] for m in reversed(recent_messages) if m["role"] == "user"), "")
        if last_user and last_user != user_message:
            query_parts.append(last_user[:120])

    return {
        "signals": signals,
        "filters": effective_filters,
        "pinned_hotel_ids": pinned_hotel_ids,
        "enriched_query": " ".join(query_parts),
    }


def format_memory_context(
    profile: dict[str, Any],
    summary: str,
    last_hotels: list[dict[str, Any]],
) -> str:
    lines = []
    if profile:
        items = []
        if profile.get("user_name"):
            items.append(f"- Tên khách hàng: {profile['user_name']}")
        if profile.get("city"):
            items.append(f"- Điểm đến quan tâm: {profile['city']}")
        elif profile.get("region"):
            items.append(f"- Khu vực quan tâm: {profile['region']}")
        if profile.get("party_type"):
            items.append(f"- Đối tượng chuyến đi: {profile['party_type']}")
        if profile.get("stars"):
            items.append(f"- Hạng sao mong muốn: {profile['stars']} sao")
        if profile.get("budget_min") or profile.get("budget_max"):
            bmin = f"{profile['budget_min']:,}đ".replace(",", ".") if profile.get("budget_min") else "không giới hạn"
            bmax = f"{profile['budget_max']:,}đ".replace(",", ".") if profile.get("budget_max") else "không giới hạn"
            items.append(f"- Ngân sách tham khảo: {bmin} - {bmax}/đêm")
        if profile.get("amenities"):
            items.append(f"- Tiện ích ưu tiên: {', '.join(profile['amenities'])}")
        if items:
            lines.append("### HỒ SƠ & SỞ THÍCH ĐÃ GHI NHỚ CỦA KHÁCH HÀNG:\n" + "\n".join(items))

    if last_hotels:
        h_lines = [
            f"{i + 1}. [{h['hotel_id']}] {h['name']} ({h['city']}) - {h['stars']} sao - {h['price_display']}"
            for i, h in enumerate(last_hotels[:6])
        ]
        lines.append("### CÁC KHÁCH SẠN VỪA ĐƯỢC NHẮC TỚI TRONG CUỘC TRÒ CHUYỆN:\n" + "\n".join(h_lines))

    if summary:
        lines.append(f"### TÓM TẮT NGỮ CẢNH HỘI THOẠI TRƯỚC ĐÓ:\n{summary}")

    return "\n\n".join(lines) if lines else "Chưa có thông tin khách hàng từ các lượt trước."


def update_rolling_summary(
    existing_summary: str,
    user_message: str,
    assistant_reply: str,
    profile: dict[str, Any],
) -> str:
    """Maintain a compact rolling summary without requiring an extra LLM call."""
    parts = []
    if profile.get("user_name"):
        parts.append(f"Khách tên {profile['user_name']}")
    if profile.get("city"):
        parts.append(f"đang tìm phòng tại {profile['city']}")
    if profile.get("party_type"):
        parts.append(f"đi theo dạng {profile['party_type']}")
    if profile.get("budget_max"):
        parts.append(f"ngân sách tối đa ~{profile['budget_max']:,} VNĐ/đêm".replace(",", "."))
    if profile.get("stars"):
        parts.append(f"ưu tiên {profile['stars']} sao")

    note = f"Khách vừa hỏi: \"{user_message[:140]}\""
    if parts:
        return "; ".join(parts) + ". " + note
    return (existing_summary + " | " + note).strip(" |")[-450:]
