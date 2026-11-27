/* Haibooking — Luxury Hotel Website + AI RAG Concierge + VietQR & QR Check-in */
let currentView = "explore";
let currentSessionId = null;
let isSending = false;

const catalogState = {
  q: "",
  city: "",
  region: "",
  stars: "",
  maxPrice: "",
  sort: "featured",
  vibe: "all",
  page: 1,
  pageSize: 9,
  total: 0,
};

let wishlistIds = [];
try {
  wishlistIds = JSON.parse(localStorage.getItem("haibooking_wishlist") || "[]");
  if (!Array.isArray(wishlistIds)) wishlistIds = [];
} catch {
  wishlistIds = [];
}

function updateWishlistBadges() {
  const c = wishlistIds.length;
  const navEl = document.getElementById("wishlistCount");
  const vibeEl = document.getElementById("vibeWishCount");
  if (navEl) navEl.textContent = String(c);
  if (vibeEl) vibeEl.textContent = String(c);
}

function toggleWishlist(hotelId, evt) {
  if (evt) evt.stopPropagation();
  const idx = wishlistIds.indexOf(hotelId);
  if (idx >= 0) {
    wishlistIds.splice(idx, 1);
    showToast("Đã bỏ khỏi danh sách yêu thích");
  } else {
    wishlistIds.push(hotelId);
    showToast("❤️ Đã lưu vào khách sạn yêu thích!");
  }
  localStorage.setItem("haibooking_wishlist", JSON.stringify(wishlistIds));
  updateWishlistBadges();
  loadCatalog();
}
window.toggleWishlist = toggleWishlist;

function computeGuestScore(hotel) {
  const num = parseInt(String(hotel.hotel_id || "10").replace(/\D/g, ""), 10) || 10;
  const stars = Number(hotel.stars || 4);
  const base = stars >= 5 ? 9.2 : stars === 4 ? 8.7 : 8.3;
  const score = Math.min(9.9, base + ((num % 7) * 0.1)).toFixed(1);
  const label = Number(score) >= 9.4 ? "Tuyệt vời" : Number(score) >= 9.0 ? "Xuất sắc" : "Rất tốt";
  return { score, label };
}

// DOM refs
const providerBadgeEl = document.getElementById("providerBadge");
const geminiBannerEl = document.getElementById("geminiBanner");
const bookingCountBadgeEl = document.getElementById("bookingCountBadge");
const toastEl = document.getElementById("toast");

// Explore refs
const destinationsGridEl = document.getElementById("destinationsGrid");
const catalogGridEl = document.getElementById("catalogGrid");
const catalogHeadingEl = document.getElementById("catalogHeading");
const catalogCountTextEl = document.getElementById("catalogCountText");
const cityDatalistEl = document.getElementById("cityDatalist");
const clearFiltersBtn = document.getElementById("clearFiltersBtn");
const prevPageBtn = document.getElementById("prevPageBtn");
const nextPageBtn = document.getElementById("nextPageBtn");
const pageIndicatorEl = document.getElementById("pageIndicator");
const footerDatasetSummaryEl = document.getElementById("footerDatasetSummary");

// Chat refs
const sessionListEl = document.getElementById("sessionList");
const messagesEl = document.getElementById("messagesContainer");
const welcomeEl = document.getElementById("welcomeState");
const memoryEl = document.getElementById("memoryContent");
const titleEl = document.getElementById("currentSessionTitle");
const datasetStatsEl = document.getElementById("datasetStats");
const messageInput = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const chatForm = document.getElementById("chatForm");
const newChatBtn = document.getElementById("newChatBtn");

// Bookings wallet refs
const bookingsWalletGridEl = document.getElementById("bookingsWalletGrid");

// Modals
const hotelModal = document.getElementById("hotelModal");
const hotelModalBody = document.getElementById("hotelModalBody");
const paymentModal = document.getElementById("paymentModal");
const paymentModalTitle = document.getElementById("paymentModalTitle");
const paymentModalBody = document.getElementById("paymentModalBody");
const settingsModal = document.getElementById("settingsModal");
const settingsForm = document.getElementById("settingsForm");

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => toastEl.classList.add("hidden"), 2800);
}

function copyText(text, label = "Đã sao chép") {
  navigator.clipboard?.writeText(text).then(() => showToast(`✅ ${label}: ${text}`)).catch(() => showToast(text));
}
window.copyText = copyText;

const chatWidgetEl = document.getElementById("chatWidget");
const floatingAiBtnEl = document.getElementById("floatingAiBtn");
const cwHistoryDrawerEl = document.getElementById("cwHistoryDrawer");

function openChatWidget() {
  chatWidgetEl?.classList.remove("hidden");
  floatingAiBtnEl?.classList.add("hidden");
  loadSessions();
  setTimeout(() => messageInput?.focus(), 60);
}
window.openChatWidget = openChatWidget;

function closeChatWidget() {
  chatWidgetEl?.classList.add("hidden");
  floatingAiBtnEl?.classList.remove("hidden");
}
window.closeChatWidget = closeChatWidget;

function switchView(viewName) {
  if (viewName === "chat") {
    openChatWidget();
    return;
  }
  currentView = viewName;
  document.querySelectorAll(".nav-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewName);
  });
  document.getElementById("viewExplore")?.classList.toggle("active", viewName === "explore");
  document.getElementById("viewBookings")?.classList.toggle("active", viewName === "bookings");
  if (viewName === "bookings") {
    loadBookingsWallet();
  }
}
window.switchView = switchView;

document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});
document.getElementById("brandHomeLink")?.addEventListener("click", (e) => {
  e.preventDefault();
  switchView("explore");
});
floatingAiBtnEl?.addEventListener("click", openChatWidget);
document.getElementById("cwCloseBtn")?.addEventListener("click", closeChatWidget);
document.getElementById("cwExpandBtn")?.addEventListener("click", () => {
  chatWidgetEl?.classList.toggle("expanded");
});
document.getElementById("cwToggleHistoryBtn")?.addEventListener("click", () => {
  cwHistoryDrawerEl?.classList.toggle("hidden");
});
document.getElementById("cwCloseHistoryBtn")?.addEventListener("click", () => {
  cwHistoryDrawerEl?.classList.add("hidden");
});
document.getElementById("heroAskAiBtn")?.addEventListener("click", () => {
  const q = document.getElementById("searchQuery").value.trim();
  const stars = document.getElementById("searchStars").value;
  const maxP = document.getElementById("searchMaxPrice").value;
  openChatWidget();
  if (q || stars || maxP) {
    let prompt = "Tư vấn giúp mình khách sạn";
    if (stars) prompt += ` ${stars} sao`;
    if (q) prompt += ` ở ${q}`;
    if (maxP) prompt += ` dưới ${(Number(maxP) / 1_000_000).toFixed(1).replace(".0", "")} triệu`;
    prompt += " trên Haibooking nhé!";
    sendMessage(prompt);
  }
});

// Close modal triggers
document.querySelectorAll("[data-close]").forEach((el) => {
  el.addEventListener("click", () => {
    const id = el.getAttribute("data-close");
    document.getElementById(id)?.classList.add("hidden");
  });
});

/* =========================================================
   MARKDOWN & PAYMENT / CHECK-IN QR CARDS
========================================================= */
function renderMarkdown(md) {
  const safe = escapeHtml(md || "");
  const lines = safe.split("\n");
  let html = "";
  let inList = false;

  for (const rawLine of lines) {
    let line = rawLine
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener" style="color:var(--gold-bright);text-decoration:underline;">$1 ↗</a>')
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`(.+?)`/g, "<code>$1</code>");

    if (line.trim().startsWith("&gt; ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<blockquote>${line.trim().slice(5)}</blockquote>`;
    } else if (/^\s*[-•]\s+/.test(line)) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${line.replace(/^\s*[-•]\s+/, "")}</li>`;
    } else if (line.trim() === "") {
      if (inList) { html += "</ul>"; inList = false; }
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${line}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

function buildPaymentCardHtml(pay, inChat = true) {
  const isPaid = pay.payment_status === "paid";
  return `
    <div class="pay-card" data-booking-code="${escapeHtml(pay.booking_code)}">
      <div class="pay-card-head">
        <h4>💳 Chuyển khoản VietQR — Haibooking</h4>
        <span class="${isPaid ? "status-pill-paid" : "status-pill-pending"}">${isPaid ? "✅ Đã thanh toán" : "⏳ Chờ chuyển khoản"}</span>
      </div>
      <div class="pay-card-grid">
        <div class="qr-box">
          <img src="${escapeHtml(pay.qr_url)}?t=${Date.now()}" alt="VietQR Haibooking" />
          <span>Quét VietQR bằng App Ngân hàng</span>
        </div>
        <div class="bank-rows">
          <div class="bank-row"><span>Khách sạn:</span><strong>${escapeHtml(pay.hotel_name)}</strong></div>
          <div class="bank-row"><span>Hạng phòng:</span><span>${escapeHtml(pay.room_type)} (${pay.num_rooms} phòng · ${pay.nights} đêm)</span></div>
          <div class="bank-row"><span>Ngân hàng:</span><strong>${escapeHtml(pay.bank_name)}</strong></div>
          <div class="bank-row">
            <span>Số tài khoản:</span>
            <span><strong>${escapeHtml(pay.account_number)}</strong>
              <button type="button" class="copy-inline" onclick="copyText('${escapeHtml(pay.account_number)}','STK')">Copy</button>
            </span>
          </div>
          <div class="bank-row"><span>Chủ tài khoản:</span><strong>${escapeHtml(pay.account_name)}</strong></div>
          <div class="bank-row">
            <span>Số tiền:</span>
            <span><strong style="color:#b45309;font-size:15px;">${escapeHtml(pay.amount_display)}</strong>
              <button type="button" class="copy-inline" onclick="copyText('${pay.amount}','Số tiền')">Copy</button>
            </span>
          </div>
          <div class="bank-row">
            <span>Nội dung CK:</span>
            <span><code>${escapeHtml(pay.transfer_memo)}</code>
              <button type="button" class="copy-inline" onclick="copyText('${escapeHtml(pay.transfer_memo)}','Nội dung CK')">Copy</button>
            </span>
          </div>
        </div>
      </div>
      ${
        !isPaid
          ? `<div class="pay-card-actions">
              <button type="button" class="btn-emerald" onclick="confirmBankTransfer('${escapeHtml(pay.booking_code)}', ${inChat ? "true" : "false"})">
                ✅ Tôi đã chuyển khoản xong — Nhận mã QR Check-in ngay
              </button>
            </div>`
          : ""
      }
    </div>
  `;
}

function buildCheckinPassHtml(pass) {
  return `
    <div class="checkin-pass-card">
      <div class="checkin-pass-head">
        <h4>🧾 HÓA ĐƠN THANH TOÁN &amp; MÃ QR CHECK-IN · HAIBOOKING</h4>
        <span class="status-pill-paid">✅ ĐÃ THANH TOÁN</span>
      </div>
      <div class="checkin-pass-grid">
        <div class="qr-box">
          <img src="${escapeHtml(pass.qr_url)}?t=${Date.now()}" alt="QR Check-in Haibooking" />
          <span style="color:#0e603d;">Quét / đưa mã này tại Lễ tân</span>
        </div>
        <div class="checkin-info">
          <div>Số hóa đơn: <strong>${escapeHtml(pass.invoice_no || ("HD-" + pass.booking_code))}</strong> · Mã đơn: <strong>${escapeHtml(pass.booking_code)}</strong></div>
          <div>Khách sạn: <strong>${escapeHtml(pass.hotel_name)}</strong></div>
          ${pass.hotel_address ? `<div style="opacity:0.9;font-size:12px;">📍 ${escapeHtml(pass.hotel_address)}</div>` : ""}
          <div>Hạng phòng: <strong>${escapeHtml(pass.room_type)}</strong> · ${pass.num_rooms} phòng (${escapeHtml(pass.num_guests)})</div>
          <div>Nhận / Trả: <strong>14:00 ${escapeHtml(pass.check_in)} → 12:00 ${escapeHtml(pass.check_out)}</strong> (${pass.nights} đêm)</div>
          <div>Khách hàng: ${escapeHtml(pass.guest_name)} · ${escapeHtml(pass.guest_phone)}</div>
          <div>Tổng đã thanh toán: <strong>${escapeHtml(pass.total_display)}</strong> (VietQR · Đã gồm VAT)</div>
          <div class="checkin-token-pill">QR CHECK-IN: ${escapeHtml(pass.checkin_token)}</div>
        </div>
      </div>
      <div class="checkin-actions">
        <a class="btn-pass-dl" href="${escapeHtml(pass.verify_url)}" target="_blank" rel="noopener">🧾 Xem &amp; In Hóa đơn (PDF) ↗</a>
        <a class="btn-pass-verify" href="${escapeHtml(pass.qr_url)}" download="Haibooking-QR-${escapeHtml(pass.booking_code)}.png">⬇️ Tải mã QR Check-in (PNG)</a>
      </div>
    </div>
  `;
}

async function confirmBankTransfer(bookingCode, fromChat = false) {
  showToast("⏳ Đang xác nhận chuyển khoản & khởi tạo mã QR Check-in...");
  try {
    const res = await fetch(`/api/payments/${encodeURIComponent(bookingCode)}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: fromChat ? currentSessionId : null }),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(`⚠️ ${data.detail || "Không thể xác nhận thanh toán"}`);
      return;
    }
    showToast("🎉 Chuyển khoản thành công! Đã phát hành Mã QR Check-in Haibooking.");

    if (fromChat && data.chat_message) {
      appendMessage("assistant", data.chat_message.content, data.chat_message.sources);
      if (currentSessionId) {
        const sRes = await fetch(`/api/sessions/${currentSessionId}/messages`);
        if (sRes.ok) {
          const sData = await sRes.json();
          renderMemory(sData.session);
        }
      }
    } else {
      // Show Check-in Pass inside payment modal
      paymentModalTitle.textContent = "🎫 Thanh toán thành công — Mã QR Check-in Haibooking";
      paymentModalBody.innerHTML = buildCheckinPassHtml(data.checkin_pass);
      paymentModal.classList.remove("hidden");
    }
    await loadBookingsBadge();
    if (currentView === "bookings") await loadBookingsWallet();
  } catch (err) {
    showToast(`⚠️ Lỗi mạng: ${err.message}`);
  }
}
window.confirmBankTransfer = confirmBankTransfer;

/* =========================================================
   EXPLORE: DESTINATIONS + 724 HOTEL CATALOG + DETAIL MODAL
========================================================= */
async function loadPopularCities() {
  const res = await fetch("/api/hotels/cities");
  const data = await res.json();

  cityDatalistEl.innerHTML = data.all_cities
    .map((c) => `<option value="${escapeHtml(c)}"></option>`)
    .join("");

  destinationsGridEl.innerHTML = data.featured
    .slice(0, 6)
    .map(
      (d) => `
      <div class="dest-card ${catalogState.city === d.city ? "selected" : ""}" data-city="${escapeHtml(d.city)}">
        <img src="${escapeHtml(d.image_url)}" alt="${escapeHtml(d.city)}" loading="lazy" />
        <div class="dest-card-overlay">
          <div class="dest-card-name">${escapeHtml(d.city.split(",")[0])}</div>
          <div class="dest-card-count">${d.count} khách sạn &amp; resort</div>
        </div>
      </div>`
    )
    .join("");

  destinationsGridEl.querySelectorAll(".dest-card").forEach((card) => {
    card.addEventListener("click", () => {
      const city = card.getAttribute("data-city");
      catalogState.city = catalogState.city === city ? "" : city;
      catalogState.q = "";
      catalogState.page = 1;
      document.getElementById("searchQuery").value = catalogState.city;
      updateFilterUI();
      loadCatalog();
      document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
    });
  });
}

function updateFilterUI() {
  const hasFilter = Boolean(catalogState.q || catalogState.city || catalogState.region || catalogState.stars || catalogState.maxPrice);
  clearFiltersBtn.classList.toggle("hidden", !hasFilter);
  destinationsGridEl.querySelectorAll(".dest-card").forEach((card) => {
    card.classList.toggle("selected", card.getAttribute("data-city") === catalogState.city && Boolean(catalogState.city));
  });
}

async function loadCatalog() {
  const params = new URLSearchParams({
    page: String(catalogState.page),
    page_size: String(catalogState.pageSize),
    sort: catalogState.sort,
  });
  if (catalogState.q) params.set("q", catalogState.q);
  if (catalogState.city) params.set("city", catalogState.city);
  if (catalogState.region) params.set("region", catalogState.region);
  if (catalogState.stars) params.set("stars", catalogState.stars);
  if (catalogState.maxPrice) params.set("max_price", catalogState.maxPrice);

  const res = await fetch(`/api/hotels/catalog?${params.toString()}`);
  const data = await res.json();
  let hotelsList = data.hotels || [];
  let totalMatches = data.total;

  if (catalogState.vibe === "wishlist") {
    const allRes = await fetch(`/api/hotels/catalog?page=1&page_size=750`);
    const allData = await allRes.json();
    const favs = (allData.hotels || []).filter((h) => wishlistIds.includes(h.hotel_id));
    totalMatches = favs.length;
    const start = (catalogState.page - 1) * catalogState.pageSize;
    hotelsList = favs.slice(start, start + catalogState.pageSize);
  }
  catalogState.total = totalMatches;

  catalogHeadingEl.textContent =
    catalogState.vibe === "wishlist"
      ? "❤️ Khách sạn yêu thích bạn đã lưu"
      : catalogState.city
      ? `Khách sạn & Resort tại ${catalogState.city}`
      : catalogState.q
      ? `Kết quả tìm kiếm "${catalogState.q}"`
      : "Bộ sưu tập Khách sạn & Resort nổi bật";
  catalogCountTextEl.textContent = `Tìm thấy ${totalMatches} chỗ nghỉ phù hợp trên Haibooking`;

  if (hotelsList.length === 0) {
    catalogGridEl.innerHTML =
      catalogState.vibe === "wishlist"
        ? `<div style="grid-column:1/-1;text-align:center;padding:48px;color:#64747b;">Bạn chưa lưu khách sạn nào. Hãy bấm biểu tượng <strong>🤍</strong> trên ảnh khách sạn để lưu lại nhé!</div>`
        : `<div style="grid-column:1/-1;text-align:center;padding:42px;color:#64747b;">Không tìm thấy khách sạn khớp bộ lọc. Hãy nới rộng ngân sách hoặc hỏi <strong>Trợ lý AI Haibooking</strong> nhé!</div>`;
  } else {
    catalogGridEl.innerHTML = hotelsList
      .map((h) => {
        const amList = (h.amenities || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .slice(0, 3);
        const isSaved = wishlistIds.includes(h.hotel_id);
        const { score, label } = computeGuestScore(h);
        const origPrice = Math.round((Number(h.price_vnd || 1000000) * 1.14) / 50000) * 50000;
        const origDisplay = `${origPrice.toLocaleString("vi-VN")} VNĐ`;
        return `
          <article class="stay-card">
            <div class="stay-media" onclick="openHotelModal('${escapeHtml(h.hotel_id)}')">
              <img src="${escapeHtml(h.image_url)}" alt="${escapeHtml(h.name)}" loading="lazy" />
              <span class="stay-star-pill">${"★".repeat(h.stars || 0)} ${h.stars} sao</span>
              <button type="button" class="stay-wish-btn ${isSaved ? "saved" : ""}" onclick="toggleWishlist('${escapeHtml(h.hotel_id)}', event)" title="${isSaved ? "Bỏ yêu thích" : "Lưu khách sạn"}">${isSaved ? "❤️" : "🤍"}</button>
              <span class="stay-discount-pill">-12% Giá Thành Viên</span>
            </div>
            <div class="stay-body">
              <div class="stay-top-meta">
                <div class="stay-loc">📍 ${escapeHtml(h.district)}, ${escapeHtml(h.city)}</div>
                <div class="stay-score">
                  <span>${label}</span>
                  <span class="stay-score-num">${score}</span>
                </div>
              </div>
              <h3 class="stay-title" onclick="openHotelModal('${escapeHtml(h.hotel_id)}')">${escapeHtml(h.name)}</h3>
              <p class="stay-desc">${escapeHtml(h.description)}</p>
              <div class="stay-amenities">
                ${amList.map((a) => `<span class="amenity-chip">${escapeHtml(a)}</span>`).join("")}
              </div>
              <div class="stay-perks">
                <span>✓ Miễn phí hủy 24h</span>
                <span>✓ QR Check-in tức thì</span>
              </div>
              <div class="stay-footer">
                <div>
                  <div class="stay-price-old">${origDisplay}</div>
                  <div class="stay-price">${escapeHtml(h.price_display)}</div>
                  <div class="stay-tax-note">Đã gồm thuế &amp; phí</div>
                </div>
                <div class="stay-actions">
                  <button class="btn-card-ai" onclick="askAiAboutHotel('${escapeHtml(h.hotel_id)}','${escapeHtml(h.name.replace(/'/g, ""))}')">💬 Hỏi AI</button>
                  <button class="btn-card-book" onclick="openHotelModal('${escapeHtml(h.hotel_id)}')">Đặt phòng</button>
                </div>
              </div>
            </div>
          </article>
        `;
      })
      .join("");
  }

  const totalPages = Math.max(1, Math.ceil(totalMatches / catalogState.pageSize));
  pageIndicatorEl.textContent = `Trang ${catalogState.page} / ${totalPages}`;
  prevPageBtn.disabled = catalogState.page <= 1;
  nextPageBtn.disabled = catalogState.page >= totalPages;
}

function askAiAboutHotel(hotelId, hotelName) {
  switchView("chat");
  sendMessage(`Tư vấn chi tiết giúp mình về ${hotelName} (${hotelId}) nhé: hạng phòng nào đẹp, tiện ích có gì nổi bật và nếu muốn đặt phòng thì giá thế nào?`);
}
window.askAiAboutHotel = askAiAboutHotel;

async function openHotelModal(hotelId) {
  const res = await fetch(`/api/hotels/${encodeURIComponent(hotelId)}`);
  if (!res.ok) return;
  const h = await res.json();

  const rooms = (h.room_types || "Deluxe Room")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  const today = new Date();
  const d1 = new Date(today.getTime() + 86400000);
  const d2 = new Date(today.getTime() + 86400000 * 3);
  const fmtInput = (dt) => dt.toISOString().slice(0, 10);
  const heroCi = document.getElementById("searchCheckIn")?.value || fmtInput(d1);
  const heroCo = document.getElementById("searchCheckOut")?.value || fmtInput(d2);

  hotelModalBody.innerHTML = `
    <div class="hotel-modal-hero">
      <img src="${escapeHtml(h.image_url)}" alt="${escapeHtml(h.name)}" />
      <div class="hotel-modal-hero-overlay">
        <div style="color:#ebd08f;font-size:13px;font-weight:700;">${"★".repeat(h.stars)} · ${escapeHtml(h.city)} (${escapeHtml(h.hotel_id)})</div>
        <h2>${escapeHtml(h.name)}</h2>
        <div style="font-size:13px;opacity:0.9;margin-top:4px;">📍 ${escapeHtml(h.address)}</div>
      </div>
    </div>
    <div class="hotel-modal-content">
      <div class="detail-list">
        <p><strong>Giới thiệu:</strong> ${escapeHtml(h.description)}</p>
        <p><strong>✨ Tiện ích nổi bật:</strong> ${escapeHtml(h.amenities)}</p>
        <p><strong>🗺️ Địa điểm gần đó:</strong> ${escapeHtml(h.nearby)}</p>
        <p><strong>📋 Chính sách khách sạn:</strong> ${escapeHtml(h.policy)}</p>
        <button type="button" class="btn-outline" onclick="document.getElementById('hotelModal').classList.add('hidden'); askAiAboutHotel('${escapeHtml(h.hotel_id)}','${escapeHtml(h.name.replace(/'/g, ""))}')">
          ✨ Hỏi thêm Minh Anh AI về khách sạn này
        </button>
      </div>
      <form id="directBookingForm" class="booking-form-box">
        <h4>Đặt phòng trực tiếp — Haibooking</h4>
        <label class="field">
          <span>Chọn hạng phòng</span>
          <select id="bkRoomType">
            ${rooms.map((r) => `<option value="${escapeHtml(r)}">${escapeHtml(r)}</option>`).join("")}
          </select>
        </label>
        <div class="field-row">
          <label class="field">
            <span>Ngày nhận phòng</span>
            <input type="date" id="bkCheckIn" value="${heroCi}" required />
          </label>
          <label class="field">
            <span>Ngày trả phòng</span>
            <input type="date" id="bkCheckOut" value="${heroCo}" required />
          </label>
        </div>
        <div class="field-row">
          <label class="field">
            <span>Số phòng</span>
            <input type="number" id="bkNumRooms" min="1" max="10" value="1" required />
          </label>
          <label class="field">
            <span>Số khách</span>
            <input type="text" id="bkNumGuests" value="2 người lớn" required />
          </label>
        </div>
        <div class="field-row">
          <label class="field">
            <span>Họ tên người đặt</span>
            <input type="text" id="bkGuestName" value="${escapeHtml(currentUser?.full_name || "")}" placeholder="VD: Nguyễn Minh Hải" required />
          </label>
          <label class="field">
            <span>Số điện thoại</span>
            <input type="tel" id="bkGuestPhone" value="${escapeHtml(currentUser?.phone || "")}" placeholder="VD: 0912345678" required />
          </label>
        </div>
        <label class="field">
          <span>Phương thức thanh toán</span>
          <select id="bkPaymentMethod">
            <option value="bank_transfer">💳 Chuyển khoản VietQR (Nhận ngay Mã QR Check-in)</option>
            <option value="cash_at_hotel">💵 Thanh toán Tiền mặt tại khách sạn (Nhận Mã Giữ Phòng)</option>
          </select>
        </label>
        <div class="total-preview">
          <span id="bkSummaryLabel">2 đêm × 1 phòng</span>
          <strong id="bkTotalValue">${(h.price_vnd * 2).toLocaleString("vi-VN")} VNĐ</strong>
        </div>
        <button type="submit" class="btn-gold full-width">✅ Xác nhận đặt phòng trên Haibooking</button>
      </form>
    </div>
  `;

  const ciEl = document.getElementById("bkCheckIn");
  const coEl = document.getElementById("bkCheckOut");
  const nrEl = document.getElementById("bkNumRooms");
  const calc = () => {
    const dt1 = new Date(ciEl.value);
    const dt2 = new Date(coEl.value);
    const nights = Math.max(1, Math.round((dt2 - dt1) / 86400000) || 1);
    const roomsCnt = Math.max(1, Number(nrEl.value) || 1);
    const total = h.price_vnd * nights * roomsCnt;
    document.getElementById("bkSummaryLabel").textContent = `${nights} đêm × ${roomsCnt} phòng`;
    document.getElementById("bkTotalValue").textContent = `${total.toLocaleString("vi-VN")} VNĐ`;
    return { nights, roomsCnt };
  };
  ciEl.addEventListener("change", calc);
  coEl.addEventListener("change", calc);
  nrEl.addEventListener("input", calc);

  document.getElementById("directBookingForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const { nights, roomsCnt } = calc();
    const fmtVi = (iso) => {
      const [y, m, d] = iso.split("-");
      return `${d}/${m}/${y}`;
    };
    const payload = {
      hotel_id: h.hotel_id,
      room_type: document.getElementById("bkRoomType").value,
      num_rooms: roomsCnt,
      num_guests: document.getElementById("bkNumGuests").value,
      check_in: fmtVi(ciEl.value),
      check_out: fmtVi(coEl.value),
      nights,
      guest_name: document.getElementById("bkGuestName").value,
      guest_phone: document.getElementById("bkGuestPhone").value,
      payment_method: document.getElementById("bkPaymentMethod").value,
      session_id: currentSessionId,
    };
    const r = await fetch("/api/bookings/direct", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const resData = await r.json();
    if (!r.ok) {
      showToast(`⚠️ ${resData.detail || "Lỗi tạo đơn đặt phòng"}`);
      return;
    }
    hotelModal.classList.add("hidden");
    if (resData.cash_voucher) {
      resData.cash_voucher.total_display = `${Number(resData.cash_voucher.total_price || 0).toLocaleString("vi-VN")} VNĐ`;
      paymentModalTitle.textContent = `💵 Giữ phòng thành công — ${resData.booking.booking_code}`;
      paymentModalBody.innerHTML = buildCashVoucherHtml(resData.cash_voucher, false);
    } else {
      paymentModalTitle.textContent = `💳 Thanh toán VietQR — ${resData.booking.booking_code}`;
      paymentModalBody.innerHTML = buildPaymentCardHtml(resData.transfer_info, false);
    }
    paymentModal.classList.remove("hidden");
    await loadBookingsBadge();
  });

  hotelModal.classList.remove("hidden");
}
window.openHotelModal = openHotelModal;

// Search & Filter Listeners
document.getElementById("heroSearchForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const val = document.getElementById("searchQuery").value.trim();
  catalogState.q = val;
  catalogState.city = "";
  catalogState.stars = document.getElementById("searchStars").value;
  catalogState.maxPrice = document.getElementById("searchMaxPrice").value;
  catalogState.page = 1;
  updateFilterUI();
  loadCatalog();
  document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
});

document.getElementById("catalogRegion").addEventListener("change", (e) => {
  catalogState.region = e.target.value;
  catalogState.page = 1;
  updateFilterUI();
  loadCatalog();
});

document.getElementById("catalogSort").addEventListener("change", (e) => {
  catalogState.sort = e.target.value;
  catalogState.page = 1;
  loadCatalog();
});

clearFiltersBtn.addEventListener("click", () => {
  catalogState.q = "";
  catalogState.city = "";
  catalogState.region = "";
  catalogState.stars = "";
  catalogState.maxPrice = "";
  catalogState.page = 1;
  document.getElementById("searchQuery").value = "";
  document.getElementById("searchStars").value = "";
  document.getElementById("searchMaxPrice").value = "";
  document.getElementById("catalogRegion").value = "";
  updateFilterUI();
  loadCatalog();
});

prevPageBtn.addEventListener("click", () => {
  if (catalogState.page > 1) {
    catalogState.page--;
    loadCatalog();
    document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
  }
});

nextPageBtn.addEventListener("click", () => {
  const maxPage = Math.ceil(catalogState.total / catalogState.pageSize);
  if (catalogState.page < maxPage) {
    catalogState.page++;
    loadCatalog();
    document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
  }
});

/* =========================================================
   BOOKINGS WALLET VIEW
========================================================= */
async function loadBookingsBadge() {
  const res = await fetch("/api/bookings");
  const data = await res.json();
  const activeCount = (data.bookings || []).filter((b) => b.status !== "cancelled").length;
  bookingCountBadgeEl.textContent = String(activeCount);
  bookingCountBadgeEl.classList.toggle("hidden", activeCount === 0);
}

async function loadBookingsWallet() {
  const res = await fetch("/api/bookings");
  const data = await res.json();
  const bookings = data.bookings || [];
  await loadBookingsBadge();

  if (bookings.length === 0) {
    bookingsWalletGridEl.innerHTML = `<div style="grid-column:1/-1;background:#fff;border:1px solid #e6e0d4;border-radius:16px;padding:42px;text-align:center;color:#64747b;">
      Chưa có đơn đặt phòng nào trên <strong>Haibooking</strong>. Bạn có thể chọn khách sạn ở mục <strong>Khám phá</strong> hoặc đặt ngay qua <strong>Trợ lý AI Haibooking</strong>!
    </div>`;
    return;
  }

  bookingsWalletGridEl.innerHTML = bookings
    .map((b) => {
      const isPaid = b.payment_status === "paid";
      const total = Number(b.total_price || 0).toLocaleString("vi-VN");
      const pill =
        b.status === "cancelled"
          ? `<span class="status-pill-pending" style="background:#fee2e2;color:#991b1b;">Đã hủy</span>`
          : isPaid
          ? `<span class="status-pill-paid">✅ Đã thanh toán · Có QR Check-in</span>`
          : `<span class="status-pill-pending">⏳ Chờ chuyển khoản VietQR</span>`;
      return `
        <div class="wallet-card">
          <div class="wallet-head">
            <span class="wallet-code">${escapeHtml(b.booking_code)}</span>
            ${pill}
          </div>
          <div class="wallet-hotel">${escapeHtml(b.hotel_name)}</div>
          <div class="wallet-meta">
            📍 ${escapeHtml(b.city)}<br/>
            🛏️ ${escapeHtml(b.room_type)} · ${b.num_rooms} phòng · ${escapeHtml(b.num_guests)}<br/>
            📅 ${escapeHtml(b.check_in)} → ${escapeHtml(b.check_out)} (${b.nights} đêm)<br/>
            👤 ${escapeHtml(b.guest_name)} · ${escapeHtml(b.guest_phone)}<br/>
            💰 Tổng cộng: <strong style="color:#0e242b;">${total} VNĐ</strong>
          </div>
          <div class="wallet-actions">
            ${
              isPaid && b.checkin_pass
                ? `<button class="btn-emerald" onclick='openCheckinPassModal(${JSON.stringify(b.checkin_pass)})'>🧾 Hóa đơn &amp; QR Check-in</button>`
                : b.status !== "cancelled"
                ? `<button class="btn-gold" onclick='openTransferModal(${JSON.stringify(b.transfer_info)})'>💳 Thanh toán VietQR</button>`
                : ""
            }
            ${
              b.status !== "cancelled"
                ? `<button class="btn-outline" style="color:#b91c1c;border-color:#fecaca;" onclick="cancelBookingDirect('${escapeHtml(b.booking_code)}')">✕ Hủy phòng</button>`
                : ""
            }
          </div>
        </div>
      `;
    })
    .join("");
}

async function cancelBookingDirect(bookingCode) {
  if (!confirm(`Bạn muốn hủy trực tiếp đơn đặt phòng ${bookingCode} trên Haibooking?`)) return;
  const res = await fetch(`/api/bookings/${encodeURIComponent(bookingCode)}/cancel`, { method: "POST" });
  if (res.ok) {
    showToast(`✅ Đã hủy đơn ${bookingCode} thành công (miễn phí hủy)!`);
    await loadBookingsWallet();
  } else {
    const err = await res.json();
    showToast(`⚠️ ${err.detail || "Không thể hủy đơn"}`);
  }
}
window.cancelBookingDirect = cancelBookingDirect;

function openTransferModal(transferInfo) {
  paymentModalTitle.textContent = `💳 Thanh toán chuyển khoản — ${transferInfo.booking_code}`;
  paymentModalBody.innerHTML = buildPaymentCardHtml(transferInfo, false);
  paymentModal.classList.remove("hidden");
}
window.openTransferModal = openTransferModal;

function openCheckinPassModal(passInfo) {
  paymentModalTitle.textContent = `🎫 Thẻ QR Check-in — ${passInfo.booking_code}`;
  paymentModalBody.innerHTML = buildCheckinPassHtml(passInfo);
  paymentModal.classList.remove("hidden");
}
window.openCheckinPassModal = openCheckinPassModal;

document.getElementById("refreshBookingsBtn").addEventListener("click", loadBookingsWallet);

/* =========================================================
   AI CONCIERGE CHAT & MEMORY
========================================================= */
function renderMemory(session) {
  const profile = session?.profile || {};
  const lastHotels = session?.last_hotels || [];
  const draft = session?.booking_draft || {};
  const bookings = session?.bookings || [];

  const tags = [];
  if (profile.user_name) tags.push(`👤 ${profile.user_name}`);
  if (profile.city) tags.push(`📍 ${profile.city}`);
  else if (profile.region) tags.push(`🗺️ ${profile.region}`);
  if (profile.party_type) tags.push(`👨‍👩‍👧 ${profile.party_type}`);
  if (profile.stars) tags.push(`⭐ ${profile.stars} sao`);
  if (profile.budget_max) tags.push(`💰 ≤ ${Number(profile.budget_max).toLocaleString("vi-VN")}đ`);
  if (Array.isArray(profile.amenities)) {
    for (const am of profile.amenities.slice(0, 3)) tags.push(`✨ ${am}`);
  }

  if (tags.length === 0 && lastHotels.length === 0 && !draft.active && bookings.length === 0) {
    memoryEl.innerHTML = `<p class="muted">Chưa ghi nhận sở thích. Hãy bắt đầu trò chuyện để Haibooking AI ghi nhớ nhé!</p>`;
    return;
  }

  let html = "";
  if (tags.length > 0) {
    html += `<div>${tags.map((t) => `<span class="memory-tag">${escapeHtml(t)}</span>`).join("")}</div>`;
  }

  if (draft.active) {
    const bits = [];
    if (draft.hotel_name) bits.push(`KS: ${escapeHtml(draft.hotel_name)}`);
    if (draft.num_rooms) bits.push(`${draft.num_rooms} phòng`);
    if (draft.check_in) bits.push(`Nhận: ${escapeHtml(draft.check_in)}`);
    if (draft.nights) bits.push(`${draft.nights} đêm`);
    if (draft.guest_name) bits.push(`Tên: ${escapeHtml(draft.guest_name)}`);
    if (draft.guest_phone) bits.push(`SĐT: ${escapeHtml(draft.guest_phone)}`);
    html += `<div class="memory-draft-box"><strong>📝 Đang đặt phòng:</strong><br/>${bits.join(" · ") || "Đang thu thập thông tin..."}</div>`;
  }

  if (bookings.length > 0) {
    for (const b of bookings.slice(0, 2)) {
      const total = Number(b.total_price || 0).toLocaleString("vi-VN");
      const paid = b.payment_status === "paid";
      html += `<div class="${paid ? "memory-booking-box" : "memory-pending-box"}" onclick="switchView('bookings')">
        <strong>${paid ? "✅" : "⏳"} ${escapeHtml(b.booking_code)}</strong> · ${paid ? "QR Check-in" : "Chờ CK"}<br/>
        ${escapeHtml(b.hotel_name)} · ${total}đ
      </div>`;
    }
  }

  if (lastHotels.length > 0 && !draft.active) {
    const names = lastHotels.slice(0, 3).map((h, i) => `${i + 1}. ${escapeHtml(h.name)}`).join("<br/>");
    html += `<div style="margin-top:8px;font-size:11.5px;color:#b8cbd2;"><strong>Đang bàn về:</strong><br/>${names}</div>`;
  }
  memoryEl.innerHTML = html;
}
window.switchView = switchView;

function buildBookingWidgetHtml(bw) {
  const uid = "bw_" + Math.random().toString(36).slice(2, 8);
  const roomsHtml = (bw.room_options || [])
    .map((o) => {
      const isSelected = bw.selected_room && bw.selected_room.toLowerCase() === o.name.toLowerCase();
      return `
        <button type="button" class="bw-room-btn ${isSelected ? "selected" : ""}" onclick="pickRoomInChat('${escapeHtml(o.name.replace(/'/g, ""))}')">
          <div class="bw-room-top">
            <span class="bw-room-name">${isSelected ? "✅ " : "🛏️ "}${escapeHtml(o.name)}</span>
            ${o.recommended ? `<span class="bw-room-rec">⭐ Khuyên dùng</span>` : ""}
          </div>
          <div class="bw-room-price">${escapeHtml(o.price_display)}</div>
          <div class="bw-room-note">${escapeHtml(o.note)}</div>
        </button>
      `;
    })
    .join("");

  const pills = [];
  if (bw.check_in) pills.push(`📅 ${bw.check_in}${bw.check_out ? " → " + bw.check_out : ""} (${bw.nights} đêm)`);
  pills.push(`🚪 ${bw.num_rooms} phòng · 👥 ${bw.num_guests}`);
  if (bw.selected_room) pills.push(`🛏️ Đã chọn: ${bw.selected_room}`);
  if (bw.total_price > 0) pills.push(`💰 Tạm tính: ${bw.total_display}`);

  let footerAction = "";
  if (bw.selected_room) {
    footerAction = `
      <div class="bw-quick-contact">
        <input type="text" id="${uid}_name" placeholder="Họ tên người đặt" value="${escapeHtml(bw.guest_name)}" />
        <input type="tel" id="${uid}_phone" placeholder="Số điện thoại" value="${escapeHtml(bw.guest_phone)}" />
      </div>
      <div class="pay-card-actions" style="margin-top:10px;">
        <button type="button" class="btn-gold" onclick="lockAndPayFromChat('${uid}', 'transfer')">💳 Chuyển khoản VietQR (Nhận QR Check-in)</button>
        <button type="button" class="btn-outline" onclick="lockAndPayFromChat('${uid}', 'cash')">💵 Tiền mặt tại khách sạn (Nhận Mã Giữ Phòng)</button>
      </div>
    `;
  } else {
    footerAction = `<div style="font-size:12px;color:#7c5c1c;font-weight:600;">👆 Bấm trực tiếp 1 hạng phòng ở trên để Haibooking chốt phòng &amp; chọn Chuyển khoản hoặc Tiền mặt ngay!</div>`;
  }

  return `
    <div class="booking-widget-card">
      <div class="bw-head">
        <h4>🏨 Chốt phòng trực tiếp — ${escapeHtml(bw.hotel_name)}</h4>
        <span class="status-pill-pending">${bw.selected_room ? "Đã chọn hạng phòng" : "Chọn hạng phòng"}</span>
      </div>
      <div class="bw-summary-bar">${pills.map((p) => `<span class="bw-pill">${escapeHtml(p)}</span>`).join("")}</div>
      <div class="bw-rooms-grid">${roomsHtml}</div>
      ${footerAction}
    </div>
  `;
}

function pickRoomInChat(roomName) {
  sendMessage(`Mình chốt hạng phòng ${roomName} luôn nhé!`);
}
window.pickRoomInChat = pickRoomInChat;

function lockAndPayFromChat(uid, method = "transfer") {
  const nameVal = document.getElementById(`${uid}_name`)?.value.trim() || "";
  const phoneVal = document.getElementById(`${uid}_phone`)?.value.trim() || "";
  let msg = method === "cash" ? "Tôi chọn thanh toán tiền mặt tại khách sạn" : "Tôi muốn chuyển khoản chốt phòng luôn";
  if (nameVal) msg += `, họ tên ${nameVal}`;
  if (phoneVal) msg += `, sđt ${phoneVal}`;
  sendMessage(msg);
}
window.lockAndPayFromChat = lockAndPayFromChat;

function buildPaymentChoiceHtml(pc) {
  return `
    <div class="booking-widget-card">
      <div class="bw-head">
        <h4>💳 Chọn phương thức thanh toán — Haibooking</h4>
        ${pc.hotel_name ? `<span class="status-pill-pending">${escapeHtml(pc.hotel_name)}</span>` : ""}
      </div>
      <div class="bw-rooms-grid">
        <button type="button" class="bw-room-btn" onclick="sendMessage('Tôi muốn chuyển khoản VietQR luôn nhé')">
          <div class="bw-room-top">
            <span class="bw-room-name">💳 Chuyển khoản VietQR</span>
            <span class="bw-room-rec">⭐ Khuyên dùng</span>
          </div>
          <div class="bw-room-note">Quét mã VietQR 24/7 → Xác nhận tức thì → Nhận ngay <strong>Mã QR Check-in điện tử</strong> &amp; đảm bảo giữ phòng 100%.</div>
        </button>
        <button type="button" class="bw-room-btn" onclick="sendMessage('Tôi chọn thanh toán tiền mặt tại khách sạn')">
          <div class="bw-room-top">
            <span class="bw-room-name">💵 Tiền mặt tại khách sạn</span>
          </div>
          <div class="bw-room-note">Không cần chuyển tiền trước → Nhận <strong>Mã Giữ Phòng</strong> → Thanh toán trực tiếp tại lễ tân khi check-in (trước 18:00).</div>
        </button>
      </div>
    </div>
  `;
}

function buildCashVoucherHtml(v, inChat = true) {
  return `
    <div class="pay-card" style="border-color:#0e7a57;background:linear-gradient(135deg,#ffffff,#f0fdf7);">
      <div class="pay-card-head">
        <h4>💵 PHIẾU GIỮ PHÒNG — THANH TOÁN TIỀN MẶT</h4>
        <span class="status-pill-paid">✅ ĐÃ GIỮ PHÒNG</span>
      </div>
      <div class="bank-rows">
        <div class="bank-row"><span>Mã giữ phòng:</span><strong><code>${escapeHtml(v.booking_code)}</code></strong></div>
        <div class="bank-row"><span>Khách sạn:</span><strong>${escapeHtml(v.hotel_name)} (${escapeHtml(v.city)})</strong></div>
        <div class="bank-row"><span>Hạng phòng:</span><span>${escapeHtml(v.room_type)} · ${v.num_rooms} phòng (${escapeHtml(v.num_guests)})</span></div>
        <div class="bank-row"><span>Nhận / Trả phòng:</span><strong>${escapeHtml(v.check_in)} → ${escapeHtml(v.check_out)} (${v.nights} đêm)</strong></div>
        <div class="bank-row"><span>Người đặt:</span><span>${escapeHtml(v.guest_name)} · ${escapeHtml(v.guest_phone)}</span></div>
        <div class="bank-row"><span>Thanh toán tại lễ tân:</span><strong style="color:#0e7a57;font-size:15px;">${escapeHtml(v.total_display)} (Tiền mặt)</strong></div>
      </div>
      <div style="margin-top:10px;font-size:12px;color:#374151;background:#f8fafc;padding:9px 11px;border-radius:10px;">
        📌 <strong>Cần làm gì khi đến khách sạn:</strong> Mang theo <strong>CCCD bản gốc</strong> + đưa mã <code>${escapeHtml(v.booking_code)}</code> tại quầy lễ tân trước 18:00 để thanh toán tiền mặt và nhận phòng.
      </div>
      ${
        inChat
          ? `<div class="pay-card-actions">
              <button type="button" class="btn-outline" onclick="sendMessage('Tôi muốn đổi sang chuyển khoản VietQR để nhận mã QR Check-in')">🔄 Đổi sang Chuyển khoản VietQR</button>
            </div>`
          : ""
      }
    </div>
  `;
}

function appendMessage(role, content, sources = null) {
  if (welcomeEl) welcomeEl.style.display = "none";

  const row = document.createElement("div");
  row.className = `msg-row ${role}`;

  if (role === "assistant") {
    const av = document.createElement("div");
    av.className = "msg-avatar";
    av.textContent = "MA";
    row.appendChild(av);
  }

  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.innerHTML =
    role === "assistant"
      ? renderMarkdown(content)
      : `<p>${escapeHtml(content).replace(/\n/g, "<br/>")}</p>`;

  // 1. Render Check-in QR Pass if payment completed!
  if (role === "assistant" && sources?.checkin_pass) {
    const div = document.createElement("div");
    div.innerHTML = buildCheckinPassHtml(sources.checkin_pass);
    bubble.appendChild(div.firstElementChild);
  }
  // 2. Or Render VietQR Payment Card if waiting for bank transfer!
  else if (role === "assistant" && sources?.payment_request) {
    const div = document.createElement("div");
    div.innerHTML = buildPaymentCardHtml(sources.payment_request, true);
    bubble.appendChild(div.firstElementChild);
  }
  // 3. Or Render Cash Voucher if guest chose pay-at-hotel cash!
  else if (role === "assistant" && sources?.cash_voucher) {
    const div = document.createElement("div");
    div.innerHTML = buildCashVoucherHtml(sources.cash_voucher, true);
    bubble.appendChild(div.firstElementChild);
  }
  // 4. Or Render Side-by-side Payment Options Choice Card!
  else if (role === "assistant" && sources?.payment_choice_widget) {
    const div = document.createElement("div");
    div.innerHTML = buildPaymentChoiceHtml(sources.payment_choice_widget);
    bubble.appendChild(div.firstElementChild);
  }
  // 5. Or Render Interactive Room Picker & Booking Lock Card!
  else if (role === "assistant" && sources?.booking_widget) {
    const div = document.createElement("div");
    div.innerHTML = buildBookingWidgetHtml(sources.booking_widget);
    bubble.appendChild(div.firstElementChild);
  }

  // 5b. Render Side-by-Side Comparison Card!
  if (role === "assistant" && Array.isArray(sources?.comparison_widget) && sources.comparison_widget.length > 0) {
    const cmpDiv = document.createElement("div");
    cmpDiv.className = "cmp-wrap";
    cmpDiv.innerHTML = sources.comparison_widget
      .map(
        (h) => `
        <div class="cmp-item">
          <div class="cmp-item-head">
            <span class="cmp-item-name">${escapeHtml(h.name)} (${"★".repeat(h.stars || 0)})</span>
            <span class="cmp-item-price">${escapeHtml(h.price_display)}</span>
          </div>
          <div class="cmp-item-meta">
            📍 ${escapeHtml(h.district)}, ${escapeHtml(h.city)}<br/>
            ✨ ${escapeHtml(h.amenities || "Đầy đủ tiện nghi cao cấp")}
          </div>
          <div class="cmp-item-actions">
            <button type="button" class="btn-card-book" onclick="sendMessage('Đặt phòng ${escapeHtml(h.name.replace(/'/g, ""))}')">🛎️ Chốt phòng này</button>
            <button type="button" class="btn-card-ai" onclick="openHotelModal('${escapeHtml(h.hotel_id)}')">Xem chi tiết</button>
          </div>
        </div>`
      )
      .join("");
    bubble.appendChild(cmpDiv);
  }

  // 5c. Render Live Bookings Summary Card!
  if (role === "assistant" && Array.isArray(sources?.bookings_summary_widget) && sources.bookings_summary_widget.length > 0) {
    const bkDiv = document.createElement("div");
    bkDiv.className = "bk-sum-list";
    bkDiv.innerHTML = sources.bookings_summary_widget
      .map((b) => {
        const badgeCls = b.status === "cancelled" ? "cancelled" : b.payment_status === "paid" ? "paid" : "pending";
        const badgeTxt = b.status === "cancelled" ? "Đã hủy" : b.payment_status === "paid" ? "✅ Đã thanh toán · Có QR" : b.payment_method === "cash_at_hotel" ? "💵 Trả tại KS" : "⏳ Chờ VietQR";
        return `
          <div class="bk-sum-card">
            <div class="bk-sum-top">
              <span class="bk-sum-code">${escapeHtml(b.booking_code)}</span>
              <span class="bk-sum-badge ${badgeCls}">${badgeTxt}</span>
            </div>
            <div><strong>${escapeHtml(b.hotel_name)}</strong> · ${escapeHtml(b.room_type)}</div>
            <div style="color:#64748b;margin:3px 0 7px;">📅 ${escapeHtml(b.check_in)} → ${escapeHtml(b.check_out)} · <strong>${escapeHtml(b.total_display)}</strong></div>
            <div class="cmp-item-actions">
              <button type="button" class="btn-card-book" onclick="closeChatWidget(); switchView('bookings');">🎫 Mở Ví QR</button>
              ${b.status !== "cancelled" ? `<button type="button" class="btn-card-ai" onclick="sendMessage('Hủy đơn ${escapeHtml(b.booking_code)}')">✕ Hủy đơn</button>` : ""}
            </div>
          </div>`;
      })
      .join("");
    bubble.appendChild(bkDiv);
  }

  // 6. Render RAG Hotel & Hugging Face Sources (hidden during transactional cards!)
  const hasHotels = Array.isArray(sources?.hotels) && sources.hotels.length > 0;
  const hasHf = Array.isArray(sources?.hf_sources) && sources.hf_sources.length > 0;
  if (
    role === "assistant" &&
    (hasHotels || hasHf) &&
    !sources?.payment_request &&
    !sources?.checkin_pass &&
    !sources?.cash_voucher &&
    !sources?.payment_choice_widget &&
    !sources?.booking_widget
  ) {
    const wrap = document.createElement("div");
    wrap.className = "sources-wrap";

    let hfHtml = "";
    if (hasHf) {
      hfHtml = `<div class="hf-pills">${sources.hf_sources
        .map((s) => `<span class="hf-pill">🤗 ${escapeHtml(s.replace("huggingface:", ""))}</span>`)
        .join("")}</div>`;
    }

    let hotelHtml = "";
    if (hasHotels) {
      hotelHtml = `<div class="hotel-cards">${sources.hotels
        .slice(0, 4)
        .map(
          (h) => `
          <div class="hotel-card" onclick="openHotelModal('${escapeHtml(h.hotel_id)}')">
            <div class="hotel-card-title">${escapeHtml(h.name)}</div>
            <div class="hotel-card-meta">${"★".repeat(h.stars || 0)} · ${escapeHtml(h.price_display)}</div>
            <div class="hotel-card-loc">${escapeHtml(h.district)}, ${escapeHtml(h.city)}</div>
          </div>`
        )
        .join("")}</div>`;
    }

    const extraNotes = [];
    if (sources.faqs?.length) extraNotes.push(`${sources.faqs.length} FAQ`);
    if (sources.travel_guides?.length) extraNotes.push(`Cẩm nang ${sources.travel_guides.map((g) => g.city).join(", ")}`);
    const extraStr = extraNotes.length ? ` · ${extraNotes.join(" · ")}` : "";

    wrap.innerHTML = `
      <div class="sources-label">📚 Nguồn RAG Haibooking${hasHotels ? ` (${sources.hotels.length} khách sạn — bấm thẻ để xem/đặt)` : ""}${escapeHtml(extraStr)}</div>
      ${hfHtml}
      ${hotelHtml}
    `;
    bubble.appendChild(wrap);
  }

  // 7. Contextual Quick-Reply Follow-up Chips + Timestamp & Voice/Copy Bar
  if (role === "assistant") {
    if (Array.isArray(sources?.quick_replies) && sources.quick_replies.length > 0) {
      const qrRow = document.createElement("div");
      qrRow.className = "quick-reply-row";
      for (const qText of sources.quick_replies) {
        const qBtn = document.createElement("button");
        qBtn.type = "button";
        qBtn.className = "quick-reply-btn";
        qBtn.textContent = qText;
        qBtn.addEventListener("click", () => sendMessage(qText));
        qrRow.appendChild(qBtn);
      }
      bubble.appendChild(qrRow);
    }

    const nowTime = new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
    const metaBar = document.createElement("div");
    metaBar.className = "msg-meta-bar";
    metaBar.innerHTML = `
      <span>Minh Anh AI · ${nowTime}</span>
      <div class="msg-mini-actions">
        <button type="button" class="msg-mini-btn" title="Nghe Minh Anh đọc">🔊 Nghe</button>
        <button type="button" class="msg-mini-btn" title="Sao chép">📋 Chép</button>
      </div>
    `;
    const [speakBtn, copyBtn] = metaBar.querySelectorAll(".msg-mini-btn");
    speakBtn.addEventListener("click", () => speakVietnamese(content));
    copyBtn.addEventListener("click", () => copyText(content, "Đã sao chép câu trả lời"));
    bubble.appendChild(metaBar);
  }

  row.appendChild(bubble);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function appendTyping() {
  if (welcomeEl) welcomeEl.style.display = "none";
  const row = document.createElement("div");
  row.className = "msg-row assistant";
  row.id = "typingIndicator";
  row.innerHTML = `<div class="msg-avatar">MA</div><div class="msg-bubble"><div class="typing-dots"><span></span><span></span><span></span></div></div>`;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function removeTyping() {
  document.getElementById("typingIndicator")?.remove();
}

async function loadStats() {
  const res = await fetch("/api/stats");
  const data = await res.json();
  const d = data.datasets;
  const hfTotal = (d.hf_dialogues || 0) + (d.hf_playbooks || 0) + (d.hf_tripadvisor || 0);
  if (datasetStatsEl) {
    datasetStatsEl.innerHTML =
      `📦 <strong>${d.total_hotels}</strong> khách sạn (${d.total_cities} điểm đến)<br/>` +
      `📘 ${d.total_faqs} FAQ · ${d.total_travel_guides} cẩm nang du lịch`;
  }
  if (footerDatasetSummaryEl) {
    footerDatasetSummaryEl.textContent = `${d.total_hotels} khách sạn VN · ${d.total_cities} điểm đến · VietQR & QR Check-in 24/7`;
  }
}

async function loadSessions() {
  const res = await fetch("/api/sessions");
  const data = await res.json();
  sessionListEl.innerHTML = "";
  for (const s of data.sessions) {
    const item = document.createElement("div");
    item.className = `session-item ${s.id === currentSessionId ? "active" : ""}`;
    item.innerHTML = `
      <span class="session-title" title="${escapeHtml(s.title)}">💬 ${escapeHtml(s.title)}</span>
      <button class="session-del" title="Xóa cuộc trò chuyện">🗑</button>
    `;
    item.addEventListener("click", (e) => {
      if (e.target.classList.contains("session-del")) return;
      selectSession(s.id);
    });
    item.querySelector(".session-del").addEventListener("click", async (e) => {
      e.stopPropagation();
      await fetch(`/api/sessions/${s.id}`, { method: "DELETE" });
      if (currentSessionId === s.id) {
        currentSessionId = null;
        resetChatView();
      }
      await loadSessions();
    });
    sessionListEl.appendChild(item);
  }
}

function resetChatView() {
  messagesEl.innerHTML = "";
  messagesEl.appendChild(welcomeEl);
  welcomeEl.style.display = "block";
  titleEl.textContent = "Minh Anh — Chuyên viên tư vấn Haibooking";
  renderMemory({});
}

async function selectSession(sessionId) {
  currentSessionId = sessionId;
  const res = await fetch(`/api/sessions/${sessionId}/messages`);
  if (!res.ok) return;
  const data = await res.json();

  messagesEl.innerHTML = "";
  titleEl.textContent = data.session.title || "Minh Anh — Chuyên viên tư vấn Haibooking";
  renderMemory(data.session);

  if (data.messages.length === 0) {
    messagesEl.appendChild(welcomeEl);
    welcomeEl.style.display = "block";
  } else {
    for (const m of data.messages) {
      appendMessage(m.role, m.content, m.sources);
    }
  }
  await loadSessions();
}

async function sendMessage(text) {
  if (!text.trim() || isSending) return;
  isSending = true;
  sendBtn.disabled = true;

  appendMessage("user", text);
  messageInput.value = "";
  messageInput.style.height = "auto";
  appendTyping();

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: currentSessionId,
        message: text,
        user_name: currentUser?.full_name || null,
        user_phone: currentUser?.phone || null,
      }),
    });
    const data = await res.json();
    removeTyping();

    if (!res.ok) {
      appendMessage("assistant", `⚠️ Có lỗi xảy ra: ${data.detail || "Không thể kết nối máy chủ."}`);
    } else {
      currentSessionId = data.session_id;
      if (titleEl) titleEl.textContent = data.session.title;
      if (providerBadgeEl) providerBadgeEl.textContent = `AI: ${data.provider}`;
      renderMemory(data.session);
      appendMessage("assistant", data.message.content, data.message.sources);
      if (autoVoiceRead) speakVietnamese(data.message.content);
      await loadSessions();
      await loadBookingsBadge();
    }
  } catch (err) {
    removeTyping();
    appendMessage("assistant", `⚠️ Lỗi mạng: ${err.message}`);
  } finally {
    isSending = false;
    sendBtn.disabled = false;
    messageInput.focus();
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(messageInput.value);
});
messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage(messageInput.value);
  }
});
messageInput.addEventListener("input", () => {
  messageInput.style.height = "auto";
  const h = Math.min(messageInput.scrollHeight, 140);
  messageInput.style.height = h + "px";
  messageInput.style.overflowY = messageInput.scrollHeight > 140 ? "auto" : "hidden";
});
newChatBtn.addEventListener("click", async () => {
  const res = await fetch("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Cuộc trò chuyện mới" }),
  });
  const data = await res.json();
  currentSessionId = data.session.id;
  resetChatView();
  await loadSessions();
  messageInput.focus();
});

document.querySelectorAll(".prompt-chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    const prompt = btn.getAttribute("data-prompt");
    if (prompt) sendMessage(prompt);
  });
});

/* =========================================================
   AUTO-SLIDING HERO CAROUSEL
========================================================= */
let currentSlideIdx = 0;
let heroTimer = null;

function showHeroSlide(idx) {
  const slides = document.querySelectorAll(".hero-slide");
  const dots = document.querySelectorAll(".hero-dot");
  const capEl = document.getElementById("heroSlideCaption");
  if (!slides.length) return;
  currentSlideIdx = (idx + slides.length) % slides.length;
  slides.forEach((s, i) => s.classList.toggle("active", i === currentSlideIdx));
  dots.forEach((d, i) => d.classList.toggle("active", i === currentSlideIdx));
  if (capEl) capEl.textContent = slides[currentSlideIdx].getAttribute("data-caption") || "";
}

function startHeroAutoSlide() {
  clearInterval(heroTimer);
  heroTimer = setInterval(() => showHeroSlide(currentSlideIdx + 1), 4800);
}

document.getElementById("heroPrevBtn")?.addEventListener("click", () => {
  showHeroSlide(currentSlideIdx - 1);
  startHeroAutoSlide();
});
document.getElementById("heroNextBtn")?.addEventListener("click", () => {
  showHeroSlide(currentSlideIdx + 1);
  startHeroAutoSlide();
});
document.querySelectorAll(".hero-dot").forEach((dot) => {
  dot.addEventListener("click", () => {
    showHeroSlide(Number(dot.getAttribute("data-slide") || 0));
    startHeroAutoSlide();
  });
});

/* =========================================================
   USER AUTH (LOGIN / REGISTER / LOGOUT)
========================================================= */
let currentUser = null;
const authModalEl = document.getElementById("authModal");
const authErrorBoxEl = document.getElementById("authErrorBox");
const loginFormEl = document.getElementById("loginForm");
const registerFormEl = document.getElementById("registerForm");

function getInitials(name) {
  const parts = String(name || "HB").trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function renderAuthState() {
  const guestBtns = document.getElementById("authGuestBtns");
  const userMenu = document.getElementById("authUserMenu");
  if (currentUser) {
    guestBtns?.classList.add("hidden");
    userMenu?.classList.remove("hidden");
    const initEl = document.getElementById("userAvatarInitials");
    const nameEl = document.getElementById("userDisplayName");
    if (initEl) initEl.textContent = getInitials(currentUser.full_name);
    if (nameEl) nameEl.textContent = currentUser.full_name;
  } else {
    guestBtns?.classList.remove("hidden");
    userMenu?.classList.add("hidden");
  }
}

function openAuthModal(tab = "login") {
  authErrorBoxEl?.classList.add("hidden");
  switchAuthTab(tab);
  authModalEl?.classList.remove("hidden");
}

function switchAuthTab(tab) {
  const isLogin = tab === "login";
  document.getElementById("tabLoginBtn")?.classList.toggle("active", isLogin);
  document.getElementById("tabRegisterBtn")?.classList.toggle("active", !isLogin);
  loginFormEl?.classList.toggle("hidden", !isLogin);
  registerFormEl?.classList.toggle("hidden", isLogin);
  authErrorBoxEl?.classList.add("hidden");
}

document.getElementById("openLoginBtn")?.addEventListener("click", () => openAuthModal("login"));
document.getElementById("openRegisterBtn")?.addEventListener("click", () => openAuthModal("register"));
document.getElementById("tabLoginBtn")?.addEventListener("click", () => switchAuthTab("login"));
document.getElementById("tabRegisterBtn")?.addEventListener("click", () => switchAuthTab("register"));
document.getElementById("switchToRegister")?.addEventListener("click", (e) => { e.preventDefault(); switchAuthTab("register"); });
document.getElementById("switchToLogin")?.addEventListener("click", (e) => { e.preventDefault(); switchAuthTab("login"); });

loginFormEl?.addEventListener("submit", async (e) => {
  e.preventDefault();
  authErrorBoxEl?.classList.add("hidden");
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      account: document.getElementById("loginAccount").value.trim(),
      password: document.getElementById("loginPassword").value,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    authErrorBoxEl.textContent = data.detail || "Đăng nhập thất bại.";
    authErrorBoxEl.classList.remove("hidden");
    return;
  }
  currentUser = data.user;
  localStorage.setItem("haibooking_token", currentUser.token);
  renderAuthState();
  authModalEl.classList.add("hidden");
  loginFormEl.reset();
  showToast(`🎉 Chào mừng ${currentUser.full_name} trở lại Haibooking!`);
});

registerFormEl?.addEventListener("submit", async (e) => {
  e.preventDefault();
  authErrorBoxEl?.classList.add("hidden");
  const res = await fetch("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      full_name: document.getElementById("regFullName").value.trim(),
      account: document.getElementById("regAccount").value.trim(),
      phone: document.getElementById("regPhone").value.trim(),
      password: document.getElementById("regPassword").value,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    authErrorBoxEl.textContent = data.detail || "Đăng ký thất bại.";
    authErrorBoxEl.classList.remove("hidden");
    return;
  }
  currentUser = data.user;
  localStorage.setItem("haibooking_token", currentUser.token);
  renderAuthState();
  authModalEl.classList.add("hidden");
  registerFormEl.reset();
  showToast(`✨ Đăng ký thành công! Chào mừng ${currentUser.full_name} đến với Haibooking!`);
});

document.getElementById("logoutBtn")?.addEventListener("click", () => {
  currentUser = null;
  localStorage.removeItem("haibooking_token");
  renderAuthState();
  showToast("Đã đăng xuất khỏi tài khoản Haibooking.");
});

async function restoreAuthSession() {
  const token = localStorage.getItem("haibooking_token");
  if (!token) {
    renderAuthState();
    return;
  }
  try {
    const res = await fetch("/api/auth/me", { headers: { Authorization: `Bearer ${token}` } });
    const data = await res.json();
    currentUser = data.user || null;
    if (!currentUser) localStorage.removeItem("haibooking_token");
  } catch {
    currentUser = null;
  }
  renderAuthState();
}

/* =========================================================
   REAL OTA INTERACTIONS: DATES, VIBE PILLS, DEALS & FOOTER
========================================================= */
function applyVibeFilter(vibe) {
  catalogState.vibe = vibe;
  catalogState.page = 1;
  catalogState.q = "";
  catalogState.city = "";
  catalogState.region = "";
  catalogState.stars = "";
  catalogState.maxPrice = "";

  if (vibe === "star5") catalogState.stars = "5";
  else if (vibe === "beach") catalogState.q = "biển";
  else if (vibe === "mountain") catalogState.q = "núi";
  else if (vibe === "budget") catalogState.maxPrice = "1500000";

  document.querySelectorAll(".vibe-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.vibe === vibe);
  });
  document.getElementById("searchQuery").value = catalogState.q;
  document.getElementById("searchStars").value = catalogState.stars;
  document.getElementById("searchMaxPrice").value = catalogState.maxPrice;
  document.getElementById("catalogRegion").value = "";
  updateFilterUI();
  loadCatalog();
}

document.querySelectorAll(".vibe-pill").forEach((btn) => {
  btn.addEventListener("click", () => applyVibeFilter(btn.dataset.vibe));
});

document.getElementById("wishlistNavBtn")?.addEventListener("click", () => {
  switchView("explore");
  applyVibeFilter("wishlist");
  document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
});

document.querySelectorAll(".deal-card").forEach((card) => {
  card.addEventListener("click", () => {
    const deal = card.getAttribute("data-deal");
    if (deal === "coastal5") {
      applyVibeFilter("star5");
    } else if (deal === "mountain") {
      applyVibeFilter("mountain");
    }
    document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
  });
});

document.querySelectorAll("[data-footer-city]").forEach((link) => {
  link.addEventListener("click", (e) => {
    e.preventDefault();
    const city = link.getAttribute("data-footer-city");
    switchView("explore");
    catalogState.vibe = "all";
    catalogState.city = city;
    catalogState.q = "";
    catalogState.page = 1;
    document.getElementById("searchQuery").value = city;
    document.querySelectorAll(".vibe-pill").forEach((b) => b.classList.toggle("active", b.dataset.vibe === "all"));
    updateFilterUI();
    loadCatalog();
    document.getElementById("catalogAnchor").scrollIntoView({ behavior: "smooth" });
  });
});

/* =========================================================
   INIT
========================================================= */
(async function init() {
  const now = new Date();
  const ci = document.getElementById("searchCheckIn");
  const co = document.getElementById("searchCheckOut");
  if (ci) ci.value = new Date(now.getTime() + 86400000).toISOString().slice(0, 10);
  if (co) co.value = new Date(now.getTime() + 86400000 * 3).toISOString().slice(0, 10);
  updateWishlistBadges();
  startHeroAutoSlide();
  await Promise.all([restoreAuthSession(), loadStats(), loadPopularCities(), loadCatalog(), loadSessions(), loadBookingsBadge()]);
})();


/* =========================================================
   V6: 4D SPOTLIGHT, VOICE INPUT (vi-VN), TTS & QUICK BAR
========================================================= */
let autoVoiceRead = false;

function speakVietnamese(rawText) {
  if (!("speechSynthesis" in window)) {
    showToast("Trình duyệt không hỗ trợ đọc giọng nói.");
    return;
  }
  window.speechSynthesis.cancel();
  const clean = String(rawText || "")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[*#`>_~]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!clean) return;
  const utter = new SpeechSynthesisUtterance(clean.slice(0, 420));
  utter.lang = "vi-VN";
  utter.rate = 1.05;
  window.speechSynthesis.speak(utter);
}
window.speakVietnamese = speakVietnamese;

document.getElementById("cwVoiceToggleBtn")?.addEventListener("click", (e) => {
  autoVoiceRead = !autoVoiceRead;
  e.currentTarget.textContent = autoVoiceRead ? "🔊" : "🔇";
  if (!autoVoiceRead && "speechSynthesis" in window) window.speechSynthesis.cancel();
  showToast(autoVoiceRead ? "🔊 Đã bật giọng đọc tự động Minh Anh AI" : "🔇 Đã tắt giọng đọc tự động");
});

// 4D Interactive Mouse-Tracking Holographic Spotlight
chatWidgetEl?.addEventListener("mousemove", (e) => {
  const rect = chatWidgetEl.getBoundingClientRect();
  const x = ((e.clientX - rect.left) / rect.width) * 100;
  const y = ((e.clientY - rect.top) / rect.height) * 100;
  chatWidgetEl.style.setProperty("--mx", `${x.toFixed(1)}%`);
  chatWidgetEl.style.setProperty("--my", `${y.toFixed(1)}%`);
});

// Quick Utility Strip chips
document.querySelectorAll("[data-quick-cmd]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const cmd = btn.getAttribute("data-quick-cmd");
    if (cmd) sendMessage(cmd);
  });
});

// Vietnamese Voice Input (Web Speech API)
const voiceBtnEl = document.getElementById("voiceInputBtn");
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
if (voiceBtnEl && SpeechRec) {
  const rec = new SpeechRec();
  rec.lang = "vi-VN";
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  let isListening = false;

  voiceBtnEl.addEventListener("click", () => {
    if (isListening) {
      rec.stop();
      return;
    }
    try {
      rec.start();
    } catch {
      rec.stop();
    }
  });

  rec.onstart = () => {
    isListening = true;
    voiceBtnEl.classList.add("listening");
    showToast("🎤 Đang nghe bạn nói tiếng Việt...");
  };
  rec.onend = () => {
    isListening = false;
    voiceBtnEl.classList.remove("listening");
  };
  rec.onerror = () => {
    isListening = false;
    voiceBtnEl.classList.remove("listening");
    showToast("⚠️ Không nhận được micro. Kiểm tra quyền micro trình duyệt nhé!");
  };
  rec.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript || "";
    if (transcript.trim()) {
      messageInput.value = transcript.trim();
      sendMessage(transcript.trim());
    }
  };
} else if (voiceBtnEl) {
  voiceBtnEl.addEventListener("click", () => showToast("Trình duyệt này chưa hỗ trợ nhận diện giọng nói 🎤 (hãy dùng Chrome/Edge)."));
}
