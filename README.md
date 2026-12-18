# Ration Shop Time Slot — Full-Stack Civic Platform

> *"Serving the community, 1 bag at a time."*  
> Modeled on **GIGW 3.0** & **DBIM 3.0** standards with persistent **SQLite** storage, strict **Citizen vs. Staff RBAC**, and **real SMS OTP delivery**.

---

## Quick Start

1. Copy `.env.example` to `.env` and configure your SMS gateway (see [SETUP_SMS.md](SETUP_SMS.md)):
   ```bat
   copy .env.example .env
   ```
2. Launch the server (`http://localhost:3000`):
   ```bat
   start.bat
   ```
   Or directly via Python:
   ```bat
   C:\msys64\ucrt64\bin\python.exe server.py
   ```
3. Open:
   - **Citizen Portal:** `http://localhost:3000/`
   - **Official FPS Staff Terminal:** `http://localhost:3000/staff.html`

---

## Seeded Official Staff Credentials (Staff Portal Only)

These accounts are stored in `data/ration_portal.db` using salted `scrypt` password hashes. Each officer is strictly isolated to their assigned Fair Price Shop:

| Staff ID | Assigned Shop | Password | Role |
| :--- | :--- | :--- | :--- |
| `FPS-STAFF-0412` | `FPS-TN-0412 — Anna Nagar Ward 14` (IN) | `Staff@2026` | `FPS_OFFICER` |
| `FPS-STAFF-0418` | `FPS-TN-0418 — Tambaram East` (IN) | `Staff@2026` | `FPS_OFFICER` |
| `FPS-STAFF-0425` | `FPS-TN-0425 — Madurai Tallakulam` (IN) | `Staff@2026` | `FPS_OFFICER` |
| `LK-STAFF-02` | `LK-SATHOSA-02 — Colombo-02` (LK) | `Staff@2026` | `FPS_OFFICER` |
| `LK-STAFF-KY` | `LK-SATHOSA-KY — Kandy` (LK) | `Staff@2026` | `FPS_OFFICER` |
| `LK-STAFF-JF` | `LK-COOPFED-JF — Jaffna` (LK) | `Staff@2026` | `FPS_OFFICER` |

---

## Architecture

- `server.py` — HTTP server (`localhost:3000`), static asset serving (blocks `data/`, `.env`, `*.py`), RBAC middleware, and REST APIs.
- `db.py` — SQLite schema (`shops`, `shop_stock`, `citizens`, `staff_users`, `otp_records`, `bookings`, `sessions`) and deterministic PDS entitlement rules.
- `security.py` — Salted `scrypt` password hashing, salted SHA-256 OTP hashing, `secrets` 6-digit OTP generation, HMAC-signed `HttpOnly; SameSite=Strict` cookies, and E.164 phone normalization.
- `services/sms_service.py` — Real SMS delivery via Twilio REST API or Fast2SMS BulkV2 API.
- `index.html` + `js/app.js` — Citizen Portal (Registration, Real SMS OTP, Live SQLite Stock, Slot Booking, Code 128B Barcode Ticket, Transaction History).
- `staff.html` + `js/staff.js` — RBAC-protected FPS Officer Terminal (Login gate, Shop-isolated queue, BarcodeDetector/Image/Manual scanner, Pickup OTP verification, UPI link & UTR recording, Stock Restock & Open/Close toggle).
