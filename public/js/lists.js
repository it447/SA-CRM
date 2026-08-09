/** Dynamic-list filter builder, shared by lists.html (create modal) and
    list.html (edit filters). Mirrors the field/operator rules enforced
    server-side in api/_lib/models.py::build_filter_where - this is only for
    building a sensible UI, the server re-validates everything regardless. */

const STANDARD_FILTER_FIELDS = {
  contact: [
    { key: "email", label: "Email", type: "text" },
    { key: "firstname", label: "First name", type: "text" },
    { key: "lastname", label: "Last name", type: "text" },
    { key: "phone", label: "Phone", type: "text" },
    { key: "source", label: "Source", type: "text" },
    { key: "created_at", label: "Created date", type: "date" },
  ],
  company: [
    { key: "name", label: "Name", type: "text" },
    { key: "domain", label: "Domain", type: "text" },
    { key: "created_at", label: "Created date", type: "date" },
  ],
};

const FILTER_OPERATORS_BY_TYPE = {
  text: [["equals", "is"], ["not_equals", "is not"], ["contains", "contains"], ["is_set", "is known"], ["is_not_set", "is unknown"]],
  number: [["equals", "="], ["not_equals", "!="], ["gt", ">"], ["gte", ">="], ["lt", "<"], ["lte", "<="], ["is_set", "is known"], ["is_not_set", "is unknown"]],
  date: [["equals", "on"], ["gt", "after"], ["gte", "on or after"], ["lt", "before"], ["lte", "on or before"], ["is_set", "is known"], ["is_not_set", "is unknown"]],
  boolean: [["equals", "is"], ["is_set", "is known"], ["is_not_set", "is unknown"]],
  dropdown: [["equals", "is"], ["not_equals", "is not"], ["is_set", "is known"], ["is_not_set", "is unknown"]],
};

function filterFieldOptions(objectType, propDefs) {
  const standard = STANDARD_FILTER_FIELDS[objectType].map((f) => ({ key: f.key, label: f.label, type: f.type }));
  const custom = (propDefs || [])
    .filter((d) => d.object_type === objectType)
    .map((d) => ({ key: d.field_key, label: d.field_label, type: d.field_type, options: d.dropdown_options }));
  return standard.concat(custom);
}

function _filterValueInputHtml(field, rule) {
  if (["is_set", "is_not_set"].includes(rule.operator)) return `<div></div>`;
  if (field.type === "boolean") {
    return `<select class="filter-value">
      <option value="true" ${String(rule.value) === "true" ? "selected" : ""}>True</option>
      <option value="false" ${String(rule.value) === "false" ? "selected" : ""}>False</option>
    </select>`;
  }
  if (field.type === "dropdown" && field.options) {
    const opts = field.options.map((o) => `<option value="${escapeHtml(o)}" ${rule.value === o ? "selected" : ""}>${escapeHtml(o)}</option>`).join("");
    return `<select class="filter-value"><option value="">--</option>${opts}</select>`;
  }
  if (field.type === "date") return `<input type="date" class="filter-value" value="${escapeHtml(rule.value || "")}">`;
  if (field.type === "number") return `<input type="number" class="filter-value" value="${rule.value != null ? escapeHtml(rule.value) : ""}">`;
  return `<input type="text" class="filter-value" value="${escapeHtml(rule.value || "")}">`;
}

function _filterRuleRowHtml(fields, rule, i) {
  const field = fields.find((f) => f.key === rule.field) || fields[0];
  const ops = FILTER_OPERATORS_BY_TYPE[field ? field.type : "text"];
  return `<div class="row filter-rule" data-index="${i}" style="margin-bottom:0.6rem;align-items:flex-start;gap:0.5rem">
    <select class="filter-field">${fields.map((f) => `<option value="${f.key}" ${f.key === rule.field ? "selected" : ""}>${escapeHtml(f.label)}</option>`).join("")}</select>
    <select class="filter-operator">${ops.map(([val, label]) => `<option value="${val}" ${val === rule.operator ? "selected" : ""}>${escapeHtml(label)}</option>`).join("")}</select>
    ${_filterValueInputHtml(field || fields[0], rule)}
    <button type="button" class="btn small danger remove-filter-rule" style="flex:0">&times;</button>
  </div>`;
}

/** Wires a filter builder into `container` for the given rules array
    (mutated in place). fields is the result of filterFieldOptions(). Call
    renderFilterBuilder(container, fields, rules) again any time
    `objectType` changes. */
function renderFilterBuilder(container, fields, rules) {
  if (!rules.length) rules.push({ field: fields[0].key, operator: "equals", value: "" });
  container.innerHTML =
    rules.map((rule, i) => _filterRuleRowHtml(fields, rule, i)).join("") +
    `<button type="button" class="btn small secondary" id="add-filter-rule">+ Add filter</button>`;

  container.querySelectorAll(".filter-rule").forEach((row) => {
    const i = Number(row.getAttribute("data-index"));
    row.querySelector(".filter-field").addEventListener("change", (e) => {
      const field = fields.find((f) => f.key === e.target.value) || fields[0];
      rules[i] = { field: field.key, operator: "equals", value: "" };
      renderFilterBuilder(container, fields, rules);
    });
    row.querySelector(".filter-operator").addEventListener("change", (e) => {
      rules[i].operator = e.target.value;
      renderFilterBuilder(container, fields, rules);
    });
    const valueEl = row.querySelector(".filter-value");
    if (valueEl) {
      valueEl.addEventListener("input", (e) => (rules[i].value = e.target.value));
      valueEl.addEventListener("change", (e) => (rules[i].value = e.target.value));
    }
    row.querySelector(".remove-filter-rule").addEventListener("click", () => {
      rules.splice(i, 1);
      renderFilterBuilder(container, fields, rules);
    });
  });
  const addBtn = container.querySelector("#add-filter-rule");
  if (addBtn) {
    addBtn.addEventListener("click", () => {
      rules.push({ field: fields[0].key, operator: "equals", value: "" });
      renderFilterBuilder(container, fields, rules);
    });
  }
}
