/**
 * Deterministic Public Distribution System (PDS) Rule Engine
 * Zero Machine Learning — strictly rule-based entitlements, shop binding,
 * holiday/past-date blocking, and slot capacity enforcement.
 */

export const COUNTRY_PROFILES = {
  IN: {
    code: "IN",
    name: "India (NFSA / TNPDS)",
    currencyCode: "INR",
    currencySymbol: "₹",
    hoursLabel: "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM",
    shops: [
      {
        id: "FPS-TN-0412",
        name: "FPS-TN-0412 — Anna Nagar Ward 14",
        address: "2nd Avenue, Anna Nagar, Chennai 600040",
        initialStock: { rice: 1450, wheat: 320, dal: 210, sugar: 260, oil: 195 }
      },
      {
        id: "FPS-TN-0418",
        name: "FPS-TN-0418 — Tambaram East",
        address: "Velachery Main Rd, Tambaram East, Chennai 600059",
        initialStock: { rice: 1180, wheat: 240, dal: 165, sugar: 190, oil: 140 }
      },
      {
        id: "FPS-TN-0425",
        name: "FPS-TN-0425 — Madurai Tallakulam",
        address: "Alagar Kovil Main Rd, Tallakulam, Madurai 625002",
        initialStock: { rice: 980, wheat: 185, dal: 140, sugar: 175, oil: 120 }
      }
    ],
    commodities: [
      {
        id: "rice",
        i18nKey: "comm_rice",
        defaultName: "Boiled / Raw Rice",
        unit: "kg",
        image: "assets/images/commodity-rice.jpg",
        altKey: "alt_rice"
      },
      {
        id: "wheat",
        i18nKey: "comm_wheat",
        defaultName: "Wheat (Optional Substitution)",
        unit: "kg",
        image: "assets/images/commodity-wheat.jpg",
        altKey: "alt_wheat"
      },
      {
        id: "dal",
        i18nKey: "comm_dal",
        defaultName: "Toor Dal",
        unit: "kg",
        image: "assets/images/commodity-dal.jpg",
        altKey: "alt_dal"
      },
      {
        id: "sugar",
        i18nKey: "comm_sugar",
        defaultName: "Sugar",
        unit: "kg",
        image: "assets/images/commodity-sugar.jpg",
        altKey: "alt_sugar"
      },
      {
        id: "oil",
        i18nKey: "comm_oil",
        defaultName: "Fortified Palm Oil",
        unit: "L",
        image: "assets/images/commodity-oil.jpg",
        altKey: "alt_oil"
      }
    ],
    entitlements: {
      PHH: {
        label: "PHH (Priority Household — 4-Member Family)",
        items: {
          rice: { qty: 20, price: 0 },
          wheat: { qty: 0, price: 0, noteKey: "wheat_sub_note" },
          dal: { qty: 1, price: 30 },
          sugar: { qty: 2, price: 50 },
          oil: { qty: 1, price: 25 }
        }
      },
      AAY: {
        label: "AAY (Antyodaya Anna Yojana)",
        items: {
          rice: { qty: 35, price: 0 },
          wheat: { qty: 0, price: 0, noteKey: "wheat_sub_note" },
          dal: { qty: 1, price: 30 },
          sugar: { qty: 2, price: 27 },
          oil: { qty: 1, price: 25 }
        }
      },
      NPHH: {
        label: "NPHH (Non-Priority Household — 2-Member Family)",
        items: {
          rice: { qty: 16, price: 0 },
          wheat: { qty: 0, price: 0, noteKey: "wheat_sub_note" },
          dal: { qty: 1, price: 30 },
          sugar: { qty: 2, price: 50 },
          oil: { qty: 1, price: 25 }
        }
      }
    },
    demos: {
      PHH: {
        name: "K. Meenakshi",
        mobile: "9840112233",
        cardId: "330104120001",
        cardType: "PHH",
        assignedShopId: "FPS-TN-0412"
      },
      AAY: {
        name: "S. Muthukumar",
        mobile: "9443225566",
        cardId: "330104180002",
        cardType: "AAY",
        assignedShopId: "FPS-TN-0418"
      },
      NPHH: {
        name: "R. Kavitha",
        mobile: "9789445577",
        cardId: "330104250003",
        cardType: "NPHH",
        assignedShopId: "FPS-TN-0425"
      }
    }
  },
  LK: {
    code: "LK",
    name: "Sri Lanka (Lanka Sathosa / COOPFED)",
    currencyCode: "LKR",
    currencySymbol: "LKR ",
    hoursLabel: "08:30 AM – 12:30 PM & 03:00 PM – 07:00 PM",
    shops: [
      {
        id: "LK-SATHOSA-02",
        name: "Lanka Sathosa Colombo-02",
        address: "Union Place, Colombo 02",
        initialStock: { white_rice: 1200, red_rice: 980, wheat_flour: 600, red_lentils: 420, white_sugar: 380 }
      },
      {
        id: "LK-SATHOSA-KY",
        name: "Lanka Sathosa Kandy",
        address: "Peradeniya Rd, Kandy 20000",
        initialStock: { white_rice: 950, red_rice: 840, wheat_flour: 510, red_lentils: 350, white_sugar: 310 }
      },
      {
        id: "LK-COOPFED-JF",
        name: "COOPFED Jaffna",
        address: "Hospital Rd, Jaffna 40000",
        initialStock: { white_rice: 870, red_rice: 790, wheat_flour: 430, red_lentils: 300, white_sugar: 270 }
      }
    ],
    commodities: [
      {
        id: "white_rice",
        i18nKey: "comm_lk_white_rice",
        defaultName: "White Raw Rice",
        unit: "kg",
        image: "assets/images/commodity-rice.jpg",
        altKey: "alt_rice"
      },
      {
        id: "red_rice",
        i18nKey: "comm_lk_red_rice",
        defaultName: "Red Raw Rice",
        unit: "kg",
        image: "assets/images/farmers-harvest.jpg",
        altKey: "alt_red_rice"
      },
      {
        id: "wheat_flour",
        i18nKey: "comm_lk_wheat_flour",
        defaultName: "Wheat Flour",
        unit: "kg",
        image: "assets/images/commodity-wheat.jpg",
        altKey: "alt_wheat"
      },
      {
        id: "red_lentils",
        i18nKey: "comm_lk_red_lentils",
        defaultName: "Red Lentils",
        unit: "kg",
        image: "assets/images/commodity-dal.jpg",
        altKey: "alt_dal"
      },
      {
        id: "white_sugar",
        i18nKey: "comm_lk_white_sugar",
        defaultName: "White Sugar",
        unit: "kg",
        image: "assets/images/commodity-sugar.jpg",
        altKey: "alt_sugar"
      }
    ],
    entitlements: {
      PHH: {
        label: "Aswesuma Vulnerable Family (4 Members)",
        items: {
          white_rice: { qty: 10, price: 2100 },
          red_rice: { qty: 10, price: 2050 },
          wheat_flour: { qty: 5, price: 950 },
          red_lentils: { qty: 2, price: 680 },
          white_sugar: { qty: 2, price: 520 }
        }
      },
      AAY: {
        label: "Aswesuma Extremely Poor Tier",
        items: {
          white_rice: { qty: 15, price: 1500 },
          red_rice: { qty: 15, price: 1500 },
          wheat_flour: { qty: 5, price: 650 },
          red_lentils: { qty: 2, price: 450 },
          white_sugar: { qty: 2, price: 380 }
        }
      },
      NPHH: {
        label: "COOPFED Standard Household (2 Members)",
        items: {
          white_rice: { qty: 8, price: 1680 },
          red_rice: { qty: 8, price: 1640 },
          wheat_flour: { qty: 3, price: 570 },
          red_lentils: { qty: 1, price: 340 },
          white_sugar: { qty: 2, price: 520 }
        }
      }
    },
    demos: {
      PHH: {
        name: "N. Perera",
        mobile: "0771234567",
        cardId: "940104120001",
        cardType: "PHH",
        assignedShopId: "LK-SATHOSA-02"
      },
      AAY: {
        name: "K. Bandara",
        mobile: "0712345678",
        cardId: "940104180002",
        cardType: "AAY",
        assignedShopId: "LK-SATHOSA-KY"
      },
      NPHH: {
        name: "S. Sivakumar",
        mobile: "0763456789",
        cardId: "940104250003",
        cardType: "NPHH",
        assignedShopId: "LK-COOPFED-JF"
      }
    }
  }
};

export const SLOT_WINDOWS = [
  { id: "0830-0930", label: "08:30 AM – 09:30 AM", session: "Morning", capacity: 15, preBooked: 6 },
  { id: "0930-1030", label: "09:30 AM – 10:30 AM", session: "Morning", capacity: 15, preBooked: 15 },
  { id: "1030-1130", label: "10:30 AM – 11:30 AM", session: "Morning", capacity: 15, preBooked: 8 },
  { id: "1130-1230", label: "11:30 AM – 12:30 PM", session: "Morning", capacity: 15, preBooked: 4 },
  { id: "1500-1600", label: "03:00 PM – 04:00 PM", session: "Evening", capacity: 15, preBooked: 5 },
  { id: "1600-1700", label: "04:00 PM – 05:00 PM", session: "Evening", capacity: 15, preBooked: 15 },
  { id: "1700-1800", label: "05:00 PM – 06:00 PM", session: "Evening", capacity: 15, preBooked: 7 },
  { id: "1800-1900", label: "06:00 PM – 07:00 PM", session: "Evening", capacity: 15, preBooked: 3 }
];

export function formatLocalDateISO(dateObj) {
  const y = dateObj.getFullYear();
  const m = String(dateObj.getMonth() + 1).padStart(2, "0");
  const d = String(dateObj.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function getShopStatusNow(now = new Date()) {
  const day = now.getDay(); // 0 = Sunday
  if (day === 0) {
    return { isOpen: false, reasonKey: "status_sunday_closed" };
  }
  const mins = now.getHours() * 60 + now.getMinutes();
  const morningOpen = mins >= 8 * 60 + 30 && mins < 12 * 60 + 30;
  const eveningOpen = mins >= 15 * 60 && mins < 19 * 60;
  if (morningOpen || eveningOpen) {
    return { isOpen: true, reasonKey: "status_open_now" };
  }
  return { isOpen: false, reasonKey: "status_break_closed" };
}

/**
 * Deterministic rule mapping a 12-digit Ration Card ID to its legally bound shop.
 */
export function resolveAssignedShopId(cardId, countryCode = "IN") {
  const profile = COUNTRY_PROFILES[countryCode] || COUNTRY_PROFILES.IN;
  const digits = String(cardId || "").replace(/\D/g, "");

  for (const demo of Object.values(profile.demos)) {
    if (demo.cardId === digits) {
      return demo.assignedShopId;
    }
  }

  let sum = 0;
  for (let i = 0; i < digits.length; i += 1) {
    sum += Number(digits[i]);
  }
  const shopIndex = sum % profile.shops.length;
  return profile.shops[shopIndex].id;
}

/**
 * Deterministic rule determining household card tier (PHH, AAY, NPHH) from Card ID.
 */
export function resolveCardType(cardId, countryCode = "IN") {
  const profile = COUNTRY_PROFILES[countryCode] || COUNTRY_PROFILES.IN;
  const digits = String(cardId || "").replace(/\D/g, "");
  for (const demo of Object.values(profile.demos)) {
    if (demo.cardId === digits) {
      return demo.cardType;
    }
  }
  const lastDigit = Number(digits.slice(-1) || 0);
  if (lastDigit % 3 === 2) return "AAY";
  if (lastDigit % 3 === 0) return "NPHH";
  return "PHH";
}

export function validateCitizenCredentials({ name, mobile, cardId }) {
  const errors = [];
  const cleanName = String(name || "").trim();
  const cleanMobile = String(mobile || "").replace(/\D/g, "");
  const cleanCard = String(cardId || "").replace(/\D/g, "");

  if (cleanName.length < 2) {
    errors.push("err_invalid_name");
  }
  if (!/^\d{10}$/.test(cleanMobile)) {
    errors.push("err_invalid_mobile");
  }
  if (!/^\d{12}$/.test(cleanCard)) {
    errors.push("err_invalid_card");
  }

  return {
    valid: errors.length === 0,
    errors,
    cleanName,
    cleanMobile,
    cleanCard
  };
}

export function checkAssignedShopRule(cardId, selectedShopId, countryCode = "IN") {
  const assignedShopId = resolveAssignedShopId(cardId, countryCode);
  return {
    allowed: selectedShopId === assignedShopId,
    assignedShopId
  };
}

export function buildEntitlementSummary(cardType, countryCode = "IN") {
  const profile = COUNTRY_PROFILES[countryCode] || COUNTRY_PROFILES.IN;
  const plan = profile.entitlements[cardType] || profile.entitlements.PHH;
  let totalAmount = 0;

  const lines = profile.commodities.map((comm) => {
    const rule = plan.items[comm.id] || { qty: 0, price: 0 };
    totalAmount += rule.price;
    return {
      ...comm,
      qty: rule.qty,
      price: rule.price,
      noteKey: rule.noteKey || null
    };
  });

  return {
    planLabel: plan.label,
    currencySymbol: profile.currencySymbol,
    totalAmount,
    lines
  };
}

export function evaluateDateRule(dateStr, today = new Date()) {
  const todayStr = formatLocalDateISO(today);
  if (!dateStr) {
    return { allowed: false, reasonKey: "slot_err_no_date" };
  }
  if (dateStr < todayStr) {
    return { allowed: false, reasonKey: "slot_err_past_date" };
  }
  const [y, m, d] = dateStr.split("-").map(Number);
  const picked = new Date(y, m - 1, d);
  if (picked.getDay() === 0) {
    return { allowed: false, reasonKey: "slot_err_holiday" };
  }
  return { allowed: true, reasonKey: null };
}

export function buildDateOptions(today = new Date()) {
  const list = [];
  for (let offset = -1; offset <= 4; offset += 1) {
    const dt = new Date(today.getFullYear(), today.getMonth(), today.getDate() + offset);
    const iso = formatLocalDateISO(dt);
    const rule = evaluateDateRule(iso, today);
    list.push({
      iso,
      isPast: offset < 0,
      isSunday: dt.getDay() === 0,
      allowed: rule.allowed,
      reasonKey: rule.reasonKey,
      display: dt.toLocaleDateString("en-IN", {
        weekday: "short",
        day: "2-digit",
        month: "short",
        year: "numeric"
      })
    });
  }
  return list;
}
