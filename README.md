# 🏨 Hệ Thống Đối Thoại RAG Tư Vấn & Đặt Phòng Khách Sạn (Minh Anh Concierge v2)

Hệ thống chatbot tư vấn & đặt phòng khách sạn tích hợp **Google Gemini API** (kèm dự phòng Ollama Local), **Hybrid RAG trên 724 khách sạn Việt Nam + 3 bộ dữ liệu thực từ Hugging Face**, cùng **Bộ nhớ hội thoại & Quản lý đặt phòng lưu vĩnh viễn bằng SQLite**.

## 📚 Nguồn dữ liệu tích hợp (1.467+ bản ghi RAG)

1. **Dataset chính của bạn**:
   - `data/hotels_vietnam.csv`: **724 khách sạn & resort** tại 103 tỉnh/thành Việt Nam.
2. **3 Dataset tải trực tiếp từ Hugging Face** (đồng bộ qua `scripts/sync_huggingface_datasets.py`):
   - `5CD-AI/travel-multi-turn-chat-gemini` (**351 hội thoại đa lượt tiếng Việt** về du lịch & khách sạn).
   - `bitext/Bitext-hospitality-llm-chatbot-training-dataset` (**114 kịch bản nghiệp vụ lễ tân** phủ 19 nhóm intent: đặt/đổi/hủy phòng, check-in/out, hoàn tiền, hóa đơn, hành lý, thú cưng...).
   - `hienbm/tripadvisor_vietnam` (**250 đánh giá thực tế** của du khách tại Việt Nam).
3. **Bộ tri thức chuyên sâu Việt Nam**:
   - `data/hotel_faq_concierge.json` (12 chủ đề FAQ khách sạn) & `data/vietnam_travel_guide.json` (16 cẩm nang thành phố).

## ✨ Tính năng nổi bật

- **Hiểu đúng ý định khách hàng (Intent + Booking Flow)**: Hiểu chào hỏi, tìm khách sạn, hỏi chi tiết/so sánh, chính sách FAQ và **quy trình đặt phòng nhiều lượt** (*"đặt tôi 1 phòng đi"* → hỏi chọn khách sạn, ngày nhận/số đêm, tên & SĐT → chốt đơn xuất mã `BK-XXXX` & tính tổng tiền, lưu vào SQLite).
- **Nhớ lịch sử hội thoại bền vững**: Tự động trích xuất & lưu hồ sơ khách hàng, danh sách khách sạn đang bàn, phiếu đặt phòng đang dở và các đơn đã chốt.
- **Google Gemini API + Ollama Local**: Dán **Gemini API Key miễn phí** (lấy tại https://aistudio.google.com/apikey) vào nút **⚙️ Cài đặt AI** trên web hoặc file `.env` để dùng `gemini-2.5-flash`. Khi chưa dán key, hệ thống tự chạy bằng **Ollama Local** (`qwen2.5:3b` / `qwen2.5:7b`).

## 🚀 Cách chạy

```powershell
# Khởi động server (hoặc nhấp đúp file run.bat)
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# (Tùy chọn) Đồng bộ lại dữ liệu từ Hugging Face
python scripts/sync_huggingface_datasets.py
```

Mở trình duyệt tại: **http://127.0.0.1:8000**
