import time
from typing import Any

import httpx

from app.booking_manager import compute_estimated_total, get_missing_booking_fields
from app.config import Settings


class UnifiedLLMClient:
    """Supports Google Gemini API (recommended), OpenAI-compatible API, Ollama local, and intent-aware offline fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._ollama_models_cache: list[str] = []
        self._ollama_checked_at: float = 0.0
        self._gemini_failed_key: str = ""
        self._gemini_failed_at: float = 0.0

    async def list_ollama_models(self, force: bool = False) -> list[str]:
        now = time.monotonic()
        if not force and (now - self._ollama_checked_at) < 30.0:
            return self._ollama_models_cache
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(connect=1.0, read=2.0, write=1.0, pool=1.0)) as client:
                r = await client.get(f"{self.settings.ollama_base_url}/api/tags")
                r.raise_for_status()
                models = [m["name"] for m in r.json().get("models", []) if m.get("name")]
                self._ollama_models_cache = models
                self._ollama_checked_at = now
                return models
        except Exception:
            self._ollama_models_cache = []
            self._ollama_checked_at = now
            return []

    async def generate(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: str,
        rag_result: dict[str, Any],
        profile: dict[str, Any],
        intent: str = "hotel_search",
        booking_draft: dict[str, Any] | None = None,
        payment_request: dict[str, Any] | None = None,
        checkin_pass: dict[str, Any] | None = None,
        confirmed_bookings: list[dict[str, Any]] | None = None,
        last_hotels: list[dict[str, Any]] | None = None,
    ) -> tuple[str, str]:
        provider = self.settings.llm_provider

        if provider == "gemini":
            reply = await self._call_gemini(system_prompt, history, user_message)
            return reply, f"Google Gemini ({self.settings.gemini_model})"
        if provider == "openai":
            reply = await self._call_openai(system_prompt, history, user_message)
            return reply, f"OpenAI ({self.settings.openai_model})"
        if provider == "ollama":
            reply, used_model = await self._call_ollama(system_prompt, history, user_message)
            return reply, f"Ollama Local ({used_model})"

        gemini_recently_failed = (
            self._gemini_failed_key == self.settings.gemini_api_key
            and (time.time() - self._gemini_failed_at) < 300.0
        )
        if self.settings.gemini_api_key and not gemini_recently_failed:
            try:
                reply = await self._call_gemini(system_prompt, history, user_message)
                return reply, f"Google Gemini ({self.settings.gemini_model})"
            except Exception as e:
                safe_err = str(e).replace(self.settings.gemini_api_key, "***")
                print(f"[LLM] Gemini error (falling back): {safe_err}")
                self._gemini_failed_key = self.settings.gemini_api_key
                self._gemini_failed_at = time.time()

        if self.settings.openai_api_key:
            try:
                reply = await self._call_openai(system_prompt, history, user_message)
                return reply, f"OpenAI ({self.settings.openai_model})"
            except Exception as e:
                print(f"[LLM] OpenAI error (falling back): {e}")

        installed = await self.list_ollama_models()
        if installed:
            try:
                reply, used_model = await self._call_ollama(system_prompt, history, user_message, installed_models=installed)
                return reply, f"Ollama Local ({used_model})"
            except Exception as e:
                print(f"[LLM] Ollama error (falling back): {e}")

        reply = self._offline_concierge_reply(
            user_message=user_message,
            rag_result=rag_result,
            profile=profile,
            intent=intent,
            booking_draft=booking_draft or {},
            payment_request=payment_request,
            checkin_pass=checkin_pass,
            confirmed_bookings=confirmed_bookings or [],
            last_hotels=last_hotels or [],
        )
        return reply, "Smart RAG Offline"

    async def _call_gemini(
        self,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: str,
    ) -> str:
        if not self.settings.gemini_api_key:
            raise ValueError("Chưa nhập GEMINI_API_KEY. Hãy bấm '⚙️ Cài đặt AI' hoặc điền vào file .env.")

        api_key = self.settings.gemini_api_key
        if api_key.startswith("AQ."):
            url = (
                f"https://aiplatform.googleapis.com/v1/publishers/google/models/"
                f"{self.settings.gemini_model}:generateContent?key={api_key}"
            )
        else:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{self.settings.gemini_model}:generateContent?key={api_key}"
            )
        contents = []
        for msg in history:
            role = "user" if msg["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})
        contents.append({"role": "user", "parts": [{"text": user_message}]})

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.7,
                "topP": 0.92,
                "maxOutputTokens": 1800,
            },
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10.0, read=60.0, write=15.0, pool=10.0)) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code in (400, 403):
                err_msg = resp.json().get("error", {}).get("message", resp.text)
                raise ValueError(f"Gemini API Key không hợp lệ hoặc model sai: {err_msg}")
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini không trả về nội dung phản hồi.")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()

    async def _call_openai(
        self,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: str,
    ) -> str:
        if not self.settings.openai_api_key:
            raise ValueError("Chưa nhập OPENAI_API_KEY trong .env hoặc Cài đặt.")

        url = f"{self.settings.openai_base_url}/chat/completions"
        messages = [{"role": "system", "content": system_prompt}]
        for msg in history:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_message})

        payload = {
            "model": self.settings.openai_model,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": 1600,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10.0, read=60.0, write=15.0, pool=10.0)) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"].strip()

    async def _call_ollama(
        self,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: str,
        installed_models: list[str] | None = None,
    ) -> tuple[str, str]:
        models = installed_models if installed_models is not None else await self.list_ollama_models(force=True)
        model_to_use = self.settings.ollama_model
        if models and model_to_use not in models:
            matched = next((m for m in models if m.startswith(model_to_use.split(":")[0])), models[0])
            model_to_use = matched

        url = f"{self.settings.ollama_base_url}/api/chat"
        messages = [
            {"role": "system", "content": system_prompt},
            # Concise few-shot example so 3B local model ALWAYS speaks warmly like a real human consultant (zero robotic bullet lists!)
            {"role": "user", "content": "Mình muốn tìm chỗ nghỉ ở Đà Nẵng"},
            {
                "role": "assistant",
                "content": (
                    "Dạ em chào anh/chị ạ! Đà Nẵng thì đi mùa nào cũng thích mê, từ nghỉ dưỡng sát biển Mỹ Khê cho đến ở trung tâm ngắm cầu Rồng đều có nhiều chỗ đẹp lắm. "
                    "Để em chọn giúp anh/chị căn ưng ý nhất, mình dự định đi mấy người (cặp đôi hay gia đình ạ), thích không gian nghỉ dưỡng yên tĩnh sát biển hay ở khu trung tâm tiện ăn chơi, và ngân sách tầm khoảng bao nhiêu một đêm ạ?"
                ),
            },
        ]
        for msg in history[-4:]:
            messages.append({"role": msg["role"], "content": msg["content"][:420]})
        messages.append({"role": "user", "content": user_message})

        payload = {
            "model": model_to_use,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "temperature": 0.65,
                "num_ctx": 1536,
                "num_predict": 260,
            },
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=3.0, read=180.0, write=15.0, pool=5.0)) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["message"]["content"].strip(), model_to_use

    @staticmethod
    def _offline_concierge_reply(
        *,
        user_message: str,
        rag_result: dict[str, Any],
        profile: dict[str, Any],
        intent: str,
        booking_draft: dict[str, Any],
        payment_request: dict[str, Any] | None,
        checkin_pass: dict[str, Any] | None,
        confirmed_bookings: list[dict[str, Any]],
        last_hotels: list[dict[str, Any]],
    ) -> str:
        who = profile.get("user_name") or "anh/chị"

        if intent == "greeting":
            return (
                f"Chào {who}! Em là **Minh Anh** — chuyên viên tư vấn & đặt phòng của **Haibooking** ạ 😊\n\n"
                "Anh/chị đang dự định nghỉ dưỡng hay công tác ở thành phố nào để em chọn khách sạn phù hợp nhất cho mình nhé?"
            )
        if intent == "thanks":
            return f"Dạ không có gì ạ {who}! Cảm ơn mình đã tin tưởng **Haibooking**, cần hỗ trợ thêm cứ nhắn em nhé 😊"

        if checkin_pass:
            return (
                f"🎉 **Thanh toán chuyển khoản thành công rồi ạ {who}!**\n\n"
                f"**Haibooking** đã xác nhận đơn **`{checkin_pass['booking_code']}`** tại **{checkin_pass['hotel_name']}** "
                f"({checkin_pass['room_type']}, {checkin_pass['check_in']} → {checkin_pass['check_out']}) với tổng số tiền **{checkin_pass['total_display']}**.\n\n"
                "Em gửi ngay **Mã QR Check-in điện tử** ngay bên dưới — khi tới quầy lễ tân khách sạn, mình chỉ cần đưa mã QR này cùng CCCD là nhận phòng ngay lập tức ạ!"
            )

        if payment_request:
            return (
                f"Dạ vâng {who}, **Haibooking** đã tạo đơn chờ chuyển khoản **`{payment_request['booking_code']}`** cho **{payment_request['hotel_name']}** rồi ạ!\n\n"
                f"- **Số tiền chuyển khoản**: **{payment_request['amount_display']}**\n"
                f"- **Ngân hàng**: {payment_request['bank_name']}\n"
                f"- **Số tài khoản**: `{payment_request['account_number']}` ({payment_request['account_name']})\n"
                f"- **Nội dung chuyển khoản**: `{payment_request['transfer_memo']}`\n\n"
                "Mình quét mã **VietQR** ngay bên dưới, sau khi chuyển khoản xong hãy bấm nút **\"✅ Tôi đã chuyển khoản xong\"** (hoặc nhắn *\"đã chuyển khoản\"*) để em gửi ngay **Mã QR Check-in** nhé!"
            )

        if intent == "booking_status":
            if not confirmed_bookings:
                return f"Dạ hiện tại {who} chưa có đơn đặt phòng nào trên Haibooking ạ."
            lines = [f"Dạ đây là danh sách đơn đặt phòng của {who} trên **Haibooking**:"]
            for b in confirmed_bookings:
                st = "Đã thanh toán ✅" if b.get("payment_status") == "paid" else "Chờ thanh toán ⏳"
                lines.append(f"- **`{b['booking_code']}`** — **{b['hotel_name']}** ({b['check_in']} → {b['check_out']}) — {st}")
            return "\n".join(lines)

        if intent == "booking_cancel":
            return f"Dạ em đã hủy yêu cầu đặt phòng cho {who} rồi ạ. Khi nào muốn đặt lại trên Haibooking cứ nhắn em nhé!"

        if intent in ("booking", "booking_confirm"):
            missing = get_missing_booking_fields(booking_draft)
            lines = [f"Dạ vâng {who}, em hỗ trợ tư vấn và chốt phòng trực tiếp trên **Haibooking** cho mình ngay đây ạ!"]
            if booking_draft.get("hotel_name"):
                date_txt = (
                    f" ({booking_draft.get('check_in')} → {booking_draft.get('check_out')}, {booking_draft.get('nights', 1)} đêm)"
                    if booking_draft.get("check_in")
                    else ""
                )
                lines.append(f"- **Khách sạn**: {booking_draft['hotel_name']}{date_txt} · {booking_draft.get('num_guests', '2 người lớn')} · {booking_draft.get('num_rooms', 1)} phòng")
                if booking_draft.get("room_type"):
                    est = compute_estimated_total(booking_draft)
                    est_str = f" — Tổng tạm tính **{est:,} VNĐ**".replace(",", ".") if est else ""
                    lines.append(f"- **Hạng phòng đã chốt**: **{booking_draft['room_type']}** ({booking_draft.get('price_display', '')}){est_str}")
                elif booking_draft.get("room_options"):
                    lines.append("Em gửi các hạng phòng hiện có để mình chọn chốt luôn nhé:")
                    for idx, o in enumerate(booking_draft["room_options"], 1):
                        rec_badge = " ⭐ *(Khuyên dùng cho mình)*" if o.get("recommended") else ""
                        lines.append(f"  {idx}. **{o['name']}** — **{o['price_display']}**{rec_badge}: {o['note']}")
            elif last_hotels:
                picks = ", ".join(f"**{i + 1}. {h['name']}** ({h['price_display']})" for i, h in enumerate(last_hotels[:3]))
                lines.append(f"Mình muốn chốt khách sạn nào ạ: {picks}?")

            if not missing:
                lines.append("Em đã chốt đủ thông tin rồi ạ! Anh/chị bấm nút **Chốt & Chuyển khoản VietQR** ngay bên dưới để thanh toán và nhận **Mã QR Check-in** tức thì nhé.")
            else:
                lines.append(f"Anh/chị chọn trực tiếp hạng phòng ở thẻ bên dưới hoặc bổ sung giúp em: **{', '.join(missing)}** để em xuất mã VietQR chốt phòng ngay nhé!")
            return "\n\n".join(lines)

        hotels = rag_result.get("hotels", [])
        parts = []
        if hotels:
            parts.append(f"Dạ {who} tham khảo các lựa chọn nổi bật trên **Haibooking**:")
            for idx, h in enumerate(hotels[:3], 1):
                parts.append(
                    f"**{idx}. {h['name']}** ({h['stars']}★ — **{h['price_display']}**)\n"
                    f"- 📍 {h['address']}\n- 🛏️ {h['room_types']}\n- ✨ {h['amenities']}"
                )
        parts.append("Anh/chị ưng chỗ nào để em hỗ trợ đặt phòng và thanh toán chuyển khoản nhận mã QR Check-in ngay ạ?")
        return "\n\n".join(parts)
