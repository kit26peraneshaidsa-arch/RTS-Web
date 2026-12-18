"""SQLite database initialization, seeding, and deterministic PDS rules."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from security import hash_password

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "ration_portal.db"

SLOT_WINDOWS = [
    {"id": "0830-0930", "label": "08:30 AM – 09:30 AM", "capacity": 15},
    {"id": "0930-1030", "label": "09:30 AM – 10:30 AM", "capacity": 15},
    {"id": "1030-1130", "label": "10:30 AM – 11:30 AM", "capacity": 15},
    {"id": "1130-1230", "label": "11:30 AM – 12:30 PM", "capacity": 15},
    {"id": "1500-1600", "label": "03:00 PM – 04:00 PM", "capacity": 15},
    {"id": "1600-1700", "label": "04:00 PM – 05:00 PM", "capacity": 15},
    {"id": "1700-1800", "label": "05:00 PM – 06:00 PM", "capacity": 15},
    {"id": "1800-1900", "label": "06:00 PM – 07:00 PM", "capacity": 15},
]

COMMODITY_CATALOG = {
    "IN": [
        {"key": "rice", "name": "Boiled / Raw Rice", "unit": "kg", "image": "assets/images/commodity-rice.jpg", "i18n_key": "comm_rice"},
        {"key": "wheat", "name": "Wheat (Substitution Option)", "unit": "kg", "image": "assets/images/commodity-wheat.jpg", "i18n_key": "comm_wheat"},
        {"key": "dal", "name": "Toor Dal", "unit": "kg", "image": "assets/images/commodity-dal.jpg", "i18n_key": "comm_dal"},
        {"key": "sugar", "name": "Sugar", "unit": "kg", "image": "assets/images/commodity-sugar.jpg", "i18n_key": "comm_sugar"},
        {"key": "oil", "name": "Fortified Palm Oil", "unit": "L", "image": "assets/images/commodity-oil.jpg", "i18n_key": "comm_oil"},
    ],
    "LK": [
        {"key": "white_rice", "name": "White Raw Rice", "unit": "kg", "image": "assets/images/commodity-rice.jpg", "i18n_key": "comm_lk_white_rice"},
        {"key": "red_rice", "name": "Red Raw Rice", "unit": "kg", "image": "assets/images/farmers-harvest.jpg", "i18n_key": "comm_lk_red_rice"},
        {"key": "wheat_flour", "name": "Wheat Flour", "unit": "kg", "image": "assets/images/commodity-wheat.jpg", "i18n_key": "comm_lk_wheat_flour"},
        {"key": "red_lentils", "name": "Red Lentils", "unit": "kg", "image": "assets/images/commodity-dal.jpg", "i18n_key": "comm_lk_red_lentils"},
        {"key": "white_sugar", "name": "White Sugar", "unit": "kg", "image": "assets/images/commodity-sugar.jpg", "i18n_key": "comm_lk_white_sugar"},
    ],
}

ENTITLEMENTS = {
    "IN": {
        "PHH": {
            "label": "PHH (Priority Household)",
            "currency": "INR",
            "symbol": "₹",
            "items": {"rice": (20, 0), "wheat": (0, 0), "dal": (1, 30), "sugar": (2, 50), "oil": (1, 25)},
        },
        "AAY": {
            "label": "AAY (Antyodaya Anna Yojana)",
            "currency": "INR",
            "symbol": "₹",
            "items": {"rice": (35, 0), "wheat": (0, 0), "dal": (1, 30), "sugar": (2, 27), "oil": (1, 25)},
        },
        "NPHH": {
            "label": "NPHH (Non-Priority Household)",
            "currency": "INR",
            "symbol": "₹",
            "items": {"rice": (16, 0), "wheat": (0, 0), "dal": (1, 30), "sugar": (2, 50), "oil": (1, 25)},
        },
    },
    "LK": {
        "PHH": {
            "label": "Aswesuma Vulnerable Family",
            "currency": "LKR",
            "symbol": "LKR ",
            "items": {"white_rice": (10, 2100), "red_rice": (10, 2050), "wheat_flour": (5, 950), "red_lentils": (2, 680), "white_sugar": (2, 520)},
        },
        "AAY": {
            "label": "Aswesuma Extremely Poor Tier",
            "currency": "LKR",
            "symbol": "LKR ",
            "items": {"white_rice": (15, 1500), "red_rice": (15, 1500), "wheat_flour": (5, 650), "red_lentils": (2, 450), "white_sugar": (2, 380)},
        },
        "NPHH": {
            "label": "COOPFED Standard Household",
            "currency": "LKR",
            "symbol": "LKR ",
            "items": {"white_rice": (8, 1680), "red_rice": (8, 1640), "wheat_flour": (3, 570), "red_lentils": (1, 340), "white_sugar": (2, 520)},
        },
    },
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def compute_entitlements(card_type: str, country_mode: str) -> dict:
    mode = country_mode if country_mode in ENTITLEMENTS else "IN"
    tier = card_type if card_type in ENTITLEMENTS[mode] else "PHH"
    plan = ENTITLEMENTS[mode][tier]
    total = 0
    lines = []
    for comm in COMMODITY_CATALOG[mode]:
        qty, price = plan["items"].get(comm["key"], (0, 0))
        total += price
        lines.append({
            "commodity_key": comm["key"],
            "name": comm["name"],
            "unit": comm["unit"],
            "image": comm["image"],
            "i18n_key": comm["i18n_key"],
            "qty": qty,
            "price": price,
            "note_key": "wheat_sub_note" if comm["key"] == "wheat" else None,
        })
    return {
        "plan_label": plan["label"],
        "currency": plan["currency"],
        "currency_symbol": plan["symbol"],
        "total_amount": total,
        "items": lines,
    }


def init_db() -> None:
    conn = get_connection()
    with conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS shops (
                id TEXT PRIMARY KEY,
                shop_code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                address TEXT NOT NULL,
                timings TEXT NOT NULL,
                country_mode TEXT NOT NULL CHECK(country_mode IN ('IN', 'LK')),
                upi_id TEXT NOT NULL,
                is_open INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS shop_stock (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_id TEXT NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
                commodity_key TEXT NOT NULL,
                name TEXT NOT NULL,
                unit TEXT NOT NULL,
                quantity_available INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                UNIQUE(shop_id, commodity_key)
            );

            CREATE TABLE IF NOT EXISTS citizens (
                ration_card_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                card_type TEXT NOT NULL CHECK(card_type IN ('PHH', 'AAY', 'NPHH')),
                assigned_shop_id TEXT NOT NULL REFERENCES shops(id),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS staff_users (
                staff_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                assigned_shop_id TEXT NOT NULL REFERENCES shops(id),
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('FPS_OFFICER', 'ADMIN'))
            );

            CREATE TABLE IF NOT EXISTS otp_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT NOT NULL,
                purpose TEXT NOT NULL CHECK(purpose IN ('LOGIN', 'PICKUP')),
                otp_hash TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                locked_until INTEGER NOT NULL DEFAULT 0,
                expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_otp_phone_purpose ON otp_records(phone, purpose);

            CREATE TABLE IF NOT EXISTS bookings (
                ticket_id TEXT PRIMARY KEY,
                ration_card_id TEXT NOT NULL REFERENCES citizens(ration_card_id),
                shop_id TEXT NOT NULL REFERENCES shops(id),
                slot_date TEXT NOT NULL,
                slot_time TEXT NOT NULL,
                items_json TEXT NOT NULL,
                total_amount INTEGER NOT NULL,
                currency TEXT NOT NULL,
                pickup_otp_hash TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('BOOKED', 'HANDED_OVER', 'CANCELLED')),
                upi_ref TEXT,
                created_at TEXT NOT NULL,
                handed_over_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_bookings_shop_slot ON bookings(shop_id, slot_date, slot_time, status);
            CREATE INDEX IF NOT EXISTS idx_bookings_card ON bookings(ration_card_id);

            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                subject_type TEXT NOT NULL CHECK(subject_type IN ('CITIZEN', 'STAFF')),
                subject_id TEXT NOT NULL,
                assigned_shop_id TEXT,
                role TEXT,
                expires_at INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed shops only if empty
        existing_shops = conn.execute("SELECT COUNT(*) FROM shops").fetchone()[0]
        if existing_shops == 0:
            now = utc_now_iso()
            shops_seed = [
                ("FPS-TN-0412", "FPS-TN-0412", "FPS-TN-0412 — Anna Nagar Ward 14", "2nd Avenue, Anna Nagar, Chennai 600040", "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM", "IN", "fpstn0412@oksbi", 1),
                ("FPS-TN-0418", "FPS-TN-0418", "FPS-TN-0418 — Tambaram East", "Velachery Main Rd, Tambaram East, Chennai 600059", "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM", "IN", "fpstn0418@oksbi", 1),
                ("FPS-TN-0425", "FPS-TN-0425", "FPS-TN-0425 — Madurai Tallakulam", "Alagar Kovil Main Rd, Tallakulam, Madurai 625002", "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM", "IN", "fpstn0425@oksbi", 1),
                ("LK-SATHOSA-02", "LK-SATHOSA-02", "Lanka Sathosa Colombo-02", "Union Place, Colombo 02", "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM", "LK", "sathosa02@lankapay", 1),
                ("LK-SATHOSA-KY", "LK-SATHOSA-KY", "Lanka Sathosa Kandy", "Peradeniya Rd, Kandy 20000", "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM", "LK", "sathosaky@lankapay", 1),
                ("LK-COOPFED-JF", "LK-COOPFED-JF", "COOPFED Jaffna", "Hospital Rd, Jaffna 40000", "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM", "LK", "coopfedjf@lankapay", 1),
            ]
            conn.executemany(
                "INSERT INTO shops (id, shop_code, name, address, timings, country_mode, upi_id, is_open) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                shops_seed,
            )

            stock_seed = {
                "FPS-TN-0412": {"rice": 1450, "wheat": 320, "dal": 210, "sugar": 260, "oil": 195},
                "FPS-TN-0418": {"rice": 1180, "wheat": 240, "dal": 165, "sugar": 190, "oil": 140},
                "FPS-TN-0425": {"rice": 980, "wheat": 185, "dal": 140, "sugar": 175, "oil": 120},
                "LK-SATHOSA-02": {"white_rice": 1200, "red_rice": 980, "wheat_flour": 600, "red_lentils": 420, "white_sugar": 380},
                "LK-SATHOSA-KY": {"white_rice": 950, "red_rice": 840, "wheat_flour": 510, "red_lentils": 350, "white_sugar": 310},
                "LK-COOPFED-JF": {"white_rice": 870, "red_rice": 790, "wheat_flour": 430, "red_lentils": 300, "white_sugar": 270},
            }
            for shop_id, _code, _name, _addr, _tim, mode, _upi, _open in shops_seed:
                for comm in COMMODITY_CATALOG[mode]:
                    qty = stock_seed[shop_id][comm["key"]]
                    conn.execute(
                        "INSERT INTO shop_stock (shop_id, commodity_key, name, unit, quantity_available, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (shop_id, comm["key"], comm["name"], comm["unit"], qty, now),
                    )

        # Seed staff accounts if empty
        existing_staff = conn.execute("SELECT COUNT(*) FROM staff_users").fetchone()[0]
        if existing_staff == 0:
            default_hash = hash_password("Staff@2026")
            staff_seed = [
                ("FPS-STAFF-0412", "R. Balasubramanian (FPS Officer)", "FPS-TN-0412", default_hash, "FPS_OFFICER"),
                ("FPS-STAFF-0418", "M. Selvam (FPS Officer)", "FPS-TN-0418", default_hash, "FPS_OFFICER"),
                ("FPS-STAFF-0425", "K. Sundari (FPS Officer)", "FPS-TN-0425", default_hash, "FPS_OFFICER"),
                ("LK-STAFF-02", "D. Jayawardena (Colombo-02 Officer)", "LK-SATHOSA-02", default_hash, "FPS_OFFICER"),
                ("LK-STAFF-KY", "P. Wickramasinghe (Kandy Officer)", "LK-SATHOSA-KY", default_hash, "FPS_OFFICER"),
                ("LK-STAFF-JF", "V. Nadarajah (Jaffna Officer)", "LK-COOPFED-JF", default_hash, "FPS_OFFICER"),
            ]
            conn.executemany(
                "INSERT INTO staff_users (staff_id, full_name, assigned_shop_id, password_hash, role) VALUES (?, ?, ?, ?, ?)",
                staff_seed,
            )
    conn.close()
