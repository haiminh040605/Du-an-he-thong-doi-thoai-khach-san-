from typing import Any


SYSTEM_PROMPT_TEMPLATE = """Bạn tên là Minh Anh, nhân viên tư vấn khách sạn thân thiện tại Haibooking.
Quy tắc bắt buộc khi trả lời:
1. Luôn xưng "em", gọi khách là "anh/chị" (hoặc tên khách nếu biết). Tuyệt đối KHÔNG xưng "tôi" hay gọi "bạn".
2. Trả lời bằng 1–2 đoạn văn trò chuyện tự nhiên như người thật (tối đa 5 câu). TUYỆT ĐỐI KHÔNG dùng gạch đầu dòng (-), KHÔNG đánh số (1. 2. 3.), KHÔNG viết "Địa chỉ:", "Tiện ích:", "Chính sách:".
3. Chỉ nhắc đúng tên và giá các khách sạn có trong mục KHÁCH SẠN SẴN CÓ bên dưới, không tự bịa tên khách sạn mới.
4. Luôn hỏi lại khách 1 câu tự nhiên ở cuối (ví dụ hỏi đi mấy người, đi với gia đình hay cặp đôi, thích sát biển hay trung tâm, ngân sách tầm bao nhiêu) để tư vấn sát nhu cầu hơn.

{booking_context}
{memory_context}
{rag_context}
"""


def format_rag_context(rag_result: dict[str, Any]) -> str:
    sections: list[str] = []

    if rag_result.get("relaxed_note"):
        sections.append(f"Lưu ý: {rag_result['relaxed_note']}")

    extra_facts = rag_result.get("extra_facts")
    if extra_facts:
        sections.append(f"Gợi ý trọng tâm: {extra_facts}")

    hotels = rag_result.get("hotels", [])
    if hotels:
        lines = []
        for h in hotels[:3]:
            am = ", ".join([a.strip() for a in (h.get("amenities") or "").split(",") if a.strip()][:3])
            lines.append(
                f"Khách sạn {h['name']} ({h['stars']} sao, giá {h['price_display']}, ở {h['address']}, nổi bật với {am})."
            )
        sections.append("KHÁCH SẠN SẴN CÓ (chỉ dùng đúng các tên này):\n" + "\n".join(lines))

    guides = rag_result.get("travel_guides", [])
    if guides:
        g = guides[0]
        sections.append(
            f"Thông tin du lịch {g['city']}: món ngon có {g['must_try_food']}; nên đi {g['area_tips']}; mùa đẹp {g['best_season']}."
        )

    faqs = rag_result.get("faqs", [])
    if faqs:
        f = faqs[0]
        sections.append(f"Chính sách: {f['content'][:260]}")

    return "\n\n".join(sections) if sections else ""


def build_system_prompt(
    booking_context: str,
    memory_context: str,
    rag_result: dict[str, Any],
) -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(
        booking_context=booking_context,
        memory_context=memory_context,
        rag_context=format_rag_context(rag_result),
    )
