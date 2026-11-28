const state = {
  user: null,
  company: null,
  finYears: [],
  yearId: 8,
  lastSyncedAt: null,
  route: "parts-sales",
  routeParams: {},
};

const NAV_GROUPS = [
  {
    label: "Parts & Billing",
    items: [
      { id: "parts-sales", title: "Parts Sale Invoices", formIds: [38, 39, 115, 116] },
      { id: "parts-job-bills", title: "Job Bills", formIds: [38, 39, 115, 116] },
      { id: "parts-stock", title: "Parts Stock Management", formIds: [2, 108, 109, 110, 148, 169] },
      { id: "parts-catalog", title: "Product Master", formIds: [2, 108, 109, 110, 148, 169] },
      { id: "parts-purchases", title: "Parts Purchases", formIds: [45, 46, 118, 119] },
    ],
  },
  {
    label: "Day Book & Accounts",
    items: [
      { id: "accounts-daybook", title: "Day Book", formIds: [43, 103, 135] },
      { id: "accounts-ledgers", title: "Customer & Party Books", formIds: [7, 76, 101, 102] },
      { id: "accounts-vouchers", title: "All Vouchers Register", formIds: [43, 103, 135] },
      { id: "reports-outstanding", title: "Party Outstanding", formIds: [76, 102] },
    ],
  },
  {
    label: "Showroom & Workshop",
    items: [
      { id: "dashboard", title: "Executive Dashboard", formIds: [] },
      { id: "showroom-sales", title: "Vehicle Sales", formIds: [42, 117, 186] },
      { id: "showroom-chassis", title: "Chassis Stock", formIds: [12, 113, 143, 146, 147] },
      { id: "workshop-jobs", title: "Job Cards", formIds: [36, 133, 158] },
      { id: "workshop-history", title: "Vehicle History", formIds: [112, 36, 133] },
      { id: "reports-gst", title: "GST & GSTR-1", formIds: [120, 122, 124, 128, 129, 130, 131, 132] },
    ],
  },
];

function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtMoney(v) {
  const n = Number(v || 0);
  return new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(n);
}

function fmtInt(v) {
  return new Intl.NumberFormat("en-IN").format(Number(v || 0));
}

function canView(formIds) {
  if (!state.user) return false;
  if (state.user.is_full_access || !formIds || formIds.length === 0) return true;
  const rights = state.user.rights || {};
  return formIds.some((id) => rights[id]?.view || rights[String(id)]?.view);
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (res.status === 401) {
    showLogin();
    throw new Error("Authentication required");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

function exportCsv(filename, headers, rows) {
  const csvCell = (val) => {
    const s = val === null || val === undefined ? "" : String(val);
    return `"${s.replaceAll('"', '""')}"`;
  };
  const lines = [headers.map(csvCell).join(",")];
  for (const r of rows) {
    lines.push(r.map(csvCell).join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

function showLogin() {
  state.user = null;
  document.getElementById("login-screen").classList.remove("hidden");
  document.getElementById("app-shell").classList.add("hidden");
}

function showApp() {
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
}

function openModal(title, html, printable = false) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = html;
  const printBtn = document.getElementById("modal-print-btn");
  if (printable) printBtn.classList.remove("hidden");
  else printBtn.classList.add("hidden");
  document.getElementById("modal-backdrop").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
}

function renderSidebar() {
  const nav = document.getElementById("sidebar-nav");
  let html = "";
  for (const grp of NAV_GROUPS) {
    const visible = grp.items.filter((it) => canView(it.formIds));
    if (!visible.length) continue;
    html += `<div class="nav-group-label">${esc(grp.label)}</div>`;
    for (const it of visible) {
      const active = state.route === it.id ? "active" : "";
      html += `<button class="nav-item ${active}" data-route="${it.id}">${esc(it.title)}</button>`;
    }
  }
  nav.innerHTML = html;
  nav.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("sidebar").classList.remove("open");
      navigate(btn.dataset.route);
    });
  });
}

function navigate(route, params = {}) {
  state.route = route;
  state.routeParams = params;
  renderSidebar();
  renderCurrentRoute();
}

async function renderCurrentRoute() {
  const main = document.getElementById("main-content");
  main.innerHTML = `<div class="loading-state">Loading...</div>`;
  try {
    switch (state.route) {
      case "dashboard":
        await renderDashboard(main);
        break;
      case "showroom-sales":
        await renderVehicleSales(main);
        break;
      case "showroom-chassis":
        await renderChassis(main);
        break;
      case "showroom-enquiries":
        await renderEnquiries(main);
        break;
      case "showroom-quotations":
        await renderQuotations(main);
        break;
      case "workshop-jobs":
        await renderJobs(main);
        break;
      case "workshop-estimates":
        await renderEstimates(main);
        break;
      case "workshop-history":
        await renderVehicleHistory(main, state.routeParams.q || "");
        break;
      case "parts-sales":
        await renderPartsSales(main, 1, state.routeParams.form_type ?? "0", state.routeParams.q || "");
        break;
      case "parts-job-bills":
        await renderPartsSales(main, 1, "1", state.routeParams.q || "");
        break;
      case "parts-stock":
        await renderPartsStock(main, 1, state.routeParams.filter || "all", state.routeParams.cat_id || "", state.routeParams.q || "");
        break;
      case "parts-catalog":
        await renderProducts(main);
        break;
      case "parts-purchases":
        await renderPurchases(main);
        break;
      case "accounts-daybook":
        await renderDayBook(main, state.routeParams.date || "", state.routeParams.scope || "all");
        break;
      case "accounts-ledgers":
        await renderLedgers(main);
        break;
      case "accounts-vouchers":
        await renderVouchers(main);
        break;
      case "reports-outstanding":
        await renderOutstanding(main);
        break;
      case "reports-gst":
        await renderGstReport(main);
        break;
      case "reports-job-register":
        await renderJobRegister(main);
        break;
      case "reports-trial-balance":
        await renderTrialBalance(main);
        break;
      case "reports-modules":
        await renderModulesMap(main);
        break;
      default:
        await renderDashboard(main);
    }
  } catch (err) {
    main.innerHTML = `<div class="alert-error">${esc(err.message)}</div>`;
  }
}

/* ---------- Dashboard ---------- */
async function renderDashboard(container) {
  const data = await api(`/api/dashboard?year_id=${state.yearId}`);
  const k = data.kpis;
  const maxMonth = Math.max(
    1,
    ...data.monthly_trend.map((m) => (m.vehicle || 0) + (m.parts || 0) + (m.job || 0))
  );

  const barsHtml = data.monthly_trend.length
    ? data.monthly_trend
        .map((m) => {
          const total = (m.vehicle || 0) + (m.parts || 0) + (m.job || 0);
          const pct = Math.max(4, Math.round((total / maxMonth) * 140));
          const hv = total ? Math.round(((m.vehicle || 0) / total) * pct) : 0;
          const hp = total ? Math.round(((m.parts || 0) / total) * pct) : 0;
          const hj = Math.max(0, pct - hv - hp);
          return `
            <div class="chart-col" title="${esc(m.ym)}: ₹${fmtMoney(total)}">
              <div class="chart-stack" style="height:${pct}px">
                <div class="bar-veh" style="height:${hv}px"></div>
                <div class="bar-parts" style="height:${hp}px"></div>
                <div class="bar-job" style="height:${hj}px"></div>
              </div>
              <div class="chart-lbl">${esc(m.ym.slice(2))}</div>
            </div>`;
        })
        .join("")
    : `<div class="kpi-sub">No sales recorded for this financial year.</div>`;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h2>Executive Dashboard</h2>
        <p>${esc(state.company?.vCompName || "SHANTI MOTORS")} • GSTIN ${esc(state.company?.vGSTIN || "")}</p>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Parts Counter Sales</div>
        <div class="kpi-value">₹${fmtMoney(k.parts_sales_total)}</div>
        <div class="kpi-sub">${fmtInt(k.parts_sales_count)} invoices</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Workshop Job Bills</div>
        <div class="kpi-value">₹${fmtMoney(k.job_bills_total)}</div>
        <div class="kpi-sub">${fmtInt(k.job_bills_count)} job bills</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Vehicle Sales (Showroom)</div>
        <div class="kpi-value">₹${fmtMoney(k.vehicle_sales_total)}</div>
        <div class="kpi-sub">${fmtInt(k.vehicle_sales_count)} vehicles billed</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Workshop Job Cards</div>
        <div class="kpi-value">${fmtInt(k.jobs.total)}</div>
        <div class="kpi-sub">Open ${k.jobs.open} • Issued ${k.jobs.issued} • Ready ${k.jobs.ready} • Billed ${k.jobs.billed}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Chassis In Stock</div>
        <div class="kpi-value">${fmtInt(k.chassis_in_stock)}</div>
        <div class="kpi-sub">Showroom live inventory</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Purchases</div>
        <div class="kpi-value">₹${fmtMoney(k.purchases_total)}</div>
        <div class="kpi-sub">${fmtInt(k.purchases_count)} purchase bills</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3>Monthly Revenue Trend</h3></div>
        <div class="card-body">
          <div class="chart-bars">${barsHtml}</div>
          <div class="chart-legend">
            <span><i class="dot bar-veh"></i>Vehicle Sales</span>
            <span><i class="dot bar-parts"></i>Parts Sales</span>
            <span><i class="dot bar-job"></i>Job Bills</span>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3>Cash &amp; Bank Balances</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Account</th><th>Group</th><th class="num">Balance</th></tr></thead>
            <tbody>
              ${data.cash_banks
                .map((b) => {
                  const bal = Number(b.balance || 0);
                  const drcr = bal >= 0 ? "Dr" : "Cr";
                  return `<tr class="clickable" onclick="openLedgerModal(${b.iLedgerID})">
                    <td><strong>${esc(b.vAcName)}</strong></td>
                    <td>${esc(b.vAcSubHeadName || "")}</td>
                    <td class="num">₹${fmtMoney(Math.abs(bal))} <span class="badge badge-slate">${drcr}</span></td>
                  </tr>`;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header"><h3>Recent Workshop Job Cards</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Job No</th><th>Date</th><th>Customer / Vehicle</th><th>Status</th></tr></thead>
            <tbody>
              ${data.recent_jobs
                .map((j) => {
                  const st = j.bIsClosed ? "Closed" : j.bIsBilled ? "Billed" : j.bIsReady ? "Ready" : j.bIsIssued ? "Issued" : "Open";
                  const cls = st === "Closed" || st === "Billed" ? "badge-green" : st === "Ready" ? "badge-blue" : "badge-amber";
                  return `<tr class="clickable" onclick="openJobModal(${j.iJobServiceID})">
                    <td><strong>${esc(j.job_no_full)}</strong></td>
                    <td>${esc(j.vJobDate)}</td>
                    <td>${esc(j.customer_name || "")}<br><small style="color:var(--muted)">${esc(j.vRegistrationNo || j.vChassisNo || "")} ${esc(j.model_name || "")}</small></td>
                    <td><span class="badge ${cls}">${st}</span></td>
                  </tr>`;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3>Recent Parts &amp; Job Bills</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Bill No</th><th>Date</th><th>Customer</th><th class="num">Amount</th></tr></thead>
            <tbody>
              ${data.recent_sales
                .map(
                  (s) => `<tr class="clickable" onclick="openPartsSaleModal(${s.iSaleID})">
                    <td><strong>${esc(s.bill_no_full)}</strong> <span class="badge badge-slate">${s.iFormType === 1 ? "Job" : "Parts"}</span></td>
                    <td>${esc(s.vSaleDate)}</td>
                    <td>${esc(s.customer_display)}</td>
                    <td class="num">₹${fmtMoney(s.fNetAmnt)}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

/* ---------- Showroom: Vehicle Sales ---------- */
async function renderVehicleSales(container, page = 1, q = "", df = "", dt = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q, date_from: df, date_to: dt });
  const data = await api(`/api/showroom/sales?${qs}`);
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Vehicle Sales (Showroom)</h2><p>${fmtInt(data.total)} invoices • Net ₹${fmtMoney(data.summary.net_total)} • GST ₹${fmtMoney(data.summary.tax_total)}</p></div>
      <button class="btn btn-secondary btn-sm" id="vs-csv-btn">Export CSV</button>
    </div>
    <div class="card">
      <div class="card-body">
        <div class="toolbar">
          <input type="search" id="vs-q" value="${esc(q)}" placeholder="Bill No, Customer, Mobile, Chassis No, Regn No..." />
          <input type="date" id="vs-df" value="${esc(df)}" />
          <input type="date" id="vs-dt" value="${esc(dt)}" />
          <button class="btn btn-primary btn-sm" id="vs-search-btn">Filter</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Bill No</th><th>Date</th><th>Customer</th><th>Model / Chassis</th><th>Financier</th><th class="num">Taxable</th><th class="num">Net Amount</th></tr></thead>
            <tbody>
              ${data.items
                .map(
                  (r) => `<tr class="clickable" onclick="openVSaleModal(${r.iSaleID})">
                    <td><strong>${esc(r.bill_no_full)}</strong> ${r.bIsCancelled ? '<span class="badge badge-red">Cancelled</span>' : ""}</td>
                    <td>${esc(r.vSaleDate)}</td>
                    <td>${esc(r.customer_display)}<br><small style="color:var(--muted)">${esc(r.mobile || "")}</small></td>
                    <td>${esc(r.model_name || "")}<br><small style="color:var(--muted)">${esc(r.chassis_no || "")}</small></td>
                    <td>${r.bFinance ? esc(r.financier_name || "Financed") : "Cash"}</td>
                    <td class="num">₹${fmtMoney(r.fGrossAmnt)}</td>
                    <td class="num"><strong>₹${fmtMoney(r.fNetAmnt)}</strong></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
      ${renderPaginationHtml(data.page, data.page_size, data.total, "vs-page")}
    </div>
  `;
  const run = (p = 1) =>
    renderVehicleSales(
      container,
      p,
      document.getElementById("vs-q").value,
      document.getElementById("vs-df").value,
      document.getElementById("vs-dt").value
    );
  document.getElementById("vs-search-btn").onclick = () => run(1);
  document.getElementById("vs-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "vs-page", run);
  document.getElementById("vs-csv-btn").onclick = () =>
    exportCsv(
      "vehicle_sales.csv",
      ["BillNo", "Date", "Customer", "Mobile", "Model", "ChassisNo", "Taxable", "NetAmount"],
      data.items.map((r) => [r.bill_no_full, r.vSaleDate, r.customer_display, r.mobile, r.model_name, r.chassis_no, r.fGrossAmnt, r.fNetAmnt])
    );
}

window.openVSaleModal = async function (saleId) {
  const { head, items } = await api(`/api/showroom/sales/${saleId}`);
  const html = `
    <div class="invoice-box">
      <div class="invoice-head">
        <div>
          <h3 style="margin:0">${esc(state.company?.vCompName || "SHANTI MOTORS")}</h3>
          <div style="font-size:12px;color:var(--muted)">${esc(state.company?.vCompAddress || "")}</div>
          <div style="font-size:12px">GSTIN: <strong>${esc(state.company?.vGSTIN || "")}</strong></div>
        </div>
        <div style="text-align:right">
          <div class="badge badge-blue">VEHICLE RETAIL INVOICE</div>
          <div style="font-size:16px;font-weight:700;margin-top:6px">${esc(head.bill_no_full)}</div>
          <div style="font-size:12px">Date: ${esc(head.vSaleDate)}</div>
        </div>
      </div>
      <div class="kv-grid">
        <div class="kv-item"><strong>Customer</strong>${esc(head.party_name || head.vCashPartyName || "")}<br>${esc(head.party_address || head.vAddress || "")}<br>Mob: ${esc(head.party_mobile || head.vMobileNo || "")}</div>
        <div class="kv-item"><strong>Finance / Delivery</strong>${head.bFinance ? `Financier: ${esc(head.financier_name || "")}<br>Loan: ₹${fmtMoney(head.fFinanceAmnt)}` : "Cash / Self"}<br>Exec: ${esc(head.sales_exec || "")}</div>
      </div>
      <table>
        <thead><tr><th>Model</th><th>Chassis / Engine</th><th>HSN</th><th class="num">Rate</th><th class="num">CGST</th><th class="num">SGST</th><th class="num">Total</th></tr></thead>
        <tbody>
          ${items
            .map(
              (it) => `<tr>
                <td><strong>${esc(it.vProductName || "")}</strong><br><small>${esc(it.vColourName || "")}</small></td>
                <td>Chassis: ${esc(it.vChassisNo || "")}<br>Engine: ${esc(it.vEngineNo || "")}</td>
                <td>${esc(it.vHSNCode || "")}</td>
                <td class="num">₹${fmtMoney(it.fTaxableAmnt || it.fRate)}</td>
                <td class="num">₹${fmtMoney(it.fCGSTAmnt)}</td>
                <td class="num">₹${fmtMoney(it.fSGSTAmnt)}</td>
                <td class="num"><strong>₹${fmtMoney(it.fAmnt)}</strong></td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
      <div class="kv-grid" style="margin-top:14px">
        <div class="kv-item"><strong>Insurance / RC / Add-ons</strong>Assure Ins: ₹${fmtMoney(head.fAssureInsurance)} • RC: ₹${fmtMoney(head.fRCCharges)} • Acc: ₹${fmtMoney(head.fAccessoryAmnt)} • HP: ₹${fmtMoney(head.fHPAmnt)}</div>
        <div class="kv-item" style="text-align:right"><strong>Grand Net Amount</strong><span style="font-size:18px;font-weight:800">₹${fmtMoney(head.fNetAmnt)}</span></div>
      </div>
    </div>`;
  openModal(`Vehicle Invoice ${head.bill_no_full}`, html, true);
};

/* ---------- Showroom: Chassis ---------- */
async function renderChassis(container, page = 1, status = "in_stock", q = "") {
  const qs = new URLSearchParams({ status, page, page_size: 50, q });
  const data = await api(`/api/showroom/chassis?${qs}`);
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Chassis Stock &amp; Registry</h2><p>${fmtInt(data.total)} vehicles matching filter</p></div>
    </div>
    <div class="card">
      <div class="card-body">
        <div class="toolbar">
          <select id="ch-status">
            <option value="in_stock" ${status === "in_stock" ? "selected" : ""}>Showroom In Stock</option>
            <option value="sold" ${status === "sold" ? "selected" : ""}>Sold / Delivered</option>
            <option value="workshop" ${status === "workshop" ? "selected" : ""}>Workshop Customer Vehicles</option>
            <option value="all" ${status === "all" ? "selected" : ""}>All Chassis</option>
          </select>
          <input type="search" id="ch-q" value="${esc(q)}" placeholder="Chassis No, Engine No, Regn No, Model, Customer..." />
          <button class="btn btn-primary btn-sm" id="ch-btn">Search</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Chassis No</th><th>Engine No</th><th>Model &amp; Colour</th><th>Regn No</th><th>In / Out Date</th><th>Location / Party</th><th>Status</th></tr></thead>
            <tbody>
              ${data.items
                .map(
                  (c) => `<tr class="clickable" onclick="navigate('workshop-history', {q: '${esc(c.vChassisNo)}'})">
                    <td><strong>${esc(c.vChassisNo)}</strong></td>
                    <td>${esc(c.vEngineNo)}</td>
                    <td>${esc(c.vProductName || "")}<br><small style="color:var(--muted)">${esc(c.vColourName || "")} ${esc(c.vMFGYear || "")}</small></td>
                    <td>${esc(c.vRegistrationNo || "-")}</td>
                    <td>In: ${esc(c.vInDate || "-")}${c.vOutDate ? `<br>Out: ${esc(c.vOutDate)}` : ""}</td>
                    <td>${esc(c.vLocationName || "")}${c.party_name ? `<br><small>${esc(c.party_name)}</small>` : ""}</td>
                    <td>${c.vChassisFrom === "JS" ? '<span class="badge badge-slate">Workshop</span>' : c.bInOut ? '<span class="badge badge-blue">Sold</span>' : '<span class="badge badge-green">In Stock</span>'}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
      ${renderPaginationHtml(data.page, data.page_size, data.total, "ch-page")}
    </div>
  `;
  const run = (p = 1) => renderChassis(container, p, document.getElementById("ch-status").value, document.getElementById("ch-q").value);
  document.getElementById("ch-btn").onclick = () => run(1);
  document.getElementById("ch-status").onchange = () => run(1);
  document.getElementById("ch-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "ch-page", run);
}

/* ---------- Showroom: Enquiries & Quotations ---------- */
async function renderEnquiries(container, page = 1, q = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q });
  const data = await api(`/api/showroom/enquiries?${qs}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Showroom Enquiries</h2><p>${fmtInt(data.total)} enquiries</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <input type="search" id="enq-q" value="${esc(q)}" placeholder="Enquiry No, Name, Mobile..." />
        <button class="btn btn-primary btn-sm" id="enq-btn">Search</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>No</th><th>Date</th><th>Prospect</th><th>Mobile</th><th>Sales Exec</th><th>Follow-up</th><th>Feedback</th></tr></thead>
        <tbody>${data.items.map((e) => `<tr><td><strong>${esc(e.vEnquiryNo)}</strong></td><td>${esc(e.vEnquiryDate)}</td><td>${esc(e.vPartyName)}</td><td>${esc(e.vMobileNo)}</td><td>${esc(e.sales_exec || "")}</td><td>${esc(e.vFollowupDate || "")}</td><td>${esc(e.vFeedback || "")}</td></tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "enq-page")}</div>`;
  const run = (p = 1) => renderEnquiries(container, p, document.getElementById("enq-q").value);
  document.getElementById("enq-btn").onclick = () => run(1);
  bindPagination(container, "enq-page", run);
}

async function renderQuotations(container, page = 1, q = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q });
  const data = await api(`/api/showroom/quotations?${qs}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Vehicle Quotations</h2><p>${fmtInt(data.total)} quotations</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <input type="search" id="qt-q" value="${esc(q)}" placeholder="Quotation No, Customer, Mobile, Model..." />
        <button class="btn btn-primary btn-sm" id="qt-btn">Search</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Quotation No</th><th>Date</th><th>Customer</th><th>Model / Colour</th><th class="num">Ex-Showroom</th><th class="num">Net On-Road</th></tr></thead>
        <tbody>${data.items.map((r) => `<tr><td><strong>${esc(r.quotation_no_full)}</strong></td><td>${esc(r.vQuotationDate)}</td><td>${esc(r.vPartyName)}<br><small style="color:var(--muted)">${esc(r.vMobileNo || "")}</small></td><td>${esc(r.vProductName || "")} <small>${esc(r.vColourName || "")}</small></td><td class="num">₹${fmtMoney(r.ex_showroom)}</td><td class="num"><strong>₹${fmtMoney(r.fNetAmnt)}</strong></td></tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "qt-page")}</div>`;
  const run = (p = 1) => renderQuotations(container, p, document.getElementById("qt-q").value);
  document.getElementById("qt-btn").onclick = () => run(1);
  bindPagination(container, "qt-page", run);
}

/* ---------- Workshop: Job Cards ---------- */
async function renderJobs(container, page = 1, status = "all", q = "", df = "", dt = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, status, page, page_size: 50, q, date_from: df, date_to: dt });
  const data = await api(`/api/workshop/jobs?${qs}`);
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Workshop Job Cards</h2><p>${fmtInt(data.total)} job cards</p></div>
    </div>
    <div class="card">
      <div class="card-body">
        <div class="toolbar">
          <select id="jb-status">
            <option value="all" ${status === "all" ? "selected" : ""}>All Statuses</option>
            <option value="open" ${status === "open" ? "selected" : ""}>Open / Pending</option>
            <option value="issued" ${status === "issued" ? "selected" : ""}>Parts Issued</option>
            <option value="ready" ${status === "ready" ? "selected" : ""}>Ready</option>
            <option value="billed" ${status === "billed" ? "selected" : ""}>Billed</option>
            <option value="closed" ${status === "closed" ? "selected" : ""}>Closed</option>
          </select>
          <input type="search" id="jb-q" value="${esc(q)}" placeholder="Job No, Regn No, Chassis No, Customer, Mobile..." />
          <input type="date" id="jb-df" value="${esc(df)}" />
          <input type="date" id="jb-dt" value="${esc(dt)}" />
          <button class="btn btn-primary btn-sm" id="jb-btn">Filter</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Job Card</th><th>Date</th><th>Customer</th><th>Vehicle / Regn</th><th>Service / Mechanic</th><th>Status</th><th class="num">Bill Amt</th></tr></thead>
            <tbody>
              ${data.items
                .map((j) => {
                  const cls = j.status === "Closed" || j.status === "Billed" ? "badge-green" : j.status === "Ready" ? "badge-blue" : "badge-amber";
                  return `<tr class="clickable" onclick="openJobModal(${j.iJobServiceID})">
                    <td><strong>${esc(j.job_no_full)}</strong></td>
                    <td>${esc(j.vJobDate)}<br><small style="color:var(--muted)">${esc(j.vJobTime || "")} ${esc(j.vJobAMPM || "")}</small></td>
                    <td>${esc(j.customer_name || "")}<br><small style="color:var(--muted)">${esc(j.mobile || "")}</small></td>
                    <td><strong>${esc(j.vRegistrationNo || "-")}</strong><br><small style="color:var(--muted)">${esc(j.model_name || "")} • ${esc(j.vChassisNo || "")}</small></td>
                    <td>${esc(j.vServiceTypeName || "")}<br><small style="color:var(--muted)">Mech: ${esc(j.mechanic_name || "-")}</small></td>
                    <td><span class="badge ${cls}">${esc(j.status)}</span></td>
                    <td class="num">${j.bill_amount ? `₹${fmtMoney(j.bill_amount)}` : "-"}</td>
                  </tr>`;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
      ${renderPaginationHtml(data.page, data.page_size, data.total, "jb-page")}
    </div>
  `;
  const run = (p = 1) =>
    renderJobs(
      container,
      p,
      document.getElementById("jb-status").value,
      document.getElementById("jb-q").value,
      document.getElementById("jb-df").value,
      document.getElementById("jb-dt").value
    );
  document.getElementById("jb-btn").onclick = () => run(1);
  document.getElementById("jb-status").onchange = () => run(1);
  document.getElementById("jb-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "jb-page", run);
}

window.openJobModal = async function (jobId) {
  const { job, complaints, labour, issues, bill, bill_items } = await api(`/api/workshop/jobs/${jobId}`);
  const html = `
    <div class="invoice-box">
      <div class="invoice-head">
        <div>
          <h3 style="margin:0">Job Card: ${esc(job.job_no_full)}</h3>
          <div style="font-size:12px;color:var(--muted)">Date: ${esc(job.vJobDate)} ${esc(job.vJobTime || "")} ${esc(job.vJobAMPM || "")} • Status: <strong>${esc(job.status)}</strong></div>
        </div>
        <div style="text-align:right">
          <div>${esc(job.vServiceHeadName || "")} / ${esc(job.vServiceTypeName || "")}</div>
          <div style="font-size:12px">KMs In: <strong>${fmtInt(job.iKMs)}</strong> • Oil Change: ${job.bIsOilChange ? "Yes" : "No"}</div>
        </div>
      </div>
      <div class="kv-grid">
        <div class="kv-item"><strong>Customer</strong>${esc(job.customer_name || "")}<br>Mob: ${esc(job.customer_mobile || "")}<br>${esc(job.customer_address || "")}</div>
        <div class="kv-item"><strong>Vehicle</strong>Model: ${esc(job.model_name || "")}<br>Regn: ${esc(job.vRegistrationNo || "-")}<br>Chassis: ${esc(job.vChassisNo || "")}</div>
        <div class="kv-item"><strong>Staff</strong>Supervisor: ${esc(job.supervisor_name || "-")}<br>Mechanic: ${esc(job.mechanic_name || "-")}</div>
      </div>
      ${job.vCustomerRequest ? `<p><strong>Customer Voice:</strong> ${esc(job.vCustomerRequest)}</p>` : ""}
      ${complaints.length ? `<p><strong>Complaints:</strong> ${complaints.map((c) => esc(c.vComplainName)).join(", ")}</p>` : ""}
      ${issues.length ? `<h4>Issued Parts (${issues.length})</h4><table><thead><tr><th>Issue No</th><th>Part</th><th class="num">Qty</th><th class="num">Amount</th></tr></thead><tbody>${issues.map((i) => `<tr><td>${esc(i.vIssueNo)}</td><td>${esc(i.vProductName || "")}</td><td class="num">${i.fQty}</td><td class="num">₹${fmtMoney(i.fAmnt)}</td></tr>`).join("")}</tbody></table>` : ""}
      ${labour.length ? `<h4>Estimated Labour</h4><table><thead><tr><th>Labour</th><th class="num">Qty</th><th class="num">Rate</th></tr></thead><tbody>${labour.map((l) => `<tr><td>${esc(l.vProductName || "")}</td><td class="num">${l.fQty}</td><td class="num">₹${fmtMoney(l.fRate)}</td></tr>`).join("")}</tbody></table>` : ""}
      ${bill ? `<h4 style="margin-top:16px">Job Bill: ${esc(bill.bill_no_full)} (${esc(bill.vSaleDate)}) — Total ₹${fmtMoney(bill.fNetAmnt)}</h4><table><thead><tr><th>Item / Service</th><th>Category</th><th class="num">Qty</th><th class="num">Taxable</th><th class="num">GST</th><th class="num">Total</th></tr></thead><tbody>${bill_items.map((bi) => `<tr><td>${esc(bi.vProductName || "")}</td><td>${esc(bi.vCategoryName || "")}</td><td class="num">${bi.fQty}</td><td class="num">₹${fmtMoney(bi.fTaxableAmnt)}</td><td class="num">₹${fmtMoney((bi.fSGSTAmnt || 0) + (bi.fCGSTAmnt || 0) + (bi.fIGSTAmnt || 0))}</td><td class="num">₹${fmtMoney(bi.fAmnt)}</td></tr>`).join("")}</tbody></table>` : ""}
    </div>`;
  openModal(`Job Card ${job.job_no_full}`, html, true);
};

async function renderEstimates(container, page = 1, q = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q });
  const data = await api(`/api/workshop/estimates?${qs}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Workshop Estimates</h2><p>${fmtInt(data.total)} estimates</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar"><input type="search" id="est-q" value="${esc(q)}" placeholder="Estimate No, Customer, Regn, Chassis..." /><button class="btn btn-primary btn-sm" id="est-btn">Search</button></div>
      <div class="table-wrap"><table>
        <thead><tr><th>Estm No</th><th>Date</th><th>Customer</th><th>Vehicle / Regn</th><th class="num">Net Amount</th></tr></thead>
        <tbody>${data.items.map((e) => `<tr><td><strong>${esc(e.estm_no_full)}</strong></td><td>${esc(e.vEstmDate)}</td><td>${esc(e.vPartyName || "")} <small>${esc(e.vMobileNo || "")}</small></td><td>${esc(e.vRegistrationNo || "-")} <small>${esc(e.model_name || "")}</small></td><td class="num">₹${fmtMoney(e.fNetAmnt)}</td></tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "est-page")}</div>`;
  const run = (p = 1) => renderEstimates(container, p, document.getElementById("est-q").value);
  document.getElementById("est-btn").onclick = () => run(1);
  bindPagination(container, "est-page", run);
}

async function renderVehicleHistory(container, q = "") {
  let resultHtml = `<div class="kpi-sub">Enter a Chassis No, Registration No, or Engine No to trace full dealership &amp; workshop service history.</div>`;
  if (q.trim().length >= 2) {
    const data = await api(`/api/workshop/history?q=${encodeURIComponent(q.trim())}`);
    resultHtml = `
      ${data.vehicles.length ? `<h4>Matched Vehicle(s)</h4><div class="table-wrap" style="margin-bottom:14px"><table><thead><tr><th>Chassis No</th><th>Engine No</th><th>Regn No</th><th>Model</th><th>Owner</th></tr></thead><tbody>${data.vehicles.map((v) => `<tr><td><strong>${esc(v.vChassisNo)}</strong></td><td>${esc(v.vEngineNo)}</td><td>${esc(v.vRegistrationNo || "-")}</td><td>${esc(v.vProductName || "")}</td><td>${esc(v.owner_name || "")} ${esc(v.owner_mobile || "")}</td></tr>`).join("")}</tbody></table></div>` : ""}
      <h4>Service Visits (${data.jobs.length})</h4>
      <div class="table-wrap"><table>
        <thead><tr><th>Job No</th><th>Date</th><th>Service Type</th><th>KMs</th><th>Mechanic</th><th>Status</th><th class="num">Bill</th></tr></thead>
        <tbody>${data.jobs.map((j) => `<tr class="clickable" onclick="openJobModal(${j.iJobServiceID})"><td><strong>${esc(j.job_no_full)}</strong></td><td>${esc(j.vJobDate)}</td><td>${esc(j.vServiceTypeName || "")}</td><td>${fmtInt(j.iKMs)}</td><td>${esc(j.mechanic_name || "-")}</td><td><span class="badge badge-slate">${esc(j.status)}</span></td><td class="num">${j.bill_amount ? `₹${fmtMoney(j.bill_amount)}` : "-"}</td></tr>`).join("")}</tbody>
      </table></div>`;
  }
  container.innerHTML = `
    <div class="page-header"><div><h2>Vehicle Service History</h2><p>Complete service timeline by Chassis or Registration Number</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <input type="search" id="vh-q" value="${esc(q)}" placeholder="Enter Chassis No or Registration No (min 2 chars)..." />
        <button class="btn btn-primary btn-sm" id="vh-btn">Lookup History</button>
      </div>
      ${resultHtml}
    </div></div>`;
  const run = () => renderVehicleHistory(container, document.getElementById("vh-q").value);
  document.getElementById("vh-btn").onclick = run;
  document.getElementById("vh-q").addEventListener("keydown", (e) => e.key === "Enter" && run());
}

/* ---------- Parts & Stock ---------- */
async function renderProducts(container, page = 1, q = "", catId = "", stockFilter = "all") {
  const prodQs = new URLSearchParams({ page, page_size: 50, q, stock_filter: stockFilter });
  if (catId) prodQs.set("category_id", catId);
  const [{ categories }, data] = await Promise.all([
    api("/api/parts/categories"),
    api(`/api/parts/products?${prodQs}`),
  ]);
  container.innerHTML = `
    <div class="page-header"><div><h2>Product Master &amp; Catalog</h2><p>${fmtInt(data.total)} parts in catalog (click any part code for Stock Movement Ledger)</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <input type="search" id="pr-q" value="${esc(q)}" placeholder="Part Code, Part Name, HSN, Rack No..." />
        <select id="pr-cat"><option value="">All Categories</option>${categories.map((c) => `<option value="${c.iCategoryID}" ${String(catId) === String(c.iCategoryID) ? "selected" : ""}>${esc(c.vCategoryName)}</option>`).join("")}</select>
        <select id="pr-sf">
          <option value="all" ${stockFilter === "all" ? "selected" : ""}>All Items</option>
          <option value="in_stock" ${stockFilter === "in_stock" ? "selected" : ""}>In Stock (&gt; 0)</option>
          <option value="zero_or_low" ${stockFilter === "zero_or_low" ? "selected" : ""}>Zero / Re-order</option>
        </select>
        <button class="btn btn-primary btn-sm" id="pr-btn">Filter</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Part Code</th><th>Product Description</th><th>Category</th><th>HSN</th><th>Rack</th><th class="num">MRP</th><th class="num">Sale Rate</th><th class="num">Pur Cost</th><th class="num">GST %</th><th class="num">Current Stock</th><th>Action</th></tr></thead>
        <tbody>${data.items.map((p) => {
          const stk = Number(p.current_stock || 0);
          return `<tr>
            <td><code style="font-weight:700;color:var(--accent);cursor:pointer" onclick="openProductCardModal(${p.iProductID})">${esc(p.vProductCode)}</code></td>
            <td><strong>${esc(p.vProductName)}</strong></td>
            <td>${esc(p.vCategoryName || "")}</td>
            <td>${esc(p.vHSNCode || "")}</td>
            <td><span class="badge badge-slate">${esc(p.vRackNo || "-")}</span></td>
            <td class="num">₹${fmtMoney(p.fMRP)}</td>
            <td class="num">₹${fmtMoney(p.fSaleRate)}</td>
            <td class="num">₹${fmtMoney(p.fPurRate)}</td>
            <td class="num">${Number(p.fIGST || 0)}%</td>
            <td class="num"><span class="badge ${stk > 0 ? "badge-green" : "badge-slate"}">${stk}</span></td>
            <td><button class="btn btn-secondary btn-sm" onclick="openProductCardModal(${p.iProductID})">Stock Card</button></td>
          </tr>`;
        }).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "pr-page")}</div>`;
  const run = (p = 1) => renderProducts(container, p, document.getElementById("pr-q").value, document.getElementById("pr-cat").value, document.getElementById("pr-sf").value);
  document.getElementById("pr-btn").onclick = () => run(1);
  document.getElementById("pr-cat").onchange = () => run(1);
  document.getElementById("pr-sf").onchange = () => run(1);
  document.getElementById("pr-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "pr-page", run);
}

/* ---------- Parts Stock Management & Inventory Valuation ---------- */
async function renderPartsStock(container, page = 1, filter = "all", catId = "", q = "") {
  container.innerHTML = `<div class="loading-state">Loading Parts Stock &amp; Valuation...</div>`;
  const stkQs = new URLSearchParams({ page, page_size: 50, stock_filter: filter, q });
  if (catId) stkQs.set("category_id", catId);
  const [summary, catsData, stockData] = await Promise.all([
    api("/api/parts/stock-summary"),
    api("/api/parts/categories"),
    api(`/api/parts/products?${stkQs}`),
  ]);

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h2>Parts Stock Management &amp; Inventory Valuation</h2>
        <p>Live inventory stock cache calculated from purchase inwards, sales outwards, and store adjustments</p>
      </div>
    </div>

    <div class="stock-kpi-grid">
      <div class="stock-kpi-card highlight">
        <div class="stock-kpi-lbl">Total Stock Valuation (At Cost)</div>
        <div class="stock-kpi-val">₹${fmtMoney(summary.valuation_cost)}</div>
        <div class="stock-kpi-sub">Purchase Cost Valuation</div>
      </div>
      <div class="stock-kpi-card accent">
        <div class="stock-kpi-lbl">Valuation At MRP</div>
        <div class="stock-kpi-val">₹${fmtMoney(summary.valuation_mrp)}</div>
        <div class="stock-kpi-sub">Retail Selling Potential</div>
      </div>
      <div class="stock-kpi-card success">
        <div class="stock-kpi-lbl">In-Stock SKUs</div>
        <div class="stock-kpi-val">${fmtInt(summary.in_stock_skus)}</div>
        <div class="stock-kpi-sub">${fmtMoney(summary.total_positive_qty)} total units on hand</div>
      </div>
      <div class="stock-kpi-card warning">
        <div class="stock-kpi-lbl">Catalog Items</div>
        <div class="stock-kpi-val">${fmtInt(summary.total_skus)}</div>
        <div class="stock-kpi-sub">${fmtInt(summary.low_stock_count)} below reorder level</div>
      </div>
    </div>

    <div class="card">
      <div class="card-body">
        <div class="toolbar">
          <select id="stk-filter">
            <option value="all" ${filter === "all" ? "selected" : ""}>All Parts Catalog</option>
            <option value="non_zero" ${filter === "non_zero" ? "selected" : ""}>Active Parts (With Movement)</option>
            <option value="in_stock" ${filter === "in_stock" ? "selected" : ""}>Positive Stock Only (&gt; 0)</option>
            <option value="zero_or_low" ${filter === "zero_or_low" ? "selected" : ""}>Zero / Reorder Alert</option>
          </select>
          <select id="stk-cat">
            <option value="">All Categories</option>
            ${catsData.categories.map((c) => `<option value="${c.iCategoryID}" ${String(c.iCategoryID) === String(catId) ? "selected" : ""}>${esc(c.vCategoryName)}</option>`).join("")}
          </select>
          <input type="search" id="stk-q" value="${esc(q)}" placeholder="Part No, Description, HSN, Rack..." />
          <button class="btn btn-primary btn-sm" id="stk-btn">Filter Stock</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Part No</th>
                <th>Part Description</th>
                <th>Category</th>
                <th>Rack / Bin</th>
                <th class="num">Current Stock</th>
                <th class="num">Reorder</th>
                <th class="num">Pur Rate</th>
                <th class="num">MRP</th>
                <th class="num">Stock Value (Cost)</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${stockData.items.map((p) => {
                const stk = Number(p.current_stock || 0);
                const cost = Number(p.fPurRate || 0);
                const val = stk > 0 ? stk * cost : 0;
                const badge = stk > (p.iReOrdLevel || 0) ? "badge-green" : stk > 0 ? "badge-amber" : "badge-slate";
                return `<tr>
                  <td><code style="font-weight:700;color:var(--accent);cursor:pointer" onclick="openProductCardModal(${p.iProductID})">${esc(p.vProductCode)}</code></td>
                  <td><strong>${esc(p.vProductName)}</strong></td>
                  <td>${esc(p.vCategoryName || "-")}</td>
                  <td><span class="badge badge-slate">${esc(p.vRackNo || "-")}</span></td>
                  <td class="num"><span class="badge ${badge}">${stk} ${esc(p.vUOMCode || "NOS")}</span></td>
                  <td class="num">${p.iReOrdLevel || "-"}</td>
                  <td class="num">₹${fmtMoney(p.fPurRate)}</td>
                  <td class="num">₹${fmtMoney(p.fMRP)}</td>
                  <td class="num"><strong>₹${fmtMoney(val)}</strong></td>
                  <td><button class="btn btn-secondary btn-sm" onclick="openProductCardModal(${p.iProductID})">Stock Card</button></td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      </div>
      ${renderPaginationHtml(stockData.page, stockData.page_size, stockData.total, "stk-page")}
    </div>
  `;

  const run = (p = 1) => renderPartsStock(container, p, document.getElementById("stk-filter").value, document.getElementById("stk-cat").value, document.getElementById("stk-q").value);
  document.getElementById("stk-btn").onclick = () => run(1);
  document.getElementById("stk-filter").onchange = () => run(1);
  document.getElementById("stk-cat").onchange = () => run(1);
  document.getElementById("stk-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "stk-page", run);
}

window.openProductCardModal = async function (productId) {
  const d = await api(`/api/parts/products/${productId}/card`);
  const p = d.product;
  const html = `
    <div class="invoice-box">
      <div class="invoice-head">
        <div>
          <h3 style="margin:0">${esc(p.vProductName)}</h3>
          <div style="font-size:13px;color:var(--muted)">Part Code: <strong>${esc(p.vProductCode)}</strong> • HSN: <strong>${esc(p.vHSNCode || "-")}</strong> • Category: ${esc(p.vCategoryName || "-")}</div>
        </div>
        <div style="text-align:right">
          <div style="font-size:12px;color:var(--muted)">Current Physical Stock</div>
          <div style="font-size:24px;font-weight:800;color:var(--primary)">${d.current_stock} <small style="font-size:14px;color:var(--text)">${esc(p.vUOMCode || "NOS")}</small></div>
          <div style="font-size:12px">Rack: <strong>${esc(p.vRackNo || "Not Assigned")}</strong></div>
        </div>
      </div>
      <div class="kv-grid">
        <div class="kv-item"><strong>Pricing &amp; Rates</strong>MRP: ₹${fmtMoney(p.fMRP)} • Sale Rate: ₹${fmtMoney(p.fSaleRate)} • Pur Cost: ₹${fmtMoney(p.fPurRate)}</div>
        <div class="kv-item"><strong>Tax &amp; Reorder</strong>GST: ${Number(p.fIGST || (p.fSGST || 0) + (p.fCGST || 0))}% • Reorder Level: ${p.iReOrdLevel || 0}</div>
      </div>
      <h4 style="margin:16px 0 8px">Stock Movement Ledger (Inwards, Outwards &amp; Adjustments)</h4>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Voucher / Ref No</th>
              <th>Type</th>
              <th>Party / Details</th>
              <th class="num">Inward</th>
              <th class="num">Outward</th>
              <th class="num">Rate</th>
              <th class="num">Balance</th>
            </tr>
          </thead>
          <tbody>
            ${d.movements.length ? d.movements.map((m) => {
              const typeBadge = m.tx_type === "Purchase" ? "badge-green" : m.tx_type === "Parts Sale" ? "badge-blue" : m.tx_type === "Job Bill" ? "badge-purple" : "badge-amber";
              return `<tr>
                <td>${esc(m.date)}</td>
                <td><strong>${esc(m.ref_no)}</strong></td>
                <td><span class="badge ${typeBadge}">${esc(m.tx_type)}</span></td>
                <td>${esc(m.party_name || "-")}</td>
                <td class="num">${m.qty_in > 0 ? `<strong>+${m.qty_in}</strong>` : "-"}</td>
                <td class="num">${m.qty_out > 0 ? `<span style="color:var(--primary)">-${m.qty_out}</span>` : "-"}</td>
                <td class="num">₹${fmtMoney(m.rate)}</td>
                <td class="num"><strong>${m.running_stock}</strong></td>
              </tr>`;
            }).join("") : '<tr><td colspan="8" style="text-align:center;padding:16px;color:var(--muted)">No movement history recorded yet for this product.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
  `;
  openModal(`Part Stock Card — ${p.vProductCode}`, html, true);
};

/* ---------- Parts Sale Invoices ---------- */
async function renderPartsSales(container, page = 1, formType = "0", q = "", df = "", dt = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q, date_from: df, date_to: dt });
  if (formType !== "") qs.set("form_type", formType);
  const data = await api(`/api/parts/sales?${qs}`);
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Parts Sale Invoices &amp; Job Bills</h2><p>${fmtInt(data.total)} invoices found • Total Net: <strong>₹${fmtMoney(data.summary.net_total)}</strong> • Total GST: <strong>₹${fmtMoney(data.summary.tax_total)}</strong></p></div>
    </div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <select id="ps-ft">
          <option value="0" ${formType === "0" ? "selected" : ""}>Parts Counter Sales Only</option>
          <option value="" ${formType === "" ? "selected" : ""}>All Invoices (Parts + Job Bills)</option>
          <option value="1" ${formType === "1" ? "selected" : ""}>Workshop Job Bills Only</option>
        </select>
        <input type="search" id="ps-q" value="${esc(q)}" placeholder="Search Bill No, Customer, Mobile, Part No..." />
        <input type="date" id="ps-df" value="${esc(df)}" title="From Date" />
        <input type="date" id="ps-dt" value="${esc(dt)}" title="To Date" />
        <button class="btn btn-primary btn-sm" id="ps-btn">Filter Invoices</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Invoice No</th><th>Type</th><th>Bill Date</th><th>Customer / Party</th><th>Contact</th><th class="num">Taxable</th><th class="num">GST</th><th class="num">Net Amount</th><th>Action</th></tr></thead>
        <tbody>${data.items.map((s) => `<tr class="clickable" onclick="openPartsSaleModal(${s.iSaleID})">
          <td><strong>${esc(s.bill_no_full)}</strong></td>
          <td><span class="badge ${s.iFormType === 1 ? "badge-blue" : "badge-slate"}">${esc(s.bill_kind)}</span></td>
          <td>${esc(s.vSaleDate)}</td>
          <td><strong>${esc(s.customer_display)}</strong>${s.vRegnNo ? `<br><small style="color:var(--muted)">Regn: ${esc(s.vRegnNo)}</small>` : ""}</td>
          <td>${esc(s.mobile || "-")}</td>
          <td class="num">₹${fmtMoney(s.fGrossAmnt)}</td>
          <td class="num">₹${fmtMoney((s.fTSGSTAmnt || 0) + (s.fTCGSTAmnt || 0) + (s.fTIGSTAmnt || 0))}</td>
          <td class="num"><strong style="font-size:14px">₹${fmtMoney(s.fNetAmnt)}</strong></td>
          <td><button class="btn btn-secondary btn-sm" onclick="event.stopPropagation();openPartsSaleModal(${s.iSaleID})">View Tax Invoice</button></td>
        </tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "ps-page")}</div>`;
  const run = (p = 1) => renderPartsSales(container, p, document.getElementById("ps-ft").value, document.getElementById("ps-q").value, document.getElementById("ps-df").value, document.getElementById("ps-dt").value);
  document.getElementById("ps-btn").onclick = () => run(1);
  document.getElementById("ps-ft").onchange = () => run(1);
  document.getElementById("ps-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "ps-page", run);
}

window.openPartsSaleModal = async function (saleId) {
  const { head, items } = await api(`/api/parts/sales/${saleId}`);
  const html = `
    <div class="invoice-box">
      <div class="invoice-head">
        <div>
          <h3 style="margin:0">${esc(state.company?.vCompName || "SHANTI MOTORS")}</h3>
          <div style="font-size:12px;color:var(--muted)">${esc(state.company?.vCompAddressWorkshop || state.company?.vCompAddress || "")}</div>
          <div style="font-size:12px">GSTIN: <strong>${esc(state.company?.vGSTIN || "")}</strong></div>
        </div>
        <div style="text-align:right">
          <div class="badge badge-blue">${head.iFormType === 1 ? "JOB TAX INVOICE" : "PARTS TAX INVOICE"}</div>
          <div style="font-size:16px;font-weight:700;margin-top:6px">${esc(head.bill_no_full)}</div>
          <div style="font-size:12px">Date: ${esc(head.vSaleDate)}</div>
        </div>
      </div>
      <div class="kv-grid">
        <div class="kv-item"><strong>Billed To</strong>${esc(head.party_name || head.vCashPartyName || "Cash Customer")}<br>Mob: ${esc(head.party_mobile || head.vMobileNo || "")}<br>${esc(head.party_address || head.vAddress || "")}</div>
        <div class="kv-item"><strong>Vehicle / Staff</strong>Regn: ${esc(head.vRegnNo || "-")}<br>Chassis: ${esc(head.vChassisNo || "-")}<br>Mechanic: ${esc(head.mechanic_name || "-")}</div>
      </div>
      <table>
        <thead><tr><th>Code</th><th>Description</th><th>HSN</th><th class="num">Qty</th><th class="num">Rate</th><th class="num">Taxable</th><th class="num">GST</th><th class="num">Amount</th></tr></thead>
        <tbody>${items.map((it) => `<tr>
          <td><code>${esc(it.vProductCode || "")}</code></td>
          <td>${esc(it.vProductName || "")}</td>
          <td>${esc(it.vHSNCode || "")}</td>
          <td class="num">${it.fQty}</td>
          <td class="num">₹${fmtMoney(it.fRate)}</td>
          <td class="num">₹${fmtMoney(it.fTaxableAmnt)}</td>
          <td class="num">₹${fmtMoney((it.fSGSTAmnt || 0) + (it.fCGSTAmnt || 0) + (it.fIGSTAmnt || 0))}</td>
          <td class="num"><strong>₹${fmtMoney(it.fAmnt)}</strong></td>
        </tr>`).join("")}</tbody>
      </table>
      <div style="text-align:right;margin-top:14px">
        <div>Gross: ₹${fmtMoney(head.fGrossAmnt)} • Discount: ₹${fmtMoney(head.fDiscAmnt)} • GST: ₹${fmtMoney((head.fTSGSTAmnt || 0) + (head.fTCGSTAmnt || 0) + (head.fTIGSTAmnt || 0))}</div>
        <div style="font-size:18px;font-weight:800;margin-top:4px">Net Payable: ₹${fmtMoney(head.fNetAmnt)}</div>
      </div>
    </div>`;
  openModal(`Invoice ${head.bill_no_full}`, html, true);
};

async function renderPurchases(container, page = 1, q = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q });
  const data = await api(`/api/parts/purchases?${qs}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Purchase Bills</h2><p>${fmtInt(data.total)} purchase invoices</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar"><input type="search" id="pu-q" value="${esc(q)}" placeholder="Pur No, Supplier, Ref No..." /><button class="btn btn-primary btn-sm" id="pu-btn">Filter</button></div>
      <div class="table-wrap"><table>
        <thead><tr><th>Pur No</th><th>Date</th><th>Supplier</th><th>Ref No</th><th class="num">Taxable</th><th class="num">GST</th><th class="num">Net Amount</th></tr></thead>
        <tbody>${data.items.map((p) => `<tr class="clickable" onclick="openPurchaseModal(${p.iPurID})"><td><strong>${esc(p.vPurNo || p.vPurNoAuto)}</strong></td><td>${esc(p.vPurDate)}</td><td>${esc(p.supplier_name || "")}<br><small>${esc(p.supplier_gstin || "")}</small></td><td>${esc(p.vRefNo || "")}</td><td class="num">₹${fmtMoney(p.fGrossAmnt)}</td><td class="num">₹${fmtMoney((p.fTSGSTAmnt || 0) + (p.fTCGSTAmnt || 0) + (p.fTIGSTAmnt || 0))}</td><td class="num"><strong>₹${fmtMoney(p.fNetAmnt)}</strong></td></tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "pu-page")}</div>`;
  const run = (p = 1) => renderPurchases(container, p, document.getElementById("pu-q").value);
  document.getElementById("pu-btn").onclick = () => run(1);
  bindPagination(container, "pu-page", run);
}

window.openPurchaseModal = async function (purId) {
  const { head, items } = await api(`/api/parts/purchases/${purId}`);
  const html = `
    <div class="kv-grid">
      <div class="kv-item"><strong>Supplier</strong>${esc(head.supplier_name || "")}<br>${esc(head.supplier_gstin || "")}</div>
      <div class="kv-item"><strong>Bill Info</strong>No: ${esc(head.vPurNo || head.vPurNoAuto)} • Date: ${esc(head.vPurDate)}</div>
    </div>
    <table><thead><tr><th>Code</th><th>Item</th><th>HSN</th><th class="num">Qty</th><th class="num">Rate</th><th class="num">Amount</th></tr></thead>
    <tbody>${items.map((it) => `<tr><td><code>${esc(it.vProductCode || "")}</code></td><td>${esc(it.vProductName || "")}</td><td>${esc(it.vHSNCode || "")}</td><td class="num">${it.fQty}</td><td class="num">₹${fmtMoney(it.fRate)}</td><td class="num">₹${fmtMoney(it.fAmnt)}</td></tr>`).join("")}</tbody></table>
    <div style="text-align:right;margin-top:12px;font-weight:800;font-size:16px">Net: ₹${fmtMoney(head.fNetAmnt)}</div>`;
  openModal(`Purchase Bill ${head.vPurNo || head.iPurID}`, html, true);
};

/* ---------- Accounts & Ledgers ---------- */
async function renderLedgers(container, page = 1, scope = "parties", q = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, scope, page, page_size: 50, q });
  const data = await api(`/api/accounts/ledgers?${qs}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Ledgers &amp; Account Books</h2><p>${fmtInt(data.total)} accounts (click any row to open Account Book)</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <select id="lg-scope">
          <option value="parties" ${scope === "parties" ? "selected" : ""}>Customer &amp; Supplier Parties</option>
          <option value="cash_bank" ${scope === "cash_bank" ? "selected" : ""}>Cash &amp; Bank Accounts</option>
          <option value="non_zero" ${scope === "non_zero" ? "selected" : ""}>Non-Zero Balances Only</option>
          <option value="all" ${scope === "all" ? "selected" : ""}>All Ledgers</option>
        </select>
        <input type="search" id="lg-q" value="${esc(q)}" placeholder="Account Name, Code, Mobile, GSTIN..." />
        <button class="btn btn-primary btn-sm" id="lg-btn">Filter</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Account Name</th><th>Group</th><th>Mobile / GSTIN</th><th class="num">Closing Balance</th></tr></thead>
        <tbody>${data.items.map((l) => `<tr class="clickable" onclick="openLedgerModal(${l.iLedgerID})">
          <td><strong>${esc(l.vAcName)}</strong><br><small style="color:var(--muted)">${esc(l.vAddress || "")}</small></td>
          <td>${esc(l.vAcSubHeadName || "")}</td>
          <td>${esc(l.vMobileNo || "")}<br><small>${esc(l.vGSTIN || "")}</small></td>
          <td class="num"><strong>₹${fmtMoney(l.abs_balance)}</strong> ${l.dr_cr ? `<span class="badge ${l.dr_cr === "Dr" ? "badge-blue" : "badge-amber"}">${l.dr_cr}</span>` : ""}</td>
        </tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "lg-page")}</div>`;
  const run = (p = 1) => renderLedgers(container, p, document.getElementById("lg-scope").value, document.getElementById("lg-q").value);
  document.getElementById("lg-btn").onclick = () => run(1);
  document.getElementById("lg-scope").onchange = () => run(1);
  document.getElementById("lg-q").addEventListener("keydown", (e) => e.key === "Enter" && run(1));
  bindPagination(container, "lg-page", run);
}

window.openLedgerModal = async function (ledgerId) {
  const d = await api(`/api/accounts/ledgers/${ledgerId}/statement?year_id=${state.yearId}`);
  const html = `
    <div class="invoice-box">
      <div class="invoice-head">
        <div>
          <h3 style="margin:0">${esc(d.ledger.vAcName)}</h3>
          <div style="font-size:12px;color:var(--muted)">${esc(d.ledger.vAcSubHeadName || "")} • Mob: ${esc(d.ledger.vMobileNo || "-")} • GSTIN: ${esc(d.ledger.vGSTIN || "-")}</div>
        </div>
        <div style="text-align:right">
          <div>Opening: <strong>₹${fmtMoney(d.opening_balance)} ${d.opening_dr_cr}</strong></div>
          <div>Closing: <strong>₹${fmtMoney(d.closing_balance)} ${d.closing_dr_cr}</strong></div>
        </div>
      </div>
      <table>
        <thead><tr><th>Date</th><th>Source</th><th>Particulars</th><th class="num">Debit</th><th class="num">Credit</th><th class="num">Balance</th></tr></thead>
        <tbody>
          ${d.entries.map((e) => `<tr>
            <td>${esc(e.vVchrDate)}</td>
            <td><span class="badge badge-slate">${esc(e.vchr_from_label)}</span></td>
            <td><strong>${esc(e.particulars)}</strong>${e.vNarration ? `<br><small style="color:var(--muted)">${esc(e.vNarration)}</small>` : ""}</td>
            <td class="num">${e.debit ? `₹${fmtMoney(e.debit)}` : ""}</td>
            <td class="num">${e.credit ? `₹${fmtMoney(e.credit)}` : ""}</td>
            <td class="num">₹${fmtMoney(e.running_balance)} ${esc(e.running_dr_cr)}</td>
          </tr>`).join("")}
        </tbody>
      </table>
    </div>`;
  openModal(`Account Book — ${d.ledger.vAcName}`, html, true);
};

/* ---------- Day Book ---------- */
async function renderDayBook(container, targetDate = "", scope = "all") {
  container.innerHTML = `<div class="loading-state">Loading Day Book...</div>`;
  const qs = new URLSearchParams();
  if (targetDate) qs.set("date", targetDate);
  if (scope) qs.set("scope", scope);
  const data = await api(`/api/accounts/daybook?${qs}`);

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h2>Day Book (Daily Cash &amp; Bank Register)</h2>
        <p>Vouchers, receipts, payments and cash/bank balance movement for <strong>${esc(data.date)}</strong></p>
      </div>
      <div class="date-nav-bar">
        ${data.prev_date ? `<button class="btn btn-secondary btn-sm" id="db-prev" data-date="${esc(data.prev_date)}">&larr; ${esc(data.prev_date)}</button>` : ""}
        <input type="date" id="db-date-input" value="${esc(data.date)}" />
        <button class="btn btn-primary btn-sm" id="db-go-date">Go</button>
        ${data.next_date ? `<button class="btn btn-secondary btn-sm" id="db-next" data-date="${esc(data.next_date)}">${esc(data.next_date)} &rarr;</button>` : ""}
        <button class="btn btn-ghost btn-sm" id="db-today">Latest</button>
      </div>
    </div>

    <div class="daybook-balance-grid">
      <div class="daybook-card">
        <div class="daybook-card-title">Opening Cash In Hand</div>
        <div class="daybook-card-main">₹${fmtMoney(data.opening_cash)}</div>
        <div class="daybook-card-sub">Inflow: +₹${fmtMoney(data.day_cash_in)} • Outflow: -₹${fmtMoney(data.day_cash_out)}</div>
      </div>
      <div class="daybook-card" style="border-left: 4px solid var(--success)">
        <div class="daybook-card-title">Closing Cash In Hand</div>
        <div class="daybook-card-main" style="color:var(--success)">₹${fmtMoney(data.closing_cash)}</div>
        <div class="daybook-card-sub">Net Cash Movement: ₹${fmtMoney(data.closing_cash - data.opening_cash)}</div>
      </div>
      <div class="daybook-card">
        <div class="daybook-card-title">Opening Bank Balance</div>
        <div class="daybook-card-main">₹${fmtMoney(data.opening_bank)}</div>
        <div class="daybook-card-sub">Inflow: +₹${fmtMoney(data.day_bank_in)} • Outflow: -₹${fmtMoney(data.day_bank_out)}</div>
      </div>
      <div class="daybook-card" style="border-left: 4px solid var(--accent)">
        <div class="daybook-card-title">Closing Bank Balance</div>
        <div class="daybook-card-main" style="color:var(--accent)">₹${fmtMoney(data.closing_bank)}</div>
        <div class="daybook-card-sub">Net Bank Movement: ₹${fmtMoney(data.closing_bank - data.opening_bank)}</div>
      </div>
    </div>

    <div class="card">
      <div class="card-body">
        <div class="toolbar">
          <select id="db-scope">
            <option value="all" ${scope === "all" ? "selected" : ""}>All Vouchers (${data.vouchers_count})</option>
            <option value="cash" ${scope === "cash" ? "selected" : ""}>Cash Transactions Only</option>
            <option value="bank" ${scope === "bank" ? "selected" : ""}>Bank Transactions Only</option>
            <option value="receipts" ${scope === "receipts" ? "selected" : ""}>Receipts (Cr)</option>
            <option value="payments" ${scope === "payments" ? "selected" : ""}>Payments (Dr)</option>
            <option value="journal" ${scope === "journal" ? "selected" : ""}>Journal / Contra Only</option>
          </select>
          <div style="margin-left:auto;font-weight:700">
            Total Debit: ₹${fmtMoney(data.total_debit)} • Total Credit: ₹${fmtMoney(data.total_credit)}
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Bill No</th>
                <th>Type</th>
                <th>Party Name</th>
                <th class="num">Total Amount</th>
              </tr>
            </thead>
            <tbody>
              ${data.vouchers.length ? data.vouchers.map((v) => {
                const typeCls = v.voucher_type === 1 ? "badge-green" : v.voucher_type === 0 ? "badge-amber" : "badge-slate";
                const onClick = v.open_kind === "sale" && v.bill_id
                  ? `openPartsSaleModal(${v.bill_id})`
                  : v.open_kind === "purchase" && v.bill_id
                  ? `openPurchaseModal(${v.bill_id})`
                  : `openVoucherModal(${v.voucher_id})`;
                return `<tr class="clickable" onclick="${onClick}">
                  <td><strong>${esc(v.bill_no || v.voucher_no)}</strong></td>
                  <td><span class="badge ${typeCls}">${esc(v.voucher_from_label || v.voucher_type_label)}</span></td>
                  <td><strong>${esc(v.party_name || "-")}</strong></td>
                  <td class="num"><strong style="font-size:14px">₹${fmtMoney(v.amount)}</strong></td>
                </tr>`;
              }).join("") : '<tr><td colspan="4" style="text-align:center;padding:24px;color:var(--muted)">No transactions recorded on this day.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  if (document.getElementById("db-prev")) {
    document.getElementById("db-prev").onclick = (e) => renderDayBook(container, e.currentTarget.dataset.date, scope);
  }
  if (document.getElementById("db-next")) {
    document.getElementById("db-next").onclick = (e) => renderDayBook(container, e.currentTarget.dataset.date, scope);
  }
  document.getElementById("db-go-date").onclick = () => {
    const val = document.getElementById("db-date-input").value;
    if (val) renderDayBook(container, val, scope);
  };
  document.getElementById("db-today").onclick = () => renderDayBook(container, "", scope);
  document.getElementById("db-scope").onchange = (e) => renderDayBook(container, data.date, e.target.value);
}

async function renderVouchers(container, page = 1, vchrType = "", q = "") {
  const qs = new URLSearchParams({ year_id: state.yearId, page, page_size: 50, q });
  if (vchrType !== "") qs.set("vchr_type", vchrType);
  const data = await api(`/api/accounts/vouchers?${qs}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Day Book &amp; Voucher Register</h2><p>${fmtInt(data.total)} vouchers</p></div></div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <select id="vc-type">
          <option value="" ${vchrType === "" ? "selected" : ""}>All Voucher Types</option>
          <option value="0" ${vchrType === "0" ? "selected" : ""}>Payment</option>
          <option value="1" ${vchrType === "1" ? "selected" : ""}>Receipt</option>
          <option value="2" ${vchrType === "2" ? "selected" : ""}>Contra</option>
          <option value="3" ${vchrType === "3" ? "selected" : ""}>Journal</option>
        </select>
        <input type="search" id="vc-q" value="${esc(q)}" placeholder="Voucher No, Ledger, Remarks..." />
        <button class="btn btn-primary btn-sm" id="vc-btn">Filter</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Vchr No</th><th>Date</th><th>Type</th><th>Source</th><th>Ledgers / Remarks</th><th class="num">Amount</th></tr></thead>
        <tbody>${data.items.map((v) => `<tr class="clickable" onclick="openVoucherModal(${v.iVchrID})">
          <td><strong>${esc(v.vVchrNo)}</strong></td>
          <td>${esc(v.vVchrDate)}</td>
          <td><span class="badge badge-slate">${esc(v.vchr_type_label)}</span></td>
          <td>${esc(v.vchr_from_label)}</td>
          <td>${esc(v.ledgers_summary || "")}<br><small style="color:var(--muted)">${esc(v.vRemarks || "")}</small></td>
          <td class="num"><strong>₹${fmtMoney(v.amount)}</strong></td>
        </tr>`).join("")}</tbody>
      </table></div>
    </div>${renderPaginationHtml(data.page, data.page_size, data.total, "vc-page")}</div>`;
  const run = (p = 1) => renderVouchers(container, p, document.getElementById("vc-type").value, document.getElementById("vc-q").value);
  document.getElementById("vc-btn").onclick = () => run(1);
  document.getElementById("vc-type").onchange = () => run(1);
  bindPagination(container, "vc-page", run);
}

window.openVoucherModal = async function (vchrId) {
  const { head, lines } = await api(`/api/accounts/vouchers/${vchrId}`);
  const html = `
    <p><strong>${esc(head.vchr_type_label)}</strong> #${esc(head.vVchrNo)} • Date: ${esc(head.vVchrDate)} • Source: ${esc(head.vchr_from_label)}</p>
    <p>${esc(head.vRemarks || "")}</p>
    <table><thead><tr><th>Ledger</th><th>Narration</th><th>Dr/Cr</th><th class="num">Amount</th></tr></thead>
    <tbody>${lines.map((l) => `<tr><td><strong>${esc(l.vAcName || "")}</strong></td><td>${esc(l.vNarration || "")}</td><td><span class="badge ${l.dr_cr === "Dr" ? "badge-blue" : "badge-amber"}">${l.dr_cr}</span></td><td class="num">₹${fmtMoney(l.fAmnt)}</td></tr>`).join("")}</tbody></table>`;
  openModal(`Voucher #${head.vVchrNo}`, html, true);
};

/* ---------- Reports ---------- */
async function renderOutstanding(container, side = "receivable", q = "") {
  const data = await api(`/api/reports/outstanding?year_id=${state.yearId}&side=${side}&q=${encodeURIComponent(q)}`);
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Party-wise Outstanding</h2><p>Total ${side === "receivable" ? "Receivable (Dr)" : "Payable (Cr)"}: ₹${fmtMoney(data.total_amount)}</p></div>
    </div>
    <div class="card"><div class="card-body">
      <div class="toolbar">
        <select id="os-side">
          <option value="receivable" ${side === "receivable" ? "selected" : ""}>Receivables (Dr)</option>
          <option value="payable" ${side === "payable" ? "selected" : ""}>Payables (Cr)</option>
        </select>
        <input type="search" id="os-q" value="${esc(q)}" placeholder="Party Name, Mobile..." />
        <button class="btn btn-primary btn-sm" id="os-btn">Filter</button>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Party Name</th><th>Mobile</th><th>Group</th><th class="num">Outstanding</th></tr></thead>
        <tbody>${data.items.map((r) => `<tr class="clickable" onclick="openLedgerModal(${r.iLedgerID})"><td><strong>${esc(r.vAcName)}</strong></td><td>${esc(r.vMobileNo || "")}</td><td>${esc(r.vAcSubHeadName || "")}</td><td class="num"><strong>₹${fmtMoney(r.amount)}</strong> <span class="badge ${r.dr_cr === "Dr" ? "badge-blue" : "badge-amber"}">${r.dr_cr}</span></td></tr>`).join("")}</tbody>
      </table></div>
    </div></div>`;
  const run = () => renderOutstanding(container, document.getElementById("os-side").value, document.getElementById("os-q").value);
  document.getElementById("os-btn").onclick = run;
  document.getElementById("os-side").onchange = run;
}

async function renderGstReport(container) {
  const d = await api(`/api/reports/gst-summary?year_id=${state.yearId}`);
  const rows = [
    ["Vehicle Sales (Showroom)", d.vehicle_sales],
    ["Parts & Workshop Job Sales", d.parts_and_job_sales],
    ["Purchases (Inward)", d.purchases],
  ];
  container.innerHTML = `
    <div class="page-header"><div><h2>GST Summary &amp; GSTR-1 Overview</h2><p>Taxable, CGST, SGST, IGST &amp; HSN breakdown</p></div></div>
    <div class="card"><div class="card-header"><h3>GST Register Summary</h3></div><div class="table-wrap"><table>
      <thead><tr><th>Stream</th><th class="num">Bills</th><th class="num">Taxable</th><th class="num">SGST</th><th class="num">CGST</th><th class="num">IGST</th><th class="num">Net</th></tr></thead>
      <tbody>${rows.map(([lbl, r]) => `<tr><td><strong>${esc(lbl)}</strong></td><td class="num">${fmtInt(r.bills)}</td><td class="num">₹${fmtMoney(r.taxable)}</td><td class="num">₹${fmtMoney(r.sgst)}</td><td class="num">₹${fmtMoney(r.cgst)}</td><td class="num">₹${fmtMoney(r.igst)}</td><td class="num"><strong>₹${fmtMoney(r.net)}</strong></td></tr>`).join("")}</tbody>
    </table></div></div>
    <div class="grid-2">
      <div class="card"><div class="card-header"><h3>Top HSN Summary (Parts &amp; Service)</h3></div><div class="table-wrap"><table>
        <thead><tr><th>HSN</th><th class="num">Qty</th><th class="num">Taxable</th><th class="num">GST</th><th class="num">Total</th></tr></thead>
        <tbody>${d.hsn_summary.map((h) => `<tr><td><code>${esc(h.hsn)}</code></td><td class="num">${fmtInt(h.qty)}</td><td class="num">₹${fmtMoney(h.taxable)}</td><td class="num">₹${fmtMoney((h.sgst || 0) + (h.cgst || 0) + (h.igst || 0))}</td><td class="num">₹${fmtMoney(h.total)}</td></tr>`).join("")}</tbody>
      </table></div></div>
      <div class="card"><div class="card-header"><h3>GSTR-1 B2B Parties (GSTIN)</h3></div><div class="table-wrap"><table>
        <thead><tr><th>GSTIN</th><th>Party</th><th class="num">Inv</th><th class="num">Net</th></tr></thead>
        <tbody>${d.b2b_parties.map((p) => `<tr><td><code>${esc(p.vGSTIN)}</code></td><td>${esc(p.vAcName)}</td><td class="num">${p.invoices}</td><td class="num">₹${fmtMoney(p.net)}</td></tr>`).join("")}</tbody>
      </table></div></div>
    </div>`;
}

async function renderJobRegister(container) {
  const data = await api(`/api/reports/job-register?year_id=${state.yearId}`);
  container.innerHTML = `
    <div class="page-header">
      <div><h2>Job Register (Oil / Labour / Parts Split)</h2><p>Latest ${data.items.length} job cards</p></div>
      <button class="btn btn-secondary btn-sm" id="jr-csv">Export CSV</button>
    </div>
    <div class="card"><div class="table-wrap"><table>
      <thead><tr><th>Job No</th><th>Date</th><th>Customer</th><th>Model / Regn</th><th>Mechanic</th><th>Bill No</th><th class="num">Oil</th><th class="num">Labour</th><th class="num">Parts</th><th class="num">Net</th></tr></thead>
      <tbody>${data.items.map((r) => `<tr class="clickable" onclick="openJobModal(${r.iJobServiceID})"><td><strong>${esc(r.job_no_full)}</strong></td><td>${esc(r.vJobDate)}</td><td>${esc(r.vAcName || "")}</td><td>${esc(r.vProductName || "")} <small>${esc(r.vRegistrationNo || "")}</small></td><td>${esc(r.mechanic_name || "-")}</td><td>${esc(r.bill_no_full || "-")}</td><td class="num">₹${fmtMoney(r.oil_amount)}</td><td class="num">₹${fmtMoney(r.labour_amount)}</td><td class="num">₹${fmtMoney(r.parts_amount)}</td><td class="num"><strong>₹${fmtMoney(r.net_amount)}</strong></td></tr>`).join("")}</tbody>
    </table></div></div>`;
  document.getElementById("jr-csv").onclick = () =>
    exportCsv(
      "job_register.csv",
      ["JobNo", "Date", "Customer", "Regn", "Mechanic", "BillNo", "Oil", "Labour", "Parts", "Net"],
      data.items.map((r) => [r.job_no_full, r.vJobDate, r.vAcName, r.vRegistrationNo, r.mechanic_name, r.bill_no_full, r.oil_amount, r.labour_amount, r.parts_amount, r.net_amount])
    );
}

async function renderTrialBalance(container) {
  const d = await api(`/api/reports/trial-balance?year_id=${state.yearId}`);
  container.innerHTML = `
    <div class="page-header"><div><h2>Trial Balance Summary</h2><p>Debit ₹${fmtMoney(d.total_debit)} • Credit ₹${fmtMoney(d.total_credit)}</p></div></div>
    <div class="card"><div class="table-wrap"><table>
      <thead><tr><th>Main Head</th><th>Sub Head</th><th class="num">Ledgers</th><th class="num">Debit</th><th class="num">Credit</th></tr></thead>
      <tbody>${d.groups.map((g) => `<tr><td>${esc(g.vAcMainHeadName || "")}</td><td><strong>${esc(g.vAcSubHeadName || "")}</strong></td><td class="num">${g.ledger_count}</td><td class="num">${g.debit ? `₹${fmtMoney(g.debit)}` : ""}</td><td class="num">${g.credit ? `₹${fmtMoney(g.credit)}` : ""}</td></tr>`).join("")}</tbody>
    </table></div></div>`;
}

async function renderModulesMap(container) {
  const { forms } = await api("/api/reports/forms");
  const liveCount = forms.filter((f) => f.web_view).length;
  container.innerHTML = `
    <div class="page-header"><div><h2>AutoWheel Module Map (${forms.length} Forms &amp; Reports)</h2><p>${liveCount} mapped to Phase 1 Cloud Web screens • Remaining forms roll out in upcoming phases</p></div></div>
    <div class="card"><div class="table-wrap"><table>
      <thead><tr><th>ID</th><th>Module Name</th><th>Kind</th><th>Section</th><th>Your Access</th><th>Web Status</th></tr></thead>
      <tbody>${forms.map((f) => `<tr>
        <td>${f.form_id}</td>
        <td><strong>${esc(f.name)}</strong></td>
        <td>${esc(f.kind)}</td>
        <td>${esc(f.module)}</td>
        <td>${f.can_view ? '<span class="badge badge-green">Allowed</span>' : '<span class="badge badge-red">Restricted</span>'}</td>
        <td>${f.web_view ? `<button class="btn btn-secondary btn-sm" onclick="navigate('${f.web_view}')">Open</button>` : '<span class="badge badge-slate">Next Phase</span>'}</td>
      </tr>`).join("")}</tbody>
    </table></div></div>`;
}

/* ---------- Pagination & Global Search ---------- */
function renderPaginationHtml(page, pageSize, total, idPrefix) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  return `<div class="pagination">
    <span>Showing page <strong>${page}</strong> of <strong>${totalPages}</strong> (${fmtInt(total)} records)</span>
    <div style="display:flex;gap:8px">
      <button class="btn btn-secondary btn-sm" id="${idPrefix}-prev" ${page <= 1 ? "disabled" : ""}>Previous</button>
      <button class="btn btn-secondary btn-sm" id="${idPrefix}-next" ${page >= totalPages ? "disabled" : ""}>Next</button>
    </div>
  </div>`;
}

function bindPagination(container, idPrefix, onPage) {
  const prev = container.querySelector(`#${idPrefix}-prev`);
  const next = container.querySelector(`#${idPrefix}-next`);
  const pageMatch = container.querySelector(".pagination strong")?.textContent;
  const cur = Number(pageMatch || 1);
  if (prev) prev.onclick = () => cur > 1 && onPage(cur - 1);
  if (next) next.onclick = () => onPage(cur + 1);
}

let searchTimer = null;
function initGlobalSearch() {
  const input = document.getElementById("global-search-input");
  const box = document.getElementById("global-search-results");
  input.addEventListener("input", () => {
    clearTimeout(searchTimer);
    const val = input.value.trim();
    if (val.length < 2) {
      box.classList.add("hidden");
      return;
    }
    searchTimer = setTimeout(async () => {
      try {
        const res = await api(`/api/search?q=${encodeURIComponent(val)}`);
        let html = "";
        if (res.chassis.length) {
          html += `<div class="search-group-title">Vehicles / Chassis</div>`;
          html += res.chassis.map((c) => `<div class="search-hit" data-act="history" data-q="${esc(c.vChassisNo)}"><span><strong>${esc(c.vChassisNo)}</strong> • ${esc(c.vRegistrationNo || "No Regn")}</span><small>${esc(c.vProductName || "")}</small></div>`).join("");
        }
        if (res.jobs.length) {
          html += `<div class="search-group-title">Workshop Jobs</div>`;
          html += res.jobs.map((j) => `<div class="search-hit" data-act="job" data-id="${j.iJobServiceID}"><span><strong>${esc(j.job_no_full)}</strong> • ${esc(j.customer_name || "")}</span><small>${esc(j.vRegistrationNo || j.vChassisNo || "")}</small></div>`).join("");
        }
        if (res.ledgers.length) {
          html += `<div class="search-group-title">Ledgers / Customers</div>`;
          html += res.ledgers.map((l) => `<div class="search-hit" data-act="ledger" data-id="${l.iLedgerID}"><span><strong>${esc(l.vAcName)}</strong></span><small>${esc(l.vMobileNo || "")}</small></div>`).join("");
        }
        if (res.products.length) {
          html += `<div class="search-group-title">Parts / Products</div>`;
          html += res.products.map((p) => `<div class="search-hit" data-act="part" data-q="${esc(p.vProductCode)}"><span><strong>${esc(p.vProductCode)}</strong> • ${esc(p.vProductName)}</span><small>Stock: ${p.stock}</small></div>`).join("");
        }
        if (!html) html = `<div style="padding:10px;color:var(--muted)">No matches found.</div>`;
        box.innerHTML = html;
        box.classList.remove("hidden");
        box.querySelectorAll(".search-hit").forEach((el) => {
          el.onclick = () => {
            box.classList.add("hidden");
            const act = el.dataset.act;
            if (act === "job") openJobModal(el.dataset.id);
            else if (act === "ledger") openLedgerModal(el.dataset.id);
            else if (act === "history") navigate("workshop-history", { q: el.dataset.q });
            else if (act === "part") navigate("parts-catalog");
          };
        });
      } catch (_) {}
    }, 260);
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-box")) box.classList.add("hidden");
  });
}

/* ---------- Bootstrap & Events ---------- */
async function bootstrapApp() {
  const data = await api("/api/meta/bootstrap");
  state.user = data.user;
  state.company = data.company;
  state.finYears = data.fin_years || [];
  state.yearId = data.default_year_id || 8;
  state.lastSyncedAt = data.last_synced_at;

  document.getElementById("company-name").textContent = state.company?.vCompName || "SHANTI MOTORS";
  document.getElementById("company-meta").textContent = `Dlr ${state.company?.vDlrCode || ""} • ${state.company?.vGSTIN || ""}`;
  document.getElementById("user-display-name").textContent = state.user.emp_name || state.user.username;
  document.getElementById("user-role-label").textContent = state.user.designation || "User";
  document.getElementById("user-avatar").textContent = (state.user.username || "A").slice(0, 1).toUpperCase();
  document.getElementById("sync-status").textContent = state.lastSyncedAt ? `Synced: ${state.lastSyncedAt}` : "Not synced yet";

  const fySel = document.getElementById("finyear-select");
  fySel.innerHTML = state.finYears
    .map((fy) => `<option value="${fy.iFinYearID}" ${fy.iFinYearID === state.yearId ? "selected" : ""}>${esc(fy.vStartDate)} – ${esc(fy.vEndDate)}</option>`)
    .join("");
  fySel.onchange = () => {
    state.yearId = Number(fySel.value);
    renderCurrentRoute();
  };

  showApp();
  navigate("parts-sales");
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errBox = document.getElementById("login-error");
  errBox.classList.add("hidden");
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  try {
    await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    await bootstrapApp();
  } catch (err) {
    errBox.textContent = err.message;
    errBox.classList.remove("hidden");
  }
});

document.getElementById("logout-btn").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" }).catch(() => {});
  showLogin();
});

document.getElementById("modal-close-btn").onclick = closeModal;
document.getElementById("modal-print-btn").onclick = () => window.print();
document.getElementById("modal-backdrop").addEventListener("click", (e) => {
  if (e.target.id === "modal-backdrop") closeModal();
});

document.getElementById("menu-toggle-btn").onclick = () => document.getElementById("sidebar").classList.add("open");
document.getElementById("close-sidebar-btn").onclick = () => document.getElementById("sidebar").classList.remove("open");

initGlobalSearch();

(async function init() {
  try {
    const h = await fetch("/api/health").then((r) => r.json());
    if (h.company) {
      document.getElementById("login-company-subtitle").textContent = `${h.company} • Dealership & Workshop Portal`;
    }
  } catch (_) {}

  try {
    await bootstrapApp();
  } catch (_) {
    showLogin();
  }
})();
