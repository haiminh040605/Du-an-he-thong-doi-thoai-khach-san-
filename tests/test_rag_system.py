"""End-to-end verification tests for Haibooking: Catalog + RAG + Hugging Face + VietQR Transfer + Check-in QR Pass."""
import os
import sys
import asyncio
import httpx

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.main import app


async def run_tests():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Verify Haibooking stats, catalog, cities & favicon
        stats_res = await client.get("/api/stats")
        assert stats_res.status_code == 200
        assert stats_res.json()["brand"] == "Haibooking"
        ds = stats_res.json()["datasets"]
        assert ds["total_hotels"] == 724
        assert ds["hf_dialogues"] >= 200 and ds["hf_playbooks"] >= 50 and ds["hf_tripadvisor"] >= 100
        print(f"[PASS] Haibooking loaded: {ds['total_hotels']} hotels + 3 Hugging Face datasets", flush=True)

        fav = await client.get("/favicon.ico")
        assert fav.status_code == 200

        cities = await client.get("/api/hotels/cities")
        assert cities.status_code == 200 and len(cities.json()["featured"]) >= 6
        cat = await client.get("/api/hotels/catalog", params={"city": "Quy Nhơn", "stars": 5})
        assert cat.status_code == 200 and cat.json()["total"] > 0
        print(f"[PASS] Luxury Website Catalog API works: {cat.json()['total']} 5-star hotels in Quy Nhơn", flush=True)

        # 2. Direct Web Booking -> VietQR PNG -> Confirm Payment -> Scannable Check-in QR PNG + Verify HTML page
        direct = await client.post(
            "/api/bookings/direct",
            json={
                "hotel_id": "VN277",
                "room_type": "Premier Room",
                "num_rooms": 1,
                "num_guests": "2 người lớn",
                "check_in": "25/11/2026",
                "check_out": "27/11/2026",
                "nights": 2,
                "guest_name": "Hồ Minh Hải",
                "guest_phone": "0788546664",
            },
        )
        assert direct.status_code == 200, direct.text
        bk_code = direct.json()["booking"]["booking_code"]
        assert bk_code.startswith("HBK-")
        assert direct.json()["booking"]["payment_status"] == "pending_payment"

        t_qr = await client.get(f"/api/payments/{bk_code}/transfer-qr")
        assert t_qr.status_code == 200 and t_qr.headers["content-type"] == "image/png" and len(t_qr.content) > 500
        print(f"[PASS] VietQR Transfer PNG generated for {bk_code} ({len(t_qr.content)} bytes)", flush=True)

        # Confirm bank transfer -> Check-in QR Pass issued!
        conf = await client.post(f"/api/payments/{bk_code}/confirm", json={})
        assert conf.status_code == 200, conf.text
        c_pass = conf.json()["checkin_pass"]
        assert c_pass["checkin_token"].startswith("HBK-")
        c_qr = await client.get(f"/api/bookings/{bk_code}/checkin-qr")
        assert c_qr.status_code == 200 and c_qr.headers["content-type"] == "image/png" and len(c_qr.content) > 500
        verify_page = await client.get(f"/checkin/{bk_code}", params={"token": c_pass["checkin_token"]})
        assert verify_page.status_code == 200 and "HAIBOOKING E-CHECKIN" in verify_page.text
        print(f"[PASS] Check-in QR PNG ({len(c_qr.content)} bytes) & Reception Verification Page verified!", flush=True)

        # 3. Conversational Chat Flow: Search -> "tôi muốn chuyển khoản" -> "tôi đã chuyển khoản xong" -> Check-in QR in Chat!
        c1 = await client.post("/api/chat", json={"message": "Tìm khách sạn FLC Luxury Resort Quy Nhon giúp tôi"})
        assert c1.status_code == 200, c1.text
        sid = c1.json()["session_id"]

        c2 = await client.post("/api/chat", json={"session_id": sid, "message": "tôi muốn chuyển khoản đặt phòng Premier Room sđt 0788546664"})
        assert c2.status_code == 200, c2.text
        assert c2.json()["intent"] == "payment_transfer"
        pay_req = c2.json()["message"]["sources"].get("payment_request")
        assert pay_req is not None and pay_req["booking_code"].startswith("HBK-")
        assert c2.json()["message"]["sources"]["hotels"] == [], "Should NOT show noisy hotel cards on payment turn"
        print(f"[PASS] Chat Payment Intent -> VietQR Card issued: {pay_req['booking_code']} ({pay_req['amount_display']})", flush=True)

        c3 = await client.post("/api/chat", json={"session_id": sid, "message": "tôi đã chuyển khoản thành công rồi gửi mã QR check in giúp tôi"})
        assert c3.status_code == 200, c3.text
        assert c3.json()["intent"] == "payment_completed"
        chat_pass = c3.json()["message"]["sources"].get("checkin_pass")
        assert chat_pass is not None and chat_pass["checkin_token"].startswith("HBK-")
        print(f"[PASS] Chat Transfer Completed -> Check-in QR Pass issued in chat: {chat_pass['checkin_token']}", flush=True)

        # Clean up test session & direct booking
        await client.delete(f"/api/sessions/{sid}")
        from app.main import db
        with db._connect() as conn:
            conn.execute("DELETE FROM bookings WHERE booking_code = ?", (bk_code,))
            conn.commit()
        print("[PASS] ALL HAIBOOKING V3 TESTS PASSED!", flush=True)


if __name__ == "__main__":
    asyncio.run(run_tests())
