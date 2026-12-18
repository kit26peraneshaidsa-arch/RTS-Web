import { isBarcodeDetectorAvailable, StaffScannerController } from "./barcode-engine.js";

let currentStaff = null;
let currentShop = null;
let loadedTicket = null;
const scannerCtrl = new StaffScannerController();

async function apiJson(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options
  });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

function showToast(msg) {
  const c = document.getElementById("toast-container");
  if (!c) return;
  const el = document.createElement("div");
  el.className = "toast-item";
  el.textContent = msg;
  c.appendChild(el);
  window.setTimeout(() => el.remove(), 4500);
}

async function checkStaffSession() {
  const { ok, data } = await apiJson("/api/staff/me");
  if (ok && data.authenticated) {
    currentStaff = data.staff;
    currentShop = data.shop;
    showDashboard();
    return true;
  }
  currentStaff = null;
  currentShop = null;
  showLoginGate();
  return false;
}

function showLoginGate() {
  scannerCtrl.stop();
  document.getElementById("staff-login-section").hidden = false;
  document.getElementById("staff-dashboard-section").hidden = true;
  document.getElementById("staff-header-meta").hidden = true;
}

async function showDashboard() {
  document.getElementById("staff-login-section").hidden = true;
  document.getElementById("staff-dashboard-section").hidden = false;
  document.getElementById("staff-header-meta").hidden = false;

  document.getElementById("staff-officer-badge").textContent =
    `${currentStaff.staff_id} • ${currentStaff.assigned_shop_id}`;
  document.getElementById("staff-shop-banner").textContent =
    `Authenticated: ${currentStaff.full_name} (${currentStaff.role}) — Authorized strictly for ${currentShop.name}`;

  const detEl = document.getElementById("detector-status-banner");
  const supported = isBarcodeDetectorAvailable();
  detEl.className = `alert-banner ${supported ? "success" : "warning"}`;
  detEl.textContent = supported
    ? "Native BarcodeDetector API active — rear camera barcode scanning ready."
    : "Desktop browser fallback active — upload Ticket PNG or enter Ticket ID manually.";

  await refreshBookings();
  await refreshStock();
}

async function refreshBookings() {
  const { ok, data } = await apiJson("/api/staff/bookings");
  const tbody = document.getElementById("staff-bookings-tbody");
  if (!ok || !tbody) return;

  tbody.innerHTML = "";
  const rows = data.bookings || [];
  if (rows.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7">No bookings scheduled for ${currentStaff.assigned_shop_id} yet.</td></tr>`;
    return;
  }

  for (const b of rows) {
    const tr = document.createElement("tr");
    const cls = b.status === "HANDED_OVER" ? "open" : "warn";
    tr.innerHTML = `
      <td><code>${b.ticket_id}</code></td>
      <td>${b.citizen_name}<br><small>${b.ration_card_masked} (${b.card_type})</small></td>
      <td>${b.slot_date}<br><small>${b.slot_time}</small></td>
      <td><span class="status-badge ${cls}">${b.status}</span></td>
      <td><code>${b.upi_ref || "—"}</code></td>
      <td class="num"><strong>${b.currency} ${b.total_amount}</strong></td>
      <td><button type="button" class="btn btn-outline btn-sm" data-load-ticket="${b.ticket_id}">Inspect</button></td>
    `;
    tbody.appendChild(tr);
  }

  tbody.querySelectorAll("[data-load-ticket]").forEach((btn) => {
    btn.addEventListener("click", () => fetchAndDisplayTicket(btn.getAttribute("data-load-ticket")));
  });
}

async function fetchAndDisplayTicket(ticketId) {
  const clean = String(ticketId || "").trim().toUpperCase();
  const scanErr = document.getElementById("staff-scan-error");
  scanErr.hidden = true;
  if (!clean) return;

  const { ok, data } = await apiJson(`/api/staff/ticket/${encodeURIComponent(clean)}`);
  if (!ok) {
    scanErr.textContent = data.error || "Unable to load ticket.";
    scanErr.hidden = false;
    return;
  }

  loadedTicket = data.ticket;
  document.getElementById("staff-no-ticket-msg").hidden = true;
  document.getElementById("staff-ticket-details").hidden = false;
  document.getElementById("staff-handover-error").hidden = true;
  document.getElementById("staff-handover-success").hidden = true;

  document.getElementById("staff-ticket-summary").textContent =
    `${loadedTicket.ticket_id} • ${loadedTicket.citizen_name} (${loadedTicket.ration_card_masked} / ${loadedTicket.card_type}) • ${loadedTicket.slot_date} ${loadedTicket.slot_time} • Status: ${loadedTicket.status}`;

  const listEl = document.getElementById("staff-commodity-list");
  listEl.innerHTML = "";
  for (const item of loadedTicket.items || []) {
    if (item.qty <= 0) continue;
    const li = document.createElement("li");
    li.textContent = `${item.name}: ${item.qty} ${item.unit} (${loadedTicket.currency} ${item.price})`;
    listEl.appendChild(li);
  }

  document.getElementById("staff-shop-upi").textContent = loadedTicket.upi_id;
  document.getElementById("staff-payable-amount").textContent = `${loadedTicket.currency} ${loadedTicket.total_amount}`;
  document.getElementById("staff-upi-link").href = loadedTicket.upi_uri;

  const utrWrap = document.getElementById("wrap-upi-utr");
  const utrInput = document.getElementById("staff-upi-utr");
  if (Number(loadedTicket.total_amount) === 0) {
    utrWrap.hidden = true;
    utrInput.value = "";
  } else {
    utrWrap.hidden = false;
  }

  const alreadyDone = loadedTicket.status !== "BOOKED";
  document.getElementById("btn-finalize-handover").disabled = alreadyDone;
  showToast(`Loaded ticket ${loadedTicket.ticket_id}`);
}

async function handleVerifyHandover(event) {
  event.preventDefault();
  if (!loadedTicket) return;
  const errEl = document.getElementById("staff-handover-error");
  const okEl = document.getElementById("staff-handover-success");
  errEl.hidden = true;
  okEl.hidden = true;

  const pickupOtp = document.getElementById("staff-pickup-otp").value.trim();
  const upiRef = document.getElementById("staff-upi-utr").value.trim();

  const res = await apiJson("/api/staff/verify-handover", {
    method: "POST",
    body: JSON.stringify({
      ticket_id: loadedTicket.ticket_id,
      pickup_otp: pickupOtp,
      upi_ref: upiRef
    })
  });

  if (!res.ok) {
    errEl.textContent = res.data.error || "Verification failed.";
    errEl.hidden = false;
    return;
  }

  okEl.textContent = `Handover confirmed! UPI Ref: ${res.data.upi_ref}`;
  okEl.hidden = false;
  document.getElementById("btn-finalize-handover").disabled = true;

  const rc = document.getElementById("staff-receipt-card");
  rc.hidden = false;
  document.getElementById("staff-receipt-text").textContent =
    `Ticket: ${res.data.ticket_id} | Shop: ${currentShop.name} | Paid: ${res.data.currency} ${res.data.total_amount} | UTR: ${res.data.upi_ref} | Time: ${res.data.handed_over_at}`;

  await refreshBookings();
  await refreshStock();
  showToast(`Handover completed for ${res.data.ticket_id}`);
}

async function refreshStock() {
  const { ok, data } = await apiJson("/api/staff/stock");
  if (!ok) return;

  currentShop = data.shop;
  document.getElementById("chk-shop-open").checked = Boolean(data.shop.is_open);

  const tbody = document.getElementById("staff-stock-tbody");
  tbody.innerHTML = "";
  for (const row of data.stock || []) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${row.name}</strong></td>
      <td>${row.unit}</td>
      <td><small>${row.updated_at}</small></td>
      <td class="num">
        <input type="number" min="0" class="form-input" style="max-width:120px; display:inline-block; text-align:right;"
          data-stock-key="${row.commodity_key}" value="${row.quantity_available}" />
      </td>
    `;
    tbody.appendChild(tr);
  }
}

async function handleStockSave(event) {
  event.preventDefault();
  const isOpen = document.getElementById("chk-shop-open").checked;
  const updates = [];
  document.querySelectorAll("[data-stock-key]").forEach((inp) => {
    updates.push({
      commodity_key: inp.getAttribute("data-stock-key"),
      quantity_available: Number(inp.value)
    });
  });

  const { ok, data } = await apiJson("/api/staff/stock", {
    method: "POST",
    body: JSON.stringify({ is_open: isOpen, updates })
  });
  if (ok) {
    showToast("SQLite shop stock and status updated.");
    await refreshStock();
  } else {
    showToast(data.error || "Failed to update stock.");
  }
}

function initListeners() {
  document.getElementById("btn-staff-high-contrast")?.addEventListener("click", (e) => {
    const isHigh = document.documentElement.getAttribute("data-contrast") === "high";
    if (isHigh) {
      document.documentElement.removeAttribute("data-contrast");
      e.target.setAttribute("aria-pressed", "false");
    } else {
      document.documentElement.setAttribute("data-contrast", "high");
      e.target.setAttribute("aria-pressed", "true");
    }
  });

  document.getElementById("form-staff-login")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("staff-login-error");
    errEl.hidden = true;
    const staffId = document.getElementById("input-staff-id").value.trim();
    const password = document.getElementById("input-staff-password").value;

    const { ok, data } = await apiJson("/api/staff/login", {
      method: "POST",
      body: JSON.stringify({ staff_id: staffId, password })
    });
    if (!ok) {
      errEl.textContent = data.error || "Authentication failed.";
      errEl.hidden = false;
      return;
    }
    document.getElementById("input-staff-password").value = "";
    await checkStaffSession();
  });

  document.getElementById("btn-staff-logout")?.addEventListener("click", async () => {
    await apiJson("/api/staff/logout", { method: "POST", body: JSON.stringify({}) });
    loadedTicket = null;
    showLoginGate();
  });

  document.getElementById("btn-refresh-bookings")?.addEventListener("click", refreshBookings);

  document.getElementById("btn-start-cam")?.addEventListener("click", async () => {
    const videoEl = document.getElementById("staff-scanner-video");
    const posterEl = document.getElementById("staff-scanner-poster");
    await scannerCtrl.startCamera(
      videoEl,
      (val) => {
        videoEl.hidden = true;
        posterEl.hidden = false;
        fetchAndDisplayTicket(val);
      },
      (status) => {
        if (status === "scanning") {
          videoEl.hidden = false;
          posterEl.hidden = true;
        } else {
          videoEl.hidden = true;
          posterEl.hidden = false;
          showToast("Camera or BarcodeDetector unavailable; use image upload or Ticket ID.");
        }
      }
    );
  });

  document.getElementById("btn-stop-cam")?.addEventListener("click", () => {
    scannerCtrl.stop();
    document.getElementById("staff-scanner-video").hidden = true;
    document.getElementById("staff-scanner-poster").hidden = false;
  });

  document.getElementById("input-upload-ticket")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const res = await scannerCtrl.scanImageFile(file);
    if (res.ok) {
      await fetchAndDisplayTicket(res.value);
    } else {
      showToast("Unable to decode barcode from image; enter Ticket ID manually.");
    }
  });

  document.getElementById("form-manual-ticket")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await fetchAndDisplayTicket(document.getElementById("input-manual-ticket").value);
  });

  document.getElementById("form-verify-handover")?.addEventListener("submit", handleVerifyHandover);
  document.getElementById("form-stock-update")?.addEventListener("submit", handleStockSave);
  document.getElementById("btn-print-staff-receipt")?.addEventListener("click", () => {
    document.body.setAttribute("data-print-target", "receipt");
    window.print();
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  initListeners();
  await checkStaffSession();
});
