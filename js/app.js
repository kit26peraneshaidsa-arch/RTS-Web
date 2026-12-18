import { LANGUAGES, getLanguageMeta, translate } from "./i18n.js";
import {
  COUNTRY_PROFILES,
  formatLocalDateISO,
  getShopStatusNow,
  buildEntitlementSummary,
  evaluateDateRule,
  buildDateOptions
} from "./rules-engine.js";
import { renderCode128Barcode, downloadBarcodePng } from "./barcode-engine.js";

const PREFS_STORAGE_KEY = "rsts_citizen_prefs_v1";

function loadPrefs() {
  const defaults = {
    country: "IN",
    lang: "en",
    fontScale: "md",
    highContrast: false,
    tickerPaused: false
  };
  try {
    const raw = localStorage.getItem(PREFS_STORAGE_KEY);
    return raw ? { ...defaults, ...JSON.parse(raw) } : defaults;
  } catch {
    return defaults;
  }
}

let prefs = loadPrefs();
let authMode = "register"; // "register" | "returning"
let activeCitizen = null;
let activeShop = null;
let activeEntitlements = null;
let pendingAuth = { cardId: "", phone: "" };
let shopsList = [];
let selectedDateISO = formatLocalDateISO(new Date());
if (!evaluateDateRule(selectedDateISO).allowed) {
  const next = new Date();
  next.setDate(next.getDate() + 1);
  selectedDateISO = formatLocalDateISO(next);
}
let selectedSlotId = null;
let activeTicket = null;
let lockoutTimerId = null;

function savePrefs() {
  localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(prefs));
}

function t(key, vars = {}) {
  return translate(prefs.lang, key, vars);
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options
  });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

function showToast(message) {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const item = document.createElement("div");
  item.className = "toast-item";
  item.setAttribute("role", "status");
  item.textContent = message;
  container.appendChild(item);
  window.setTimeout(() => item.remove(), 4500);
}

function applyPreferencesToDocument() {
  const langMeta = getLanguageMeta(prefs.lang);
  document.documentElement.lang = langMeta.code;
  document.documentElement.dir = langMeta.dir;
  document.documentElement.setAttribute("data-font-scale", prefs.fontScale);
  document.documentElement.toggleAttribute("data-contrast", false);
  if (prefs.highContrast) {
    document.documentElement.setAttribute("data-contrast", "high");
  } else {
    document.documentElement.removeAttribute("data-contrast");
  }

  document.getElementById("btn-high-contrast")?.setAttribute("aria-pressed", String(prefs.highContrast));

  const tickerBar = document.getElementById("ticker-bar");
  const tickerToggle = document.getElementById("btn-ticker-toggle");
  if (tickerBar && tickerToggle) {
    tickerBar.classList.toggle("is-paused", prefs.tickerPaused);
    tickerToggle.setAttribute("aria-pressed", String(prefs.tickerPaused));
    tickerToggle.textContent = prefs.tickerPaused ? t("ticker_play") : t("ticker_pause");
  }

  const langSelect = document.getElementById("select-language");
  if (langSelect) langSelect.value = prefs.lang;
  const countrySelect = document.getElementById("select-country");
  if (countrySelect) countrySelect.value = prefs.country;
}

function applyTranslations() {
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) el.textContent = t(key);
  });
}

function renderShopStatusBadges() {
  const status = getShopStatusNow();
  const text = t(status.reasonKey);
  document.querySelectorAll("[data-shop-status-badge]").forEach((badge) => {
    badge.className = `status-badge ${status.isOpen ? "open" : "closed"}`;
    badge.innerHTML = `<span class="status-dot" aria-hidden="true"></span><span>${text}</span>`;
  });

  const profile = COUNTRY_PROFILES[prefs.country];
  const hoursEl = document.getElementById("hero-hours-value");
  if (hoursEl) hoursEl.textContent = profile.hoursLabel;
  const regionEl = document.getElementById("active-region-label");
  if (regionEl) regionEl.textContent = profile.name;
}

function setActiveTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.setAttribute("aria-selected", String(btn.getAttribute("data-tab") === tabName));
  });
  document.querySelectorAll(".view-panel").forEach((panel) => {
    panel.hidden = panel.id !== `view-${tabName}`;
  });
  if (tabName === "citizen") {
    syncCitizenUI();
  } else if (tabName === "impact") {
    const btn = document.getElementById("btn-impact-toggle-country");
    if (btn) btn.textContent = prefs.country === "IN" ? t("btn_toggle_lk") : t("btn_toggle_in");
  }
}

function setCitizenStepPill(stepNum) {
  document.querySelectorAll("[data-step-pill]").forEach((pill) => {
    const num = Number(pill.getAttribute("data-step-pill"));
    pill.classList.toggle("is-active", num === stepNum);
    pill.classList.toggle("is-done", num < stepNum);
  });
  document.getElementById("step-login-card").hidden = stepNum !== 1;
  document.getElementById("step-otp-card").hidden = stepNum !== 2;
  document.getElementById("step-booking-wrap").hidden = stepNum !== 3;
}

function setAuthMode(mode) {
  authMode = mode;
  const isReg = mode === "register";
  document.getElementById("btn-mode-register").className = isReg ? "btn btn-primary btn-sm" : "btn btn-outline btn-sm";
  document.getElementById("btn-mode-returning").className = !isReg ? "btn btn-primary btn-sm" : "btn btn-outline btn-sm";
  document.getElementById("btn-mode-register").setAttribute("aria-pressed", String(isReg));
  document.getElementById("btn-mode-returning").setAttribute("aria-pressed", String(!isReg));

  document.getElementById("wrap-reg-name").hidden = !isReg;
  document.getElementById("wrap-reg-type").hidden = !isReg;
  document.getElementById("wrap-reg-shop").hidden = !isReg;
  document.getElementById("btn-submit-step1").textContent = isReg
    ? "Register & Send Real SMS OTP"
    : "Send Real SMS OTP";
}

async function loadShopsDropdown() {
  const { ok, data } = await apiJson(`/api/shops?country=${encodeURIComponent(prefs.country)}`);
  if (!ok) return;
  shopsList = data.shops || [];
  const regSelect = document.getElementById("citizen-reg-shop");
  if (regSelect) {
    regSelect.innerHTML = "";
    for (const s of shopsList) {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = s.name;
      regSelect.appendChild(opt);
    }
  }
}

async function checkExistingSession() {
  const { ok, data } = await apiJson("/api/auth/me");
  if (ok && data.authenticated) {
    activeCitizen = data.citizen;
    activeShop = data.shop;
    activeEntitlements = data.entitlements;
    document.getElementById("btn-citizen-logout").hidden = false;
    return true;
  }
  activeCitizen = null;
  activeShop = null;
  activeEntitlements = null;
  document.getElementById("btn-citizen-logout").hidden = true;
  return false;
}

async function syncCitizenUI() {
  if (activeCitizen) {
    setCitizenStepPill(3);
    await renderStep3Data();
    return;
  }
  setCitizenStepPill(1);
  await loadShopsDropdown();
}

async function handleStep1Submit(event) {
  event.preventDefault();
  const errEl = document.getElementById("login-error-banner");
  errEl.hidden = true;

  const fullName = document.getElementById("citizen-name").value.trim();
  const phone = document.getElementById("citizen-mobile").value.trim();
  const cardId = document.getElementById("citizen-card").value.replace(/\D/g, "");
  const cardType = document.getElementById("citizen-card-type").value;
  const assignedShopId = document.getElementById("citizen-reg-shop").value;

  if (authMode === "register") {
    const reg = await apiJson("/api/citizens/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: fullName,
        phone,
        ration_card_id: cardId,
        card_type: cardType,
        assigned_shop_id: assignedShopId,
        country_mode: prefs.country
      })
    });
    if (!reg.ok) {
      errEl.textContent = reg.data.error || "Registration failed.";
      errEl.hidden = false;
      return;
    }
  }

  const otpReq = await apiJson("/api/auth/request-otp", {
    method: "POST",
    body: JSON.stringify({
      ration_card_id: cardId,
      phone,
      country_mode: prefs.country
    })
  });

  if (!otpReq.ok) {
    errEl.textContent = otpReq.data.error || "Unable to send SMS OTP.";
    errEl.hidden = false;
    return;
  }

  pendingAuth = { cardId, phone };
  document.getElementById("otp-phone-target").textContent = `Mobile: ${otpReq.data.phone_masked || phone}`;
  document.getElementById("otp-attempts-count").textContent = "0/5";
  document.getElementById("otp-lockout-banner").hidden = true;
  document.getElementById("otp-error-banner").hidden = true;
  setCitizenStepPill(2);
  showToast("Real SMS OTP dispatched.");
}

function startLockoutCountdown(seconds) {
  if (lockoutTimerId) window.clearInterval(lockoutTimerId);
  let remaining = Number(seconds) || 60;
  const lockEl = document.getElementById("otp-lockout-banner");
  const inputEl = document.getElementById("input-login-otp");
  const btnVerify = document.getElementById("btn-verify-otp");
  const btnResend = document.getElementById("btn-resend-otp");

  const renderTick = () => {
    if (remaining <= 0) {
      window.clearInterval(lockoutTimerId);
      lockoutTimerId = null;
      lockEl.hidden = true;
      inputEl.disabled = false;
      btnVerify.disabled = false;
      btnResend.disabled = false;
      return;
    }
    lockEl.hidden = false;
    lockEl.textContent = t("otp_lockout_banner", { sec: remaining });
    inputEl.disabled = true;
    btnVerify.disabled = true;
    btnResend.disabled = true;
    remaining -= 1;
  };

  renderTick();
  lockoutTimerId = window.setInterval(renderTick, 1000);
}

async function handleOtpVerifySubmit(event) {
  event.preventDefault();
  const errEl = document.getElementById("otp-error-banner");
  errEl.hidden = true;

  const otp = document.getElementById("input-login-otp").value.trim();
  const res = await apiJson("/api/auth/verify-otp", {
    method: "POST",
    body: JSON.stringify({
      ration_card_id: pendingAuth.cardId,
      phone: pendingAuth.phone,
      otp,
      country_mode: prefs.country
    })
  });

  if (res.status === 429) {
    document.getElementById("otp-attempts-count").textContent = `${res.data.attempts || 5}/5`;
    startLockoutCountdown(res.data.retryAfterSeconds || 60);
    return;
  }

  if (!res.ok) {
    if (typeof res.data.attempts === "number") {
      document.getElementById("otp-attempts-count").textContent = `${res.data.attempts}/5`;
    }
    errEl.textContent = res.data.error || t("otp_err_wrong");
    errEl.hidden = false;
    return;
  }

  document.getElementById("input-login-otp").value = "";
  await checkExistingSession();
  setCitizenStepPill(3);
  await renderStep3Data();
  showToast(t("otp_verified_ok"));
}

async function renderStep3Data() {
  if (!activeCitizen || !activeShop) return;

  document.getElementById("step3-citizen-summary").textContent =
    `${activeCitizen.full_name} • ${activeCitizen.ration_card_id} (${activeCitizen.card_type})`;

  // Populate Shop dropdown (locked to assigned shop)
  const { data: shopsResp } = await apiJson(`/api/shops?country=${encodeURIComponent(activeShop.country_mode)}`);
  const list = shopsResp.shops || [];
  const shopSelect = document.getElementById("select-assigned-shop");
  shopSelect.innerHTML = "";
  for (const s of list) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = s.id === activeCitizen.assigned_shop_id ? `${s.name} [Assigned]` : `${s.name} [Other Shop — Restricted]`;
    shopSelect.appendChild(opt);
  }
  shopSelect.value = activeCitizen.assigned_shop_id;
  document.getElementById("shop-rule-warning").hidden = true;

  await refreshLiveShopAndSlots();
  await renderCitizenHistory();
}

async function refreshLiveShopAndSlots() {
  if (!activeCitizen) return;

  // Date selector options
  const dateSelect = document.getElementById("select-pickup-date");
  const dateOptions = buildDateOptions(new Date());
  dateSelect.innerHTML = "";
  for (const d of dateOptions) {
    const opt = document.createElement("option");
    opt.value = d.iso;
    let suffix = "";
    if (d.isPast) suffix = " — Past Date (Blocked)";
    else if (d.isSunday) suffix = " — Sunday Holiday (Closed)";
    opt.textContent = `${d.display}${suffix}`;
    if (!d.allowed) opt.disabled = true;
    dateSelect.appendChild(opt);
  }
  dateSelect.value = selectedDateISO;

  const { ok, data } = await apiJson(
    `/api/shop/live?shop_id=${encodeURIComponent(activeCitizen.assigned_shop_id)}&date=${encodeURIComponent(selectedDateISO)}`
  );
  if (!ok) return;

  // Render live SQLite stock + fixed statutory entitlements
  const summary = buildEntitlementSummary(activeCitizen.card_type, data.shop.country_mode);
  const stockMap = {};
  for (const s of data.stock || []) {
    stockMap[s.commodity_key] = s.quantity_available;
  }

  document.getElementById("entitlement-plan-label").textContent = summary.planLabel;
  document.getElementById("entitlement-total-value").textContent = `${summary.currencySymbol}${summary.totalAmount}`;

  const grid = document.getElementById("commodity-stock-grid");
  grid.innerHTML = "";
  for (const item of summary.lines) {
    const remaining = Number(stockMap[item.id] ?? 0);
    let stockClass = "ok";
    let stockLabel = t("status_in_stock");
    if (remaining <= 0) {
      stockClass = "out";
      stockLabel = t("status_out_stock");
    } else if (remaining < 30) {
      stockClass = "low";
      stockLabel = t("status_low_stock");
    }

    const card = document.createElement("article");
    card.className = "commodity-card";
    card.innerHTML = `
      <img src="${item.image}" alt="${t(item.i18nKey)}" loading="lazy" />
      <div class="commodity-body">
        <h4 class="commodity-name">${t(item.i18nKey)}</h4>
        <span class="stock-pill ${stockClass}">${stockLabel}</span>
        <div class="entitlement-line">${t("remaining_label")}: <strong>${remaining} ${item.unit}</strong></div>
        <div class="entitlement-line">${t("your_quota_label")}: <strong>${item.qty} ${item.unit}</strong></div>
        ${item.noteKey ? `<div class="field-hint">${t(item.noteKey)}</div>` : ""}
        <div class="price-tag">${item.price === 0 ? `${summary.currencySymbol}0 (Free)` : `${summary.currencySymbol}${item.price}`}</div>
      </div>
    `;
    grid.appendChild(card);
  }

  // Render live slots from SQLite
  const dateErr = document.getElementById("slot-date-error");
  const slotGrid = document.getElementById("slot-picker-grid");
  const confirmBtn = document.getElementById("btn-confirm-booking");
  slotGrid.innerHTML = "";

  if (!data.date_allowed) {
    dateErr.textContent = data.date_reason || t("slot_err_past_date");
    dateErr.hidden = false;
    confirmBtn.disabled = true;
    return;
  }
  dateErr.hidden = true;

  for (const slot of data.slots || []) {
    const isFull = slot.is_full || !slot.available;
    const isSelected = !isFull && selectedSlotId === slot.id;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "slot-btn";
    btn.disabled = isFull;
    btn.setAttribute("aria-pressed", String(isSelected));
    btn.innerHTML = `
      <span class="slot-time">${slot.label}</span>
      <span class="slot-cap">${slot.is_full ? t("slot_full_badge") : t("slot_avail_badge", { left: slot.remaining })}</span>
    `;
    btn.addEventListener("click", () => {
      selectedSlotId = slot.id;
      slotGrid.querySelectorAll(".slot-btn").forEach((b) => b.setAttribute("aria-pressed", "false"));
      btn.setAttribute("aria-pressed", "true");
      confirmBtn.disabled = false;
    });
    slotGrid.appendChild(btn);
  }
  confirmBtn.disabled = !selectedSlotId;
}

async function handleConfirmBooking() {
  if (!activeCitizen || !selectedSlotId) return;
  const errEl = document.getElementById("slot-booking-error");
  errEl.hidden = true;

  const chosenShop = document.getElementById("select-assigned-shop").value;
  const res = await apiJson("/api/bookings", {
    method: "POST",
    body: JSON.stringify({
      shop_id: chosenShop,
      slot_date: selectedDateISO,
      slot_time: selectedSlotId
    })
  });

  if (!res.ok) {
    errEl.textContent = res.data.error || "Booking failed.";
    errEl.hidden = false;
    return;
  }

  activeTicket = res.data.booking;
  selectedSlotId = null;

  const card = document.getElementById("ticket-output-card");
  card.hidden = false;
  document.getElementById("ticket-id-value").textContent = activeTicket.ticket_id;
  document.getElementById("ticket-citizen-meta").textContent =
    `${activeTicket.citizen_name} (${activeTicket.ration_card_id} • ${activeTicket.card_type})`;
  document.getElementById("ticket-shop-meta").textContent =
    `${activeTicket.shop_name} | ${activeTicket.slot_date} | ${activeTicket.slot_label}`;
  document.getElementById("ticket-total-meta").textContent =
    `${activeTicket.currency_symbol}${activeTicket.total_amount}`;

  const smsNoteEl = document.getElementById("ticket-sms-note");
  smsNoteEl.className = `alert-banner ${res.data.pickup_otp_sms_sent ? "success" : "warning"}`;
  smsNoteEl.textContent = res.data.sms_note || "Pickup OTP dispatched via SMS.";

  renderCode128Barcode(document.getElementById("ticket-barcode-canvas"), activeTicket.ticket_id);
  await refreshLiveShopAndSlots();
  await renderCitizenHistory();
  showToast(`Slot booked: ${activeTicket.ticket_id}`);
}

async function renderCitizenHistory() {
  const tbody = document.getElementById("citizen-history-tbody");
  if (!tbody) return;
  const { ok, data } = await apiJson("/api/bookings/my");
  if (!ok) return;

  tbody.innerHTML = "";
  const list = data.bookings || [];
  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6">No slot bookings found for this Ration Card yet.</td></tr>`;
    return;
  }

  for (const b of list) {
    const tr = document.createElement("tr");
    const badgeClass = b.status === "HANDED_OVER" ? "open" : "warn";
    tr.innerHTML = `
      <td><code>${b.ticket_id}</code></td>
      <td>${b.shop_name}</td>
      <td>${b.slot_date}<br><small>${b.slot_time}</small></td>
      <td><span class="status-badge ${badgeClass}">${b.status}</span></td>
      <td><code>${b.upi_ref || "Pending"}</code></td>
      <td class="num"><strong>${b.currency} ${b.total_amount}</strong></td>
    `;
    tbody.appendChild(tr);
  }
}

function openPolicyModal(modalKey) {
  const backdrop = document.getElementById("policy-modal-backdrop");
  const titleEl = document.getElementById("policy-modal-title");
  const bodyEl = document.getElementById("policy-modal-body");
  if (!backdrop || !titleEl || !bodyEl) return;

  const contentMap = {
    screen_reader: {
      title: t("link_screen_reader"),
      html: `<p>GIGW 3.0 &amp; WCAG 2.1 AA compliant: semantic landmarks, Skip to Main Content link, 3px amber focus rings, ARIA live regions, and tested NVDA/JAWS/TalkBack navigation.</p>`
    },
    sitemap: {
      title: t("link_sitemap"),
      html: `<ul><li>Home &amp; Overview</li><li>Citizen Portal (Card Registration, Real SMS OTP, SQLite Live Stock, Code 128B Ticket &amp; History)</li><li><a href="staff.html">Official Staff Portal (RBAC Authenticated FPS Officers Only)</a></li><li>Impact, Testing &amp; Global Scale</li></ul>`
    },
    accessibility: {
      title: t("link_accessibility"),
      html: `<p>Supports A-/A/A+ text scaling (16px min), High Contrast mode, 13 Indian languages including Urdu RTL, pausable ticker, reduced motion, and A4 print stylesheet.</p>`
    },
    privacy: {
      title: t("link_privacy"),
      html: `<p>Citizen records, hashed OTPs, and booking ledgers are stored securely in SQLite with HttpOnly SameSite=Strict session cookies and strict shop isolation.</p>`
    },
    terms: {
      title: t("link_terms"),
      html: `<p>Ration allocations are deterministic per card tier (PHH/AAY/NPHH). Each Ration Card is bound to its assigned Fair Price Shop.</p>`
    },
    photo_credits: {
      title: t("link_photo_credits"),
      html: `<ul><li>State Emblem of India, Fair Price Shop Hullathy, FCI Godown Bamanheri, Pongal Pai Contents, Rice/Wheat/Dal/Sugar/Oil, Mobile Scan, BHIM UPI Stand, Chengalpattu Distribution, Sri Lanka Paddy Field &amp; Harvest — Wikimedia Commons.</li></ul>`
    }
  };
  const entry = contentMap[modalKey] || contentMap.accessibility;
  titleEl.textContent = entry.title;
  bodyEl.innerHTML = entry.html;
  backdrop.hidden = false;
  document.getElementById("btn-close-modal")?.focus();
}

function populateLanguageSelect() {
  const select = document.getElementById("select-language");
  if (!select) return;
  select.innerHTML = "";
  for (const lang of LANGUAGES) {
    const opt = document.createElement("option");
    opt.value = lang.code;
    opt.textContent = lang.nativeName;
    select.appendChild(opt);
  }
}

function initListeners() {
  document.querySelectorAll("[data-font-scale-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      prefs.fontScale = btn.getAttribute("data-font-scale-btn");
      savePrefs();
      applyPreferencesToDocument();
    });
  });

  document.getElementById("btn-high-contrast")?.addEventListener("click", () => {
    prefs.highContrast = !prefs.highContrast;
    savePrefs();
    applyPreferencesToDocument();
  });

  document.getElementById("select-country")?.addEventListener("change", async (e) => {
    prefs.country = e.target.value === "LK" ? "LK" : "IN";
    savePrefs();
    applyPreferencesToDocument();
    renderShopStatusBadges();
    await loadShopsDropdown();
  });

  document.getElementById("select-language")?.addEventListener("change", (e) => {
    prefs.lang = e.target.value;
    savePrefs();
    applyPreferencesToDocument();
    applyTranslations();
    renderShopStatusBadges();
  });

  document.getElementById("btn-ticker-toggle")?.addEventListener("click", () => {
    prefs.tickerPaused = !prefs.tickerPaused;
    savePrefs();
    applyPreferencesToDocument();
  });

  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => setActiveTab(btn.getAttribute("data-tab")));
  });

  document.getElementById("btn-home-history")?.addEventListener("click", () => setActiveTab("citizen"));
  document.getElementById("btn-mode-register")?.addEventListener("click", () => setAuthMode("register"));
  document.getElementById("btn-mode-returning")?.addEventListener("click", () => setAuthMode("returning"));

  document.getElementById("form-citizen-login")?.addEventListener("submit", handleStep1Submit);
  document.getElementById("form-otp-verify")?.addEventListener("submit", handleOtpVerifySubmit);
  document.getElementById("btn-resend-otp")?.addEventListener("click", async () => {
    const res = await apiJson("/api/auth/request-otp", {
      method: "POST",
      body: JSON.stringify({
        ration_card_id: pendingAuth.cardId,
        phone: pendingAuth.phone,
        country_mode: prefs.country
      })
    });
    if (res.status === 429) {
      startLockoutCountdown(res.data.retryAfterSeconds || 60);
    } else if (res.ok) {
      showToast("New SMS OTP sent.");
    } else {
      const err = document.getElementById("otp-error-banner");
      err.textContent = res.data.error || "Unable to resend OTP.";
      err.hidden = false;
    }
  });
  document.getElementById("btn-back-to-login")?.addEventListener("click", () => setCitizenStepPill(1));

  document.getElementById("btn-citizen-logout")?.addEventListener("click", async () => {
    await apiJson("/api/auth/logout", { method: "POST", body: JSON.stringify({}) });
    activeCitizen = null;
    activeShop = null;
    document.getElementById("btn-citizen-logout").hidden = true;
    document.getElementById("ticket-output-card").hidden = true;
    await syncCitizenUI();
  });

  document.getElementById("select-assigned-shop")?.addEventListener("change", (e) => {
    if (!activeCitizen) return;
    const banner = document.getElementById("shop-rule-warning");
    if (e.target.value !== activeCitizen.assigned_shop_id) {
      banner.textContent = t("shop_rule_violation", {
        card: activeCitizen.ration_card_id,
        shop: activeShop?.name || activeCitizen.assigned_shop_id
      });
      banner.hidden = false;
      e.target.value = activeCitizen.assigned_shop_id;
    } else {
      banner.hidden = true;
    }
  });

  document.getElementById("select-pickup-date")?.addEventListener("change", async (e) => {
    selectedDateISO = e.target.value;
    selectedSlotId = null;
    await refreshLiveShopAndSlots();
  });

  document.getElementById("btn-confirm-booking")?.addEventListener("click", handleConfirmBooking);
  document.getElementById("btn-print-ticket")?.addEventListener("click", () => {
    document.body.setAttribute("data-print-target", "ticket");
    window.print();
  });
  document.getElementById("btn-download-png")?.addEventListener("click", () => {
    downloadBarcodePng(document.getElementById("ticket-barcode-canvas"), activeTicket?.ticket_id || "ticket");
  });

  document.getElementById("btn-impact-toggle-country")?.addEventListener("click", async () => {
    prefs.country = prefs.country === "IN" ? "LK" : "IN";
    savePrefs();
    applyPreferencesToDocument();
    renderShopStatusBadges();
    await loadShopsDropdown();
    const btn = document.getElementById("btn-impact-toggle-country");
    if (btn) btn.textContent = prefs.country === "IN" ? t("btn_toggle_lk") : t("btn_toggle_in");
  });

  document.querySelectorAll("[data-open-modal]").forEach((btn) => {
    btn.addEventListener("click", () => openPolicyModal(btn.getAttribute("data-open-modal")));
  });
  document.getElementById("btn-close-modal")?.addEventListener("click", () => {
    document.getElementById("policy-modal-backdrop").hidden = true;
  });
  document.getElementById("policy-modal-backdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "policy-modal-backdrop") e.target.hidden = true;
  });
}

async function bootstrap() {
  populateLanguageSelect();
  applyPreferencesToDocument();
  applyTranslations();
  renderShopStatusBadges();

  const lastUpdated = document.getElementById("footer-last-updated-date");
  if (lastUpdated) {
    lastUpdated.textContent = new Date().toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric"
    });
  }

  initListeners();
  setAuthMode("register");
  await loadShopsDropdown();
  const hasSess = await checkExistingSession();
  setActiveTab(hasSess ? "citizen" : "home");
}

document.addEventListener("DOMContentLoaded", bootstrap);
