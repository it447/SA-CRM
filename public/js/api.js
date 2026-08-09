async function api(path, options) {
  const opts = Object.assign({ credentials: "same-origin" }, options || {});
  opts.headers = Object.assign({}, opts.headers || {});
  if (opts.body && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
    opts.headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, opts);
  if (res.status === 401) {
    window.location.href = "/login.html";
    throw new Error("unauthorized");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = new Error(data.error || `request failed (${res.status})`);
    error.data = data;
    throw error;
  }
  return data;
}

let CURRENT_USER = null;

function applyStoredTheme() {
  document.body.classList.toggle("light-mode", localStorage.getItem("theme") === "light");
}

async function renderNav(active) {
  const status = await api("/api/auth/status");
  CURRENT_USER = status.user;

  const links = [
    ["/index.html", "Dashboard"],
    ["/contacts.html", "Contacts"],
    ["/companies.html", "Companies"],
    ["/deals.html", "Deals"],
    ["/lists.html", "Lists"],
    ["/reports.html", "Reports"],
  ];
  if (CURRENT_USER.role === "admin") {
    links.push(["/settings.html", "Settings"]);
  }

  const el = document.getElementById("sidebar");
  if (!el) return CURRENT_USER;
  el.innerHTML = `
    <div class="sidebar-brand">
      <div class="brand-s">S</div>
      <div class="brand-name">Scale Army<br>CRM</div>
    </div>
    <nav class="sidebar-nav">
      ${links
        .map(
          ([href, label]) =>
            `<a href="${href}" class="nav-item${href === active ? " active" : ""}">${label}</a>`
        )
        .join("")}
    </nav>
    <div class="sidebar-footer">
      <label class="toggle" title="Toggle light/dark mode">
        <input type="checkbox" id="theme-toggle">
        <span class="toggle-slider"></span>
      </label>
      <button id="logout-btn" class="nav-item" type="button">Log out</button>
    </div>`;

  document.getElementById("logout-btn").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login.html";
  });

  const themeToggle = document.getElementById("theme-toggle");
  themeToggle.checked = document.body.classList.contains("light-mode");
  themeToggle.addEventListener("change", () => {
    document.body.classList.toggle("light-mode", themeToggle.checked);
    localStorage.setItem("theme", themeToggle.checked ? "light" : "dark");
  });

  return CURRENT_USER;
}

function escapeHtml(str) {
  return String(str == null ? "" : str).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));
}

function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

function fmtDateOnly(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString();
}

function fmtMoney(amount) {
  if (amount == null || amount === "") return "";
  return Number(amount).toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 0 });
}

function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

function openModal(innerHtml) {
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  backdrop.innerHTML = `<div class="card modal">${innerHtml}</div>`;
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) closeModal();
  });
  document.body.appendChild(backdrop);
  return backdrop;
}

function closeModal() {
  document.querySelectorAll(".modal-backdrop").forEach((el) => el.remove());
}

function fullName(obj, firstKey, lastKey) {
  return [obj[firstKey], obj[lastKey]].filter(Boolean).join(" ") || "(no name)";
}

/** Simple client-side sortable/filterable table state helper. Pages own
    their own render() function; this just tracks sort column/direction and
    toggles it on header click. */
function makeSortState(defaultKey, defaultDir = "asc") {
  return { key: defaultKey, dir: defaultDir };
}

function sortRows(rows, state, accessor) {
  const sorted = [...rows].sort((a, b) => {
    const av = accessor(a, state.key);
    const bv = accessor(b, state.key);
    if (av == null && bv == null) return 0;
    if (av == null) return 1;
    if (bv == null) return -1;
    if (typeof av === "number" && typeof bv === "number") return av - bv;
    return String(av).localeCompare(String(bv));
  });
  return state.dir === "desc" ? sorted.reverse() : sorted;
}

/** Custom-property field rendering shared by contacts/companies/deals forms.
    `definitions` is the property_definitions rows for that object_type;
    `values` is the record's existing custom_properties (or {} for a new one). */
function renderCustomPropsFields(definitions, values) {
  values = values || {};
  if (!definitions.length) return "";
  return (
    `<div class="custom-props-list">` +
    definitions
      .map((def) => {
        const val = values[def.field_key];
        const name = `cp__${def.field_key}`;
        let input;
        if (def.field_type === "boolean") {
          input = `<label style="display:flex;align-items:center;gap:0.5rem;margin-top:0.3rem">
            <input type="checkbox" name="${name}" style="width:auto" ${val ? "checked" : ""}> ${escapeHtml(def.field_label)}
          </label>`;
          return `<div class="field">${input}</div>`;
        }
        if (def.field_type === "dropdown") {
          const options = (def.dropdown_options || [])
            .map((o) => `<option value="${escapeHtml(o)}" ${val === o ? "selected" : ""}>${escapeHtml(o)}</option>`)
            .join("");
          input = `<select name="${name}"><option value="">--</option>${options}</select>`;
        } else if (def.field_type === "number") {
          input = `<input type="number" name="${name}" value="${val != null ? escapeHtml(val) : ""}">`;
        } else if (def.field_type === "date") {
          input = `<input type="date" name="${name}" value="${val ? escapeHtml(val) : ""}">`;
        } else {
          input = `<input type="text" name="${name}" value="${val != null ? escapeHtml(val) : ""}">`;
        }
        return `<div class="field"><label>${escapeHtml(def.field_label)}</label>${input}</div>`;
      })
      .join("") +
    `</div>`
  );
}

function collectCustomPropsFromForm(definitions, formEl) {
  const out = {};
  definitions.forEach((def) => {
    const el = formEl.querySelector(`[name="cp__${def.field_key}"]`);
    if (!el) return;
    if (def.field_type === "boolean") {
      out[def.field_key] = el.checked;
    } else if (def.field_type === "number") {
      out[def.field_key] = el.value === "" ? null : Number(el.value);
    } else {
      out[def.field_key] = el.value || null;
    }
  });
  return out;
}

/** Renders a visible error card at the top of the page's main container.
    Used as a fallback when a page's initial load() fails, so a backend
    error (e.g. a migration that hasn't been run yet) shows something
    instead of silently leaving the page blank with only a console error. */
function showPageError(err) {
  const container = document.querySelector(".container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = "error";
  el.style.marginBottom = "1.5rem";
  el.textContent = `Something went wrong loading this page (${err.data?.error || err.message}). Try refreshing - if it keeps happening, check that all database migrations have been run.`;
  container.prepend(el);
}

function slugify(str) {
  return String(str || "")
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

/** Minimal RFC4180-ish CSV parser: handles quoted fields (with embedded
    commas/newlines) and "" as an escaped quote. Returns an array of objects
    keyed by the header row. Good enough for HubSpot-style exports without
    pulling in a library, matching the no-build-step approach everywhere else. */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += c;
      }
      continue;
    }
    if (c === '"') {
      inQuotes = true;
    } else if (c === ",") {
      row.push(field);
      field = "";
    } else if (c === "\r") {
      // skip - \n (or end of field) handles the row break
    } else if (c === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += c;
    }
  }
  if (field.length || row.length) {
    row.push(field);
    rows.push(row);
  }
  if (!rows.length) return [];
  const headers = rows[0].map((h) => h.trim());
  return rows
    .slice(1)
    .filter((r) => r.some((v) => v.trim() !== ""))
    .map((r) => {
      const obj = {};
      headers.forEach((h, idx) => (obj[h] = (r[idx] ?? "").trim()));
      return obj;
    });
}

function wireSortHeaders(tableEl, state, onSort) {
  tableEl.querySelectorAll("th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.getAttribute("data-sort");
      if (state.key === key) {
        state.dir = state.dir === "asc" ? "desc" : "asc";
      } else {
        state.key = key;
        state.dir = "asc";
      }
      onSort();
    });
  });
}
