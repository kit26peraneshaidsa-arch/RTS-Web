"""
Ration Shop Time Slot — Full-Stack HTTP & SQLite Server
Runs on http://localhost:3000 (single origin for Citizen Portal, Staff Portal, and REST APIs).
"""

import json
import mimetypes
import os
import re
import secrets
import time
import urllib.parse
from datetime import date, datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from db import (
    BASE_DIR,
    SLOT_WINDOWS,
    compute_entitlements,
    get_connection,
    init_db,
    utc_now_iso,
)
from security import (
    generate_6_digit_otp,
    hash_otp,
    load_dotenv,
    normalize_e164_phone,
    sign_cookie_value,
    verify_cookie_value,
    verify_otp_hash,
    verify_password,
)
from services.sms_service import get_sms_provider, send_sms

load_dotenv(BASE_DIR / ".env")
init_db()

CITIZEN_COOKIE = "citizen_session"
STAFF_COOKIE = "staff_session"
SESSION_TTL_SEC = 2 * 60 * 60
OTP_TTL_SEC = 5 * 60
OTP_MAX_ATTEMPTS = 5
OTP_LOCKOUT_SEC = 60

STATIC_MIME_EXTRA = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
}


def parse_cookies(header_val: str | None) -> dict[str, str]:
    result = {}
    if not header_val:
        return result
    jar = cookies.SimpleCookie()
    try:
        jar.load(header_val)
        for k, morsel in jar.items():
            result[k] = morsel.value
    except Exception:
        pass
    return result


def mask_phone(phone: str) -> str:
    if len(phone) <= 4:
        return "****"
    return f"{phone[:3]}*****{phone[-4:]}"


def mask_card(card_id: str) -> str:
    return f"XXXX-XXXX-{card_id[-4:]}"


def evaluate_slot_date(date_str: str) -> tuple[bool, str | None]:
    if not date_str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        return False, "Please select a valid date (YYYY-MM-DD)."
    try:
        picked = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return False, "Invalid calendar date."
    today = date.today()
    if picked < today:
        return False, "Past dates are closed for booking."
    if picked.weekday() == 6:  # Sunday
        return False, "Fair Price Shops are closed on Sundays (Weekly Holiday)."
    return True, None


class RationPortalHandler(BaseHTTPRequestHandler):
    server_version = "RationPortalHTTP/1.0"

    def log_message(self, format: str, *args) -> None:
        # Clean concise access logging without sensitive headers
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} - {format % args}")

    def _send_json(self, status_code: int, payload: dict, extra_headers: list[tuple[str, str]] | None = None) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > 1024 * 256:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _get_active_session(self, cookie_name: str, expected_type: str):
        cookie_map = parse_cookies(self.headers.get("Cookie"))
        token = cookie_map.get(cookie_name)
        payload = verify_cookie_value(token)
        if not payload or payload.get("typ") != expected_type:
            return None
        sid = payload.get("sid")
        if not sid:
            return None
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ? AND subject_type = ? AND expires_at > ?",
                (sid, expected_type, int(time.time())),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def _make_cookie_header(self, name: str, value: str, max_age: int) -> tuple[str, str]:
        return (
            "Set-Cookie",
            f"{name}={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}",
        )

    def _clear_cookie_header(self, name: str) -> tuple[str, str]:
        return (
            "Set-Cookie",
            f"{name}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0",
        )

    # ------------------------------------------------------------------
    # HTTP Method Dispatch
    # ------------------------------------------------------------------

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/api/"):
            self._handle_api_get(path, query)
        else:
            self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Endpoint not found."})
            return
        self._handle_api_post(path)

    # ------------------------------------------------------------------
    # Static Asset Serving (Never exposes .env, *.py, or data/)
    # ------------------------------------------------------------------

    def _serve_static(self, req_path: str) -> None:
        rel = urllib.parse.unquote(req_path.lstrip("/"))
        if rel == "":
            rel = "index.html"

        # Block sensitive backend files and directories
        lowered = rel.lower()
        forbidden_prefixes = ("data/", "services/", ".env", "__pycache__")
        forbidden_exts = (".py", ".db", ".db-wal", ".db-shm", ".sqlite", ".env")
        if lowered.startswith(forbidden_prefixes) or lowered.endswith(forbidden_exts) or "/." in lowered or lowered.startswith("."):
            self._send_json(403, {"error": "Access denied."})
            return

        target = (BASE_DIR / rel).resolve()
        try:
            target.relative_to(BASE_DIR.resolve())
        except ValueError:
            self._send_json(403, {"error": "Invalid path."})
            return

        if not target.is_file():
            self._send_json(404, {"error": "File not found."})
            return

        ext = target.suffix.lower()
        mime = STATIC_MIME_EXTRA.get(ext) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------------------------
    # API GET Routes
    # ------------------------------------------------------------------

    def _handle_api_get(self, path: str, query: dict) -> None:
        if path == "/api/health":
            self._send_json(200, {"ok": True, "sms_provider": get_sms_provider()})
            return

        if path == "/api/shops":
            country = (query.get("country", ["IN"])[0] or "IN").upper()
            conn = get_connection()
            try:
                rows = conn.execute(
                    "SELECT id, shop_code, name, address, timings, country_mode, upi_id, is_open FROM shops WHERE country_mode = ? ORDER BY id",
                    (country,),
                ).fetchall()
                self._send_json(200, {"shops": [dict(r) for r in rows]})
            finally:
                conn.close()
            return

        if path == "/api/auth/me":
            sess = self._get_active_session(CITIZEN_COOKIE, "CITIZEN")
            if not sess:
                self._send_json(401, {"authenticated": False, "error": "Citizen login required."})
                return
            conn = get_connection()
            try:
                citizen = conn.execute("SELECT * FROM citizens WHERE ration_card_id = ?", (sess["subject_id"],)).fetchone()
                if not citizen:
                    self._send_json(401, {"authenticated": False, "error": "Citizen record not found."})
                    return
                shop = conn.execute("SELECT * FROM shops WHERE id = ?", (citizen["assigned_shop_id"],)).fetchone()
                ent = compute_entitlements(citizen["card_type"], shop["country_mode"])
                self._send_json(200, {
                    "authenticated": True,
                    "citizen": {
                        "ration_card_id": citizen["ration_card_id"],
                        "full_name": citizen["full_name"],
                        "phone_masked": mask_phone(citizen["phone"]),
                        "card_type": citizen["card_type"],
                        "assigned_shop_id": citizen["assigned_shop_id"],
                    },
                    "shop": dict(shop),
                    "entitlements": ent,
                })
            finally:
                conn.close()
            return

        if path == "/api/shop/live":
            sess = self._get_active_session(CITIZEN_COOKIE, "CITIZEN")
            req_shop_id = (query.get("shop_id", [""])[0] or "").strip()
            slot_date = (query.get("date", [date.today().isoformat()])[0] or date.today().isoformat()).strip()

            shop_id = req_shop_id or (sess["assigned_shop_id"] if sess else "FPS-TN-0412")
            conn = get_connection()
            try:
                shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
                if not shop:
                    self._send_json(404, {"error": "Shop not found."})
                    return
                stock_rows = conn.execute(
                    "SELECT commodity_key, name, unit, quantity_available, updated_at FROM shop_stock WHERE shop_id = ? ORDER BY id",
                    (shop_id,),
                ).fetchall()

                date_ok, date_reason = evaluate_slot_date(slot_date)
                counts_rows = conn.execute(
                    "SELECT slot_time, COUNT(*) as cnt FROM bookings WHERE shop_id = ? AND slot_date = ? AND status != 'CANCELLED' GROUP BY slot_time",
                    (shop_id, slot_date),
                ).fetchall()
                counts_map = {r["slot_time"]: r["cnt"] for r in counts_rows}

                slots = []
                for win in SLOT_WINDOWS:
                    booked = int(counts_map.get(win["id"], 0))
                    remaining = max(0, win["capacity"] - booked)
                    slots.append({
                        "id": win["id"],
                        "label": win["label"],
                        "capacity": win["capacity"],
                        "booked": booked,
                        "remaining": remaining,
                        "is_full": remaining <= 0,
                        "available": bool(date_ok and shop["is_open"] and remaining > 0),
                    })

                self._send_json(200, {
                    "shop": dict(shop),
                    "stock": [dict(r) for r in stock_rows],
                    "slot_date": slot_date,
                    "date_allowed": date_ok,
                    "date_reason": date_reason,
                    "slots": slots,
                })
            finally:
                conn.close()
            return

        if path == "/api/bookings/my":
            sess = self._get_active_session(CITIZEN_COOKIE, "CITIZEN")
            if not sess:
                self._send_json(401, {"error": "Citizen authentication required."})
                return
            conn = get_connection()
            try:
                rows = conn.execute(
                    """
                    SELECT b.ticket_id, b.ration_card_id, b.shop_id, s.name AS shop_name,
                           b.slot_date, b.slot_time, b.items_json, b.total_amount, b.currency,
                           b.status, b.upi_ref, b.created_at, b.handed_over_at
                    FROM bookings b
                    JOIN shops s ON s.id = b.shop_id
                    WHERE b.ration_card_id = ?
                    ORDER BY b.created_at DESC
                    """,
                    (sess["subject_id"],),
                ).fetchall()
                items = []
                for r in rows:
                    d = dict(r)
                    d["items"] = json.loads(d.pop("items_json"))
                    items.append(d)
                self._send_json(200, {"bookings": items})
            finally:
                conn.close()
            return

        # ------------------------------------------------------------------
        # Staff RBAC Protected GET Routes
        # ------------------------------------------------------------------
        if path.startswith("/api/staff/"):
            staff_sess = self._get_active_session(STAFF_COOKIE, "STAFF")
            if not staff_sess:
                self._send_json(401, {"error": "Unauthorized: Official FPS Staff login required."})
                return

            if path == "/api/staff/me":
                conn = get_connection()
                try:
                    staff = conn.execute(
                        "SELECT staff_id, full_name, assigned_shop_id, role FROM staff_users WHERE staff_id = ?",
                        (staff_sess["subject_id"],),
                    ).fetchone()
                    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (staff_sess["assigned_shop_id"],)).fetchone()
                    self._send_json(200, {"authenticated": True, "staff": dict(staff), "shop": dict(shop)})
                finally:
                    conn.close()
                return

            if path == "/api/staff/bookings":
                conn = get_connection()
                try:
                    rows = conn.execute(
                        """
                        SELECT b.ticket_id, b.ration_card_id, c.full_name AS citizen_name, c.card_type,
                               b.shop_id, b.slot_date, b.slot_time, b.items_json, b.total_amount,
                               b.currency, b.status, b.upi_ref, b.created_at, b.handed_over_at
                        FROM bookings b
                        JOIN citizens c ON c.ration_card_id = b.ration_card_id
                        WHERE b.shop_id = ?
                        ORDER BY b.created_at DESC
                        """,
                        (staff_sess["assigned_shop_id"],),
                    ).fetchall()
                    out = []
                    for r in rows:
                        d = dict(r)
                        d["ration_card_masked"] = mask_card(d["ration_card_id"])
                        d["items"] = json.loads(d.pop("items_json"))
                        out.append(d)
                    self._send_json(200, {"bookings": out})
                finally:
                    conn.close()
                return

            if path == "/api/staff/stock":
                conn = get_connection()
                try:
                    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (staff_sess["assigned_shop_id"],)).fetchone()
                    stock = conn.execute(
                        "SELECT commodity_key, name, unit, quantity_available, updated_at FROM shop_stock WHERE shop_id = ? ORDER BY id",
                        (staff_sess["assigned_shop_id"],),
                    ).fetchall()
                    self._send_json(200, {"shop": dict(shop), "stock": [dict(r) for r in stock]})
                finally:
                    conn.close()
                return

            if path.startswith("/api/staff/ticket/"):
                ticket_id = urllib.parse.unquote(path[len("/api/staff/ticket/"):]).strip().upper()
                conn = get_connection()
                try:
                    row = conn.execute(
                        """
                        SELECT b.ticket_id, b.ration_card_id, c.full_name AS citizen_name, c.card_type,
                               b.shop_id, s.name AS shop_name, s.upi_id, b.slot_date, b.slot_time,
                               b.items_json, b.total_amount, b.currency, b.status, b.upi_ref,
                               b.created_at, b.handed_over_at
                        FROM bookings b
                        JOIN citizens c ON c.ration_card_id = b.ration_card_id
                        JOIN shops s ON s.id = b.shop_id
                        WHERE UPPER(b.ticket_id) = ?
                        """,
                        (ticket_id,),
                    ).fetchone()
                    if not row:
                        self._send_json(404, {"error": f"Ticket '{ticket_id}' not found."})
                        return
                    if row["shop_id"] != staff_sess["assigned_shop_id"]:
                        self._send_json(
                            403,
                            {
                                "error": f"Forbidden: Ticket {ticket_id} belongs to shop {row['shop_id']}. "
                                         f"You are only authorized for {staff_sess['assigned_shop_id']}."
                            },
                        )
                        return

                    d = dict(row)
                    d["ration_card_masked"] = mask_card(d["ration_card_id"])
                    d["items"] = json.loads(d.pop("items_json"))
                    d["upi_uri"] = (
                        f"upi://pay?pa={urllib.parse.quote(d['upi_id'])}"
                        f"&pn={urllib.parse.quote(d['shop_name'])}"
                        f"&am={d['total_amount']}&cu={d['currency']}"
                        f"&tn={urllib.parse.quote(d['ticket_id'])}"
                    )
                    self._send_json(200, {"ticket": d})
                finally:
                    conn.close()
                return

        self._send_json(404, {"error": "API endpoint not found."})

    # ------------------------------------------------------------------
    # API POST Routes
    # ------------------------------------------------------------------

    def _handle_api_post(self, path: str) -> None:
        body = self._read_json_body()
        if body is None:
            self._send_json(400, {"error": "Invalid JSON request body."})
            return

        if path == "/api/citizens/register":
            self._post_citizen_register(body)
            return
        if path == "/api/auth/request-otp":
            self._post_request_otp(body)
            return
        if path == "/api/auth/verify-otp":
            self._post_verify_otp(body)
            return
        if path == "/api/auth/logout":
            self._post_logout(CITIZEN_COOKIE, "CITIZEN")
            return
        if path == "/api/bookings":
            self._post_create_booking(body)
            return

        if path == "/api/staff/login":
            self._post_staff_login(body)
            return
        if path == "/api/staff/logout":
            self._post_logout(STAFF_COOKIE, "STAFF")
            return

        # Protected Staff POST routes
        if path.startswith("/api/staff/"):
            staff_sess = self._get_active_session(STAFF_COOKIE, "STAFF")
            if not staff_sess:
                self._send_json(401, {"error": "Unauthorized: Official FPS Staff login required."})
                return
            if path == "/api/staff/verify-handover":
                self._post_staff_verify_handover(body, staff_sess)
                return
            if path == "/api/staff/stock":
                self._post_staff_update_stock(body, staff_sess)
                return

        self._send_json(404, {"error": "API endpoint not found."})

    def _post_citizen_register(self, body: dict) -> None:
        full_name = str(body.get("full_name", "")).strip()
        raw_phone = str(body.get("phone", "")).strip()
        card_id = re.sub(r"\D", "", str(body.get("ration_card_id", "")))
        card_type = str(body.get("card_type", "PHH")).strip().upper()
        assigned_shop_id = str(body.get("assigned_shop_id", "")).strip()
        country_mode = str(body.get("country_mode", "IN")).strip().upper()

        if len(full_name) < 2:
            self._send_json(400, {"error": "Enter the cardholder's full name (minimum 2 characters)."})
            return
        if not re.fullmatch(r"\d{12}", card_id):
            self._send_json(400, {"error": "Enter a valid 12-digit Ration Card ID."})
            return
        if card_type not in ("PHH", "AAY", "NPHH"):
            self._send_json(400, {"error": "Card category must be PHH, AAY, or NPHH."})
            return

        phone_e164 = normalize_e164_phone(raw_phone, country_mode)
        if not phone_e164:
            self._send_json(400, {"error": "Enter a valid 10-digit Indian (+91) or Sri Lankan (+94) mobile number."})
            return

        conn = get_connection()
        try:
            shop = conn.execute("SELECT * FROM shops WHERE id = ?", (assigned_shop_id,)).fetchone()
            if not shop:
                self._send_json(400, {"error": "Select a valid Fair Price Shop."})
                return

            existing = conn.execute("SELECT * FROM citizens WHERE ration_card_id = ?", (card_id,)).fetchone()
            if existing:
                if existing["assigned_shop_id"] != assigned_shop_id:
                    self._send_json(
                        403,
                        {
                            "error": f"Statutory Rule: Ration Card {card_id} is permanently bound to {existing['assigned_shop_id']}. Cannot reassign to {assigned_shop_id}.",
                            "assigned_shop_id": existing["assigned_shop_id"],
                        },
                    )
                    return
                with conn:
                    conn.execute(
                        "UPDATE citizens SET full_name = ?, phone = ?, card_type = ? WHERE ration_card_id = ?",
                        (full_name, phone_e164, card_type, card_id),
                    )
                self._send_json(200, {
                    "registered": True,
                    "updated": True,
                    "ration_card_id": card_id,
                    "phone_e164": phone_e164,
                    "assigned_shop_id": existing["assigned_shop_id"],
                })
                return

            with conn:
                conn.execute(
                    "INSERT INTO citizens (ration_card_id, full_name, phone, card_type, assigned_shop_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (card_id, full_name, phone_e164, card_type, assigned_shop_id, utc_now_iso()),
                )
            self._send_json(201, {
                "registered": True,
                "ration_card_id": card_id,
                "phone_e164": phone_e164,
                "assigned_shop_id": assigned_shop_id,
            })
        finally:
            conn.close()

    def _post_request_otp(self, body: dict) -> None:
        card_id = re.sub(r"\D", "", str(body.get("ration_card_id", "")))
        raw_phone = str(body.get("phone", "")).strip()
        country_mode = str(body.get("country_mode", "IN")).strip().upper()

        if not re.fullmatch(r"\d{12}", card_id):
            self._send_json(400, {"error": "Enter a valid 12-digit Ration Card ID."})
            return

        phone_e164 = normalize_e164_phone(raw_phone, country_mode)
        if not phone_e164:
            self._send_json(400, {"error": "Enter a valid mobile number."})
            return

        now_sec = int(time.time())
        conn = get_connection()
        try:
            citizen = conn.execute("SELECT * FROM citizens WHERE ration_card_id = ?", (card_id,)).fetchone()
            if not citizen:
                self._send_json(404, {"error": "Ration Card not registered yet. Complete registration first."})
                return
            if citizen["phone"] != phone_e164:
                self._send_json(403, {"error": "Mobile number does not match the registered Ration Card."})
                return

            existing_otp = conn.execute(
                "SELECT * FROM otp_records WHERE phone = ? AND purpose = 'LOGIN' ORDER BY id DESC LIMIT 1",
                (phone_e164,),
            ).fetchone()
            if existing_otp and int(existing_otp["locked_until"]) > now_sec:
                retry_sec = int(existing_otp["locked_until"]) - now_sec
                self._send_json(429, {
                    "error": f"Account locked after 5 wrong OTP attempts. Try again in {retry_sec}s.",
                    "locked": True,
                    "retryAfterSeconds": retry_sec,
                })
                return

            otp = generate_6_digit_otp()
            otp_hash = hash_otp(otp)
            expires_at = now_sec + OTP_TTL_SEC

            sms_res = send_sms(
                phone_e164,
                f"Ration Shop Time Slot Login OTP: {otp}. Valid for 5 minutes. Do not share with anyone.",
            )
            if not sms_res.get("sent"):
                self._send_json(503, {
                    "error": sms_res.get("error", "SMS delivery failed."),
                    "sms_provider": sms_res.get("provider"),
                })
                return

            with conn:
                conn.execute("DELETE FROM otp_records WHERE phone = ? AND purpose = 'LOGIN'", (phone_e164,))
                conn.execute(
                    "INSERT INTO otp_records (phone, purpose, otp_hash, attempts, locked_until, expires_at, created_at) VALUES (?, 'LOGIN', ?, 0, 0, ?, ?)",
                    (phone_e164, otp_hash, expires_at, utc_now_iso()),
                )

            self._send_json(200, {
                "otp_sent": True,
                "phone_masked": mask_phone(phone_e164),
                "expires_in_seconds": OTP_TTL_SEC,
                "provider": sms_res.get("provider"),
            })
        finally:
            conn.close()

    def _post_verify_otp(self, body: dict) -> None:
        card_id = re.sub(r"\D", "", str(body.get("ration_card_id", "")))
        raw_phone = str(body.get("phone", "")).strip()
        otp_input = str(body.get("otp", "")).strip()
        country_mode = str(body.get("country_mode", "IN")).strip().upper()

        phone_e164 = normalize_e164_phone(raw_phone, country_mode)
        if not phone_e164 or not re.fullmatch(r"\d{12}", card_id):
            self._send_json(400, {"error": "Valid Ration Card ID and mobile number are required."})
            return

        now_sec = int(time.time())
        conn = get_connection()
        try:
            citizen = conn.execute("SELECT * FROM citizens WHERE ration_card_id = ?", (card_id,)).fetchone()
            if not citizen or citizen["phone"] != phone_e164:
                self._send_json(403, {"error": "Citizen credentials do not match."})
                return

            rec = conn.execute(
                "SELECT * FROM otp_records WHERE phone = ? AND purpose = 'LOGIN' ORDER BY id DESC LIMIT 1",
                (phone_e164,),
            ).fetchone()
            if not rec:
                self._send_json(400, {"error": "No active OTP request found. Request a new OTP."})
                return

            if int(rec["locked_until"]) > now_sec:
                retry_sec = int(rec["locked_until"]) - now_sec
                self._send_json(429, {
                    "error": f"Security lockout active. Try again in {retry_sec}s.",
                    "locked": True,
                    "attempts": int(rec["attempts"]),
                    "retryAfterSeconds": retry_sec,
                })
                return

            if int(rec["expires_at"]) < now_sec:
                self._send_json(400, {"error": "OTP expired. Request a new 6-digit OTP."})
                return

            if not (re.fullmatch(r"\d{6}", otp_input) and verify_otp_hash(otp_input, rec["otp_hash"])):
                new_attempts = int(rec["attempts"]) + 1
                if new_attempts >= OTP_MAX_ATTEMPTS:
                    locked_until = now_sec + OTP_LOCKOUT_SEC
                    with conn:
                        conn.execute(
                            "UPDATE otp_records SET attempts = ?, locked_until = ? WHERE id = ?",
                            (new_attempts, locked_until, rec["id"]),
                        )
                    self._send_json(429, {
                        "error": f"Security Lockout: 5 wrong OTP entries detected. Locked for {OTP_LOCKOUT_SEC}s.",
                        "locked": True,
                        "attempts": new_attempts,
                        "retryAfterSeconds": OTP_LOCKOUT_SEC,
                    })
                    return

                with conn:
                    conn.execute("UPDATE otp_records SET attempts = ? WHERE id = ?", (new_attempts, rec["id"]))
                self._send_json(401, {
                    "error": f"Incorrect OTP. {OTP_MAX_ATTEMPTS - new_attempts} attempt(s) remaining.",
                    "locked": False,
                    "attempts": new_attempts,
                    "attemptsLeft": OTP_MAX_ATTEMPTS - new_attempts,
                })
                return

            # Valid OTP -> consume record & issue HttpOnly citizen_session cookie
            sid = secrets.token_hex(24)
            exp = now_sec + SESSION_TTL_SEC
            with conn:
                conn.execute("DELETE FROM otp_records WHERE id = ?", (rec["id"],))
                conn.execute(
                    "INSERT INTO sessions (session_id, subject_type, subject_id, assigned_shop_id, role, expires_at, created_at) VALUES (?, 'CITIZEN', ?, ?, 'CITIZEN', ?, ?)",
                    (sid, citizen["ration_card_id"], citizen["assigned_shop_id"], exp, utc_now_iso()),
                )

            token = sign_cookie_value({"sid": sid, "typ": "CITIZEN", "exp": exp})
            self._send_json(
                200,
                {"authenticated": True, "ration_card_id": citizen["ration_card_id"]},
                extra_headers=[self._make_cookie_header(CITIZEN_COOKIE, token, SESSION_TTL_SEC)],
            )
        finally:
            conn.close()

    def _post_create_booking(self, body: dict) -> None:
        sess = self._get_active_session(CITIZEN_COOKIE, "CITIZEN")
        if not sess:
            self._send_json(401, {"error": "Citizen session expired. Please verify OTP again."})
            return

        req_shop_id = str(body.get("shop_id", "")).strip()
        slot_date = str(body.get("slot_date", "")).strip()
        slot_time = str(body.get("slot_time", "")).strip()

        valid_slots = {w["id"]: w for w in SLOT_WINDOWS}
        if slot_time not in valid_slots:
            self._send_json(400, {"error": "Invalid time slot window selected."})
            return

        date_ok, date_reason = evaluate_slot_date(slot_date)
        if not date_ok:
            self._send_json(400, {"error": date_reason})
            return

        conn = get_connection()
        try:
            citizen = conn.execute("SELECT * FROM citizens WHERE ration_card_id = ?", (sess["subject_id"],)).fetchone()
            if not citizen:
                self._send_json(401, {"error": "Citizen profile not found."})
                return

            # Strict Assigned Shop Rule
            if req_shop_id and req_shop_id != citizen["assigned_shop_id"]:
                self._send_json(
                    403,
                    {
                        "error": f"OFFICIAL POLICY VIOLATION: Ration Card {citizen['ration_card_id']} is bound strictly to {citizen['assigned_shop_id']}. Cross-shop booking rejected.",
                        "assigned_shop_id": citizen["assigned_shop_id"],
                    },
                )
                return

            shop = conn.execute("SELECT * FROM shops WHERE id = ?", (citizen["assigned_shop_id"],)).fetchone()
            if not shop or not shop["is_open"]:
                self._send_json(409, {"error": "Your assigned Fair Price Shop is currently marked closed."})
                return

            ent = compute_entitlements(citizen["card_type"], shop["country_mode"])
            pickup_otp = generate_6_digit_otp()
            pickup_otp_hash = hash_otp(pickup_otp)
            ticket_id = f"RSTS-{shop['id'][-4:]}-{secrets.token_hex(3).upper()}"

            # Atomic transaction for capacity + stock verification
            conn.execute("BEGIN IMMEDIATE")
            cnt = conn.execute(
                "SELECT COUNT(*) FROM bookings WHERE shop_id = ? AND slot_date = ? AND slot_time = ? AND status != 'CANCELLED'",
                (shop["id"], slot_date, slot_time),
            ).fetchone()[0]
            if cnt >= valid_slots[slot_time]["capacity"]:
                conn.rollback()
                self._send_json(409, {"error": "Selected time slot is fully booked (15/15). Choose another slot."})
                return

            stock_rows = conn.execute("SELECT commodity_key, quantity_available FROM shop_stock WHERE shop_id = ?", (shop["id"],)).fetchall()
            stock_map = {r["commodity_key"]: int(r["quantity_available"]) for r in stock_rows}
            for item in ent["items"]:
                if item["qty"] > 0 and stock_map.get(item["commodity_key"], 0) < item["qty"]:
                    conn.rollback()
                    self._send_json(409, {"error": f"Insufficient shop stock for {item['name']}."})
                    return

            conn.execute(
                """
                INSERT INTO bookings (
                    ticket_id, ration_card_id, shop_id, slot_date, slot_time,
                    items_json, total_amount, currency, pickup_otp_hash, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'BOOKED', ?)
                """,
                (
                    ticket_id,
                    citizen["ration_card_id"],
                    shop["id"],
                    slot_date,
                    slot_time,
                    json.dumps(ent["items"]),
                    ent["total_amount"],
                    ent["currency"],
                    pickup_otp_hash,
                    utc_now_iso(),
                ),
            )
            conn.commit()

            slot_label = valid_slots[slot_time]["label"]
            sms_res = send_sms(
                citizen["phone"],
                f"Ration Slot Booked! Ticket: {ticket_id} | Shop: {shop['id']} | {slot_date} {slot_label} | Counter Pickup OTP: {pickup_otp}",
            )

            self._send_json(201, {
                "booking": {
                    "ticket_id": ticket_id,
                    "ration_card_id": citizen["ration_card_id"],
                    "citizen_name": citizen["full_name"],
                    "card_type": citizen["card_type"],
                    "shop_id": shop["id"],
                    "shop_name": shop["name"],
                    "slot_date": slot_date,
                    "slot_time": slot_time,
                    "slot_label": slot_label,
                    "items": ent["items"],
                    "total_amount": ent["total_amount"],
                    "currency": ent["currency"],
                    "currency_symbol": ent["currency_symbol"],
                    "status": "BOOKED",
                },
                "pickup_otp_sms_sent": sms_res.get("sent", False),
                "sms_note": "Pickup OTP sent to your registered mobile via SMS."
                if sms_res.get("sent")
                else sms_res.get("error", "SMS gateway unconfigured; configure .env for real Pickup OTP SMS."),
            })
        except Exception as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            self._send_json(500, {"error": f"Booking failed: {exc}"})
        finally:
            conn.close()

    def _post_staff_login(self, body: dict) -> None:
        staff_id = str(body.get("staff_id", "")).strip().upper()
        password = str(body.get("password", ""))
        if not staff_id or not password:
            self._send_json(400, {"error": "Staff ID and password are required."})
            return

        conn = get_connection()
        try:
            staff = conn.execute("SELECT * FROM staff_users WHERE UPPER(staff_id) = ?", (staff_id,)).fetchone()
            if not staff or not verify_password(password, staff["password_hash"]):
                self._send_json(401, {"error": "Invalid Staff ID or password."})
                return

            sid = secrets.token_hex(24)
            now_sec = int(time.time())
            exp = now_sec + SESSION_TTL_SEC
            with conn:
                conn.execute(
                    "INSERT INTO sessions (session_id, subject_type, subject_id, assigned_shop_id, role, expires_at, created_at) VALUES (?, 'STAFF', ?, ?, ?, ?, ?)",
                    (sid, staff["staff_id"], staff["assigned_shop_id"], staff["role"], exp, utc_now_iso()),
                )

            token = sign_cookie_value({"sid": sid, "typ": "STAFF", "exp": exp})
            self._send_json(
                200,
                {
                    "authenticated": True,
                    "staff": {
                        "staff_id": staff["staff_id"],
                        "full_name": staff["full_name"],
                        "assigned_shop_id": staff["assigned_shop_id"],
                        "role": staff["role"],
                    },
                },
                extra_headers=[self._make_cookie_header(STAFF_COOKIE, token, SESSION_TTL_SEC)],
            )
        finally:
            conn.close()

    def _post_logout(self, cookie_name: str, subject_type: str) -> None:
        sess = self._get_active_session(cookie_name, subject_type)
        if sess:
            conn = get_connection()
            try:
                with conn:
                    conn.execute("DELETE FROM sessions WHERE session_id = ?", (sess["session_id"],))
            finally:
                conn.close()
        self._send_json(200, {"logged_out": True}, extra_headers=[self._clear_cookie_header(cookie_name)])

    def _post_staff_verify_handover(self, body: dict, staff_sess: dict) -> None:
        ticket_id = str(body.get("ticket_id", "")).strip().upper()
        pickup_otp = str(body.get("pickup_otp", "")).strip()
        upi_ref = str(body.get("upi_ref", "")).strip()

        if not ticket_id or not re.fullmatch(r"\d{6}", pickup_otp):
            self._send_json(400, {"error": "Ticket ID and 6-digit Pickup OTP are required."})
            return

        conn = get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            booking = conn.execute("SELECT * FROM bookings WHERE UPPER(ticket_id) = ?", (ticket_id,)).fetchone()
            if not booking:
                conn.rollback()
                self._send_json(404, {"error": f"Ticket {ticket_id} not found."})
                return
            if booking["shop_id"] != staff_sess["assigned_shop_id"]:
                conn.rollback()
                self._send_json(403, {"error": f"Forbidden: Ticket belongs to {booking['shop_id']}, not {staff_sess['assigned_shop_id']}."})
                return
            if booking["status"] != "BOOKED":
                conn.rollback()
                self._send_json(409, {"error": f"Ticket status is already '{booking['status']}'."})
                return
            if not verify_otp_hash(pickup_otp, booking["pickup_otp_hash"]):
                conn.rollback()
                self._send_json(401, {"error": "Pickup OTP does not match. Handover blocked."})
                return

            total_amt = int(booking["total_amount"])
            if total_amt > 0:
                if not re.fullmatch(r"\d{12}", upi_ref):
                    conn.rollback()
                    self._send_json(400, {"error": "Enter the valid 12-digit UPI UTR / Reference Number."})
                    return
            else:
                upi_ref = upi_ref or "FREE-NFSA-0"

            items = json.loads(booking["items_json"])
            now_iso = utc_now_iso()
            for item in items:
                qty = int(item.get("qty", 0))
                if qty <= 0:
                    continue
                cur = conn.execute(
                    """
                    UPDATE shop_stock
                    SET quantity_available = quantity_available - ?, updated_at = ?
                    WHERE shop_id = ? AND commodity_key = ? AND quantity_available >= ?
                    """,
                    (qty, now_iso, booking["shop_id"], item["commodity_key"], qty),
                )
                if cur.rowcount == 0:
                    conn.rollback()
                    self._send_json(409, {"error": f"Insufficient stock for {item['name']}."})
                    return

            conn.execute(
                "UPDATE bookings SET status = 'HANDED_OVER', upi_ref = ?, handed_over_at = ? WHERE ticket_id = ?",
                (upi_ref, now_iso, booking["ticket_id"]),
            )
            conn.commit()

            stock_rows = conn.execute(
                "SELECT commodity_key, name, unit, quantity_available, updated_at FROM shop_stock WHERE shop_id = ? ORDER BY id",
                (booking["shop_id"],),
            ).fetchall()

            self._send_json(200, {
                "handed_over": True,
                "ticket_id": booking["ticket_id"],
                "upi_ref": upi_ref,
                "total_amount": total_amt,
                "currency": booking["currency"],
                "handed_over_at": now_iso,
                "updated_stock": [dict(r) for r in stock_rows],
            })
        except Exception as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            self._send_json(500, {"error": f"Handover failed: {exc}"})
        finally:
            conn.close()

    def _post_staff_update_stock(self, body: dict, staff_sess: dict) -> None:
        shop_id = staff_sess["assigned_shop_id"]
        updates = body.get("updates", [])
        is_open = body.get("is_open")

        conn = get_connection()
        try:
            with conn:
                if is_open is not None:
                    conn.execute("UPDATE shops SET is_open = ? WHERE id = ?", (1 if is_open else 0, shop_id))
                now_iso = utc_now_iso()
                if isinstance(updates, list):
                    for upd in updates:
                        key = str(upd.get("commodity_key", "")).strip()
                        try:
                            qty = int(upd.get("quantity_available", -1))
                        except (TypeError, ValueError):
                            continue
                        if key and qty >= 0:
                            conn.execute(
                                "UPDATE shop_stock SET quantity_available = ?, updated_at = ? WHERE shop_id = ? AND commodity_key = ?",
                                (qty, now_iso, shop_id, key),
                            )

            shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
            stock = conn.execute(
                "SELECT commodity_key, name, unit, quantity_available, updated_at FROM shop_stock WHERE shop_id = ? ORDER BY id",
                (shop_id,),
            ).fetchall()
            self._send_json(200, {"shop": dict(shop), "stock": [dict(r) for r in stock]})
        finally:
            conn.close()


def run_server() -> None:
    port = int(os.environ.get("PORT", "3000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), RationPortalHandler)
    print(f"Ration Shop Time Slot Full-Stack Server listening at http://localhost:{port}/ (SMS provider: {get_sms_provider()})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
