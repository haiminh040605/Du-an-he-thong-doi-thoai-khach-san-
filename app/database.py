import hashlib
import json
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    summary TEXT DEFAULT '',
                    profile_json TEXT DEFAULT '{}',
                    last_hotels_json TEXT DEFAULT '[]',
                    booking_draft_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            s_cols = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "booking_draft_json" not in s_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN booking_draft_json TEXT DEFAULT '{}'")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    sources_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bookings (
                    booking_code TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    hotel_id TEXT NOT NULL,
                    hotel_name TEXT NOT NULL,
                    city TEXT NOT NULL,
                    room_type TEXT NOT NULL,
                    num_rooms INTEGER NOT NULL,
                    num_guests TEXT NOT NULL,
                    check_in TEXT NOT NULL,
                    check_out TEXT NOT NULL,
                    nights INTEGER NOT NULL,
                    price_per_night INTEGER NOT NULL,
                    total_price INTEGER NOT NULL,
                    guest_name TEXT NOT NULL,
                    guest_phone TEXT NOT NULL,
                    special_requests TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending_payment',
                    payment_method TEXT NOT NULL DEFAULT 'bank_transfer',
                    payment_status TEXT NOT NULL DEFAULT 'pending_payment',
                    transfer_memo TEXT DEFAULT '',
                    checkin_token TEXT DEFAULT '',
                    paid_at TEXT DEFAULT '',
                    checked_in INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                )
                """
            )
            # Safe schema migrations for bookings table
            b_cols = {row["name"] for row in conn.execute("PRAGMA table_info(bookings)").fetchall()}
            migrations = [
                ("payment_method", "TEXT NOT NULL DEFAULT 'bank_transfer'"),
                ("payment_status", "TEXT NOT NULL DEFAULT 'pending_payment'"),
                ("transfer_memo", "TEXT DEFAULT ''"),
                ("checkin_token", "TEXT DEFAULT ''"),
                ("paid_at", "TEXT DEFAULT ''"),
                ("checked_in", "INTEGER DEFAULT 0"),
            ]
            for col_name, col_def in migrations:
                if col_name not in b_cols:
                    conn.execute(f"ALTER TABLE bookings ADD COLUMN {col_name} {col_def}")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    account TEXT UNIQUE NOT NULL,
                    phone TEXT DEFAULT '',
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    token TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_users_account ON users(account)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_users_token ON users(token)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_bookings_session ON bookings(session_id, created_at)")
            conn.commit()

    def create_session(self, title: str = "Cuộc trò chuyện mới") -> dict[str, Any]:
        sid = str(uuid.uuid4())
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (id, title, summary, profile_json, last_hotels_json, booking_draft_json, created_at, updated_at)
                VALUES (?, ?, '', '{}', '[]', '{}', ?, ?)
                """,
                (sid, title, now, now),
            )
            conn.commit()
        return self.get_session(sid)  # type: ignore[return-value]

    def get_session(self, session_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        session = self._row_to_session(row)
        session["bookings"] = self.list_bookings(session_id)
        return session

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*,
                       (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count
                FROM sessions s
                ORDER BY s.updated_at DESC
                """
            ).fetchall()
        result = []
        for row in rows:
            item = self._row_to_session(row)
            item["message_count"] = row["message_count"]
            result.append(item)
        return result

    def delete_session(self, session_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM bookings WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
            return cur.rowcount > 0

    def update_session_state(
        self,
        session_id: str,
        *,
        title: Optional[str] = None,
        summary: Optional[str] = None,
        profile: Optional[dict[str, Any]] = None,
        last_hotels: Optional[list[dict[str, Any]]] = None,
        booking_draft: Optional[dict[str, Any]] = None,
    ) -> None:
        fields = ["updated_at = ?"]
        values: list[Any] = [_now_iso()]
        if title is not None:
            fields.append("title = ?")
            values.append(title)
        if summary is not None:
            fields.append("summary = ?")
            values.append(summary)
        if profile is not None:
            fields.append("profile_json = ?")
            values.append(json.dumps(profile, ensure_ascii=False))
        if last_hotels is not None:
            fields.append("last_hotels_json = ?")
            values.append(json.dumps(last_hotels, ensure_ascii=False))
        if booking_draft is not None:
            fields.append("booking_draft_json = ?")
            values.append(json.dumps(booking_draft, ensure_ascii=False))
        values.append(session_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE sessions SET {', '.join(fields)} WHERE id = ?", values)
            conn.commit()

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        sources: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        now = _now_iso()
        sources_str = json.dumps(sources or {}, ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (session_id, role, content, sources_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, role, content, sources_str, now),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
            conn.commit()
            msg_id = cur.lastrowid
        return {
            "id": msg_id,
            "session_id": session_id,
            "role": role,
            "content": content,
            "sources": sources or {},
            "created_at": now,
        }

    def get_messages(self, session_id: str, limit: Optional[int] = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if limit:
                rows = conn.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?
                    ) ORDER BY id ASC
                    """,
                    (session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
                    (session_id,),
                ).fetchall()
        result = []
        for row in rows:
            result.append(
                {
                    "id": row["id"],
                    "session_id": row["session_id"],
                    "role": row["role"],
                    "content": row["content"],
                    "sources": json.loads(row["sources_json"] or "{}"),
                    "created_at": row["created_at"],
                }
            )
        return result

    def create_booking(self, booking: dict[str, Any]) -> dict[str, Any]:
        now = _now_iso()
        code = booking["booking_code"]
        record = {
            "booking_code": code,
            "session_id": booking.get("session_id") or "web-direct",
            "hotel_id": booking["hotel_id"],
            "hotel_name": booking["hotel_name"],
            "city": booking["city"],
            "room_type": booking.get("room_type") or "Deluxe",
            "num_rooms": int(booking.get("num_rooms") or 1),
            "num_guests": booking.get("num_guests") or "2 người lớn",
            "check_in": booking["check_in"],
            "check_out": booking.get("check_out") or "(theo số đêm)",
            "nights": int(booking.get("nights") or 1),
            "price_per_night": int(booking.get("price_per_night") or 0),
            "total_price": int(booking.get("total_price") or 0),
            "guest_name": booking["guest_name"],
            "guest_phone": booking["guest_phone"],
            "special_requests": booking.get("special_requests") or "",
            "status": booking.get("status") or "pending_payment",
            "payment_method": booking.get("payment_method") or "bank_transfer",
            "payment_status": booking.get("payment_status") or "pending_payment",
            "transfer_memo": booking.get("transfer_memo") or f"HAIBOOKING {code}",
            "checkin_token": booking.get("checkin_token") or "",
            "paid_at": booking.get("paid_at") or "",
            "checked_in": 0,
            "created_at": now,
        }
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO bookings (
                    booking_code, session_id, hotel_id, hotel_name, city, room_type,
                    num_rooms, num_guests, check_in, check_out, nights, price_per_night,
                    total_price, guest_name, guest_phone, special_requests, status,
                    payment_method, payment_status, transfer_memo, checkin_token, paid_at,
                    checked_in, created_at
                ) VALUES (
                    :booking_code, :session_id, :hotel_id, :hotel_name, :city, :room_type,
                    :num_rooms, :num_guests, :check_in, :check_out, :nights, :price_per_night,
                    :total_price, :guest_name, :guest_phone, :special_requests, :status,
                    :payment_method, :payment_status, :transfer_memo, :checkin_token, :paid_at,
                    :checked_in, :created_at
                )
                """,
                record,
            )
            conn.commit()
        return record

    def get_booking(self, booking_code: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM bookings WHERE booking_code = ?", (booking_code,)).fetchone()
        return dict(row) if row else None

    def get_latest_unpaid_booking(self, session_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM bookings
                WHERE session_id = ? AND payment_status = 'pending_payment' AND status != 'cancelled'
                ORDER BY created_at DESC LIMIT 1
                """,
                (session_id,),
            ).fetchone()
        return dict(row) if row else None

    def mark_booking_paid(self, booking_code: str, checkin_token: str) -> Optional[dict[str, Any]]:
        paid_at = _now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE bookings
                SET payment_status = 'paid',
                    status = 'confirmed',
                    checkin_token = ?,
                    paid_at = ?
                WHERE booking_code = ?
                """,
                (checkin_token, paid_at, booking_code),
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
        return self.get_booking(booking_code)

    def mark_checked_in(self, booking_code: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE bookings SET checked_in = 1 WHERE booking_code = ? AND payment_status = 'paid'",
                (booking_code,),
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
        return self.get_booking(booking_code)

    def list_bookings(self, session_id: Optional[str] = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT * FROM bookings WHERE session_id = ? ORDER BY created_at DESC",
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM bookings ORDER BY created_at DESC LIMIT 60"
                ).fetchall()
        return [dict(r) for r in rows]

    def cancel_latest_booking(self, session_id: str, booking_code: Optional[str] = None) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            if booking_code:
                row = conn.execute(
                    "SELECT * FROM bookings WHERE booking_code = ? AND status != 'cancelled'",
                    (booking_code,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM bookings WHERE session_id = ? AND status != 'cancelled' ORDER BY created_at DESC LIMIT 1",
                    (session_id,),
                ).fetchone()
            if not row:
                return None
            conn.execute(
                "UPDATE bookings SET status = 'cancelled' WHERE booking_code = ?",
                (row["booking_code"],),
            )
            conn.commit()
            d = dict(row)
            d["status"] = "cancelled"
            return d

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()

    def register_user(self, full_name: str, account: str, password: str, phone: str = "") -> dict[str, Any]:
        acc_norm = account.strip().lower()
        salt = secrets.token_hex(16)
        pw_hash = self._hash_password(password, salt)
        token = secrets.token_urlsafe(32)
        uid = str(uuid.uuid4())
        now = _now_iso()
        with self._connect() as conn:
            existing = conn.execute("SELECT id FROM users WHERE account = ?", (acc_norm,)).fetchone()
            if existing:
                raise ValueError("Email hoặc số điện thoại này đã được đăng ký.")
            conn.execute(
                """
                INSERT INTO users (id, full_name, account, phone, password_hash, salt, token, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, full_name.strip(), acc_norm, phone.strip(), pw_hash, salt, token, now),
            )
            conn.commit()
        return {
            "id": uid,
            "full_name": full_name.strip(),
            "account": acc_norm,
            "phone": phone.strip() or (acc_norm if acc_norm.replace("+", "").isdigit() else ""),
            "token": token,
        }

    def login_user(self, account: str, password: str) -> Optional[dict[str, Any]]:
        acc_norm = account.strip().lower()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE account = ?", (acc_norm,)).fetchone()
            if not row:
                return None
            if self._hash_password(password, row["salt"]) != row["password_hash"]:
                return None
            new_token = secrets.token_urlsafe(32)
            conn.execute("UPDATE users SET token = ? WHERE id = ?", (new_token, row["id"]))
            conn.commit()
            return {
                "id": row["id"],
                "full_name": row["full_name"],
                "account": row["account"],
                "phone": row["phone"] or (row["account"] if row["account"].replace("+", "").isdigit() else ""),
                "token": new_token,
            }

    def get_user_by_token(self, token: str) -> Optional[dict[str, Any]]:
        if not token:
            return None
        with self._connect() as conn:
            row = conn.execute("SELECT id, full_name, account, phone, token FROM users WHERE token = ?", (token.strip(),)).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> dict[str, Any]:
        keys = row.keys()
        return {
            "id": row["id"],
            "title": row["title"],
            "summary": row["summary"] or "",
            "profile": json.loads(row["profile_json"] or "{}"),
            "last_hotels": json.loads(row["last_hotels_json"] or "[]"),
            "booking_draft": json.loads(row["booking_draft_json"] or "{}") if "booking_draft_json" in keys else {},
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
