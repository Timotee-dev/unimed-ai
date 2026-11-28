import { get, patch, post } from "../api.js";
import { appShell } from "../shell.js";
import { $, $$, confirmDialog, el, formatDate, formatDateTime, mount, toast, urgencyDot, URGENCY } from "../ui.js";

await appShell({ roles: ["admin"] });
const panel = $("#admin-panel");

const table = (headers, rows) => el("div", { class: "table-wrap" }, el("table", {},
  el("thead", {}, el("tr", {}, headers.map((h) => el("th", { text: h, class: h.startsWith("#") ? "num" : null })))),
  el("tbody", {}, rows.length ? rows : el("tr", {}, el("td", { colspan: headers.length, class: "muted", text: "Nothing here." })))));

const pct = (v) => (v === null || v === undefined ? "n/a" : `${Math.round(v * 100)}%`);

async function overview() {
  const d = await get("/admin/dashboard/");
  const stat = (n, label, alert) => el("div", { class: `stat${alert ? " stat-alert" : ""}` }, el("b", { text: String(n) }), el("span", { text: label }));
  const max = Math.max(1, ...d.daily_screenings.map((x) => x.count));
  const topMax = Math.max(1, ...d.top_conditions_30d.map((x) => x.count));
  const total = Object.values(d.urgency_30d).reduce((a, b) => a + b, 0) || 1;
  return [
    el("div", { class: "stats" },
      stat(d.screenings_30d, "Screenings in the last 30 days"),
      stat(d.users.patient || 0, "Patient accounts"),
      stat(d.users.professional || 0, "Verified professionals"),
      stat(d.outcomes_30d.emergency || 0, "Emergency warnings (30 days)"),
      stat(d.pending_verifications, "Verifications waiting", d.pending_verifications > 0),
      stat(d.open_reports, "Reported results", d.open_reports > 0)),
    el("div", { class: "dash" },
      el("section", { class: "panel" }, el("h2", { text: "Screenings per day" }),
        d.daily_screenings.length
          ? [el("div", { class: "bars", role: "img", "aria-label": "Daily screenings, last 30 days" }, d.daily_screenings.map((x) => el("span", { style: `height:${(x.count / max) * 100}%`, title: `${formatDate(x.day)}: ${x.count}` }))),
              el("div", { class: "row-between small subtle", style: "margin-top:.35rem" }, el("span", { text: formatDate(d.daily_screenings[0].day) }), el("span", { text: formatDate(d.daily_screenings.at(-1).day) }))]
          : el("p", { class: "muted", text: "No screenings yet." }),
        el("h2", { text: "Most common findings", style: "margin-top:2rem" }),
        d.top_conditions_30d.length ? d.top_conditions_30d.map((c) => el("div", { class: "hbar" }, el("span", { text: c.name }), el("i", { style: `width:${(c.count / topMax) * 100}%` }), el("em", { text: String(c.count) }))) : el("p", { class: "muted", text: "No data yet." })),
      el("div", { class: "stack", style: "--gap:1.5rem" },
        el("section", { class: "panel" }, el("h2", { text: "Urgency mix (30 days)" }),
          el("ul", { class: "legend-list" }, ["emergency", "urgent", "see_soon", "self_care"].map((u) =>
            el("li", {}, urgencyDot(u), el("span", { style: "flex:1", text: URGENCY[u].short }), el("b", { text: `${Math.round(((d.urgency_30d[u] || 0) / total) * 100)}%` }))))),
        el("section", { class: "panel" }, el("h2", { text: "Live model" }),
          d.active_model ? el("dl", { class: "kv small" },
            el("dt", { text: "Version" }), el("dd", { text: d.active_model.version }),
            el("dt", { text: "Algorithm" }), el("dd", { text: d.active_model.algorithm.replaceAll("_", " ") }),
            el("dt", { text: "Vignette top-3" }), el("dd", { text: pct(d.active_model.vignette_top3) }),
            el("dt", { text: "Validation" }), el("dd", { text: d.active_model.validation_status })) : el("p", { class: "form-error", text: "No active model. Screenings are using the knowledge-base fallback." }),
          el("p", { class: "small muted", style: "margin-top:1rem", text: `${d.rules_pending_review} warning-sign rules still need clinical sign-off.` })))),
  ];
}

async function verifications() {
  const data = await get("/admin/verifications/?status=pending");
  const decide = (v, decision) => async () => {
    const notes = await confirmDialog({ title: decision === "approved" ? `Approve ${v.professional.name}?` : `Reject ${v.professional.name}?`, body: decision === "approved" ? "Check the licence number with the regulator before approving." : "Tell the applicant what's missing.", confirm: decision === "approved" ? "Approve" : "Reject", danger: decision !== "approved", input: { label: "Note (optional)" } });
    if (notes === null) return;
    await post(`/admin/verifications/${v.id}/decide/`, { decision, notes });
    toast(decision === "approved" ? "Professional verified." : "Application rejected.");
    show("verifications");
  };
  return [el("p", { class: "muted", text: "Confirm each licence with the regulator (MDCN, NMCN, PCN) before approving." }),
    table(["Name", "Profession", "Licence", "Institution", "Document", "Submitted", ""], data.results.map((v) => el("tr", {},
      el("td", {}, el("b", { text: v.professional.name }), el("br"), el("span", { class: "small muted", text: v.professional.email })),
      el("td", { text: v.professional.profession }),
      el("td", { text: `${v.professional.regulator} ${v.professional.license_number}` }),
      el("td", { text: v.professional.institution }),
      el("td", {}, v.document_url ? el("a", { href: v.document_url, target: "_blank", rel: "noopener", text: "Open" }) : "None"),
      el("td", { text: formatDate(v.submitted_at) }),
      el("td", {}, el("div", { class: "row" }, el("button", { class: "btn btn-small", onclick: decide(v, "approved"), text: "Approve" }), el("button", { class: "btn btn-quiet btn-small", onclick: decide(v, "rejected"), text: "Reject" }))))))];
}

async function users(q = "") {
  const data = await get(`/admin/users/?q=${encodeURIComponent(q)}`);
  const search = el("input", { class: "input", type: "search", placeholder: "Search by name or email", value: q, style: "max-width:22rem" });
  search.addEventListener("change", async () => mount(panel, await users(search.value.trim())));
  return [el("div", { class: "row", style: "margin-bottom:1rem" }, search, el("span", { class: "muted small", text: `${data.count} users` })),
    table(["Name", "Email", "Role", "Joined", "Last sign-in", "Status"], data.results.map((u) => {
      const toggle = el("button", { class: "btn btn-quiet btn-small", text: u.is_active ? "Deactivate" : "Reactivate", onclick: async () => {
        try {
          await patch(`/admin/users/${u.id}/`, { is_active: !u.is_active });
          mount(panel, await users(search.value.trim()));
        } catch (err) { toast(err.message, "error"); }
      } });
      return el("tr", {}, el("td", { text: u.name || "" }), el("td", { text: u.email }), el("td", { text: u.role }), el("td", { text: formatDate(u.date_joined) }),
        el("td", { text: u.last_login ? formatDateTime(u.last_login) : "Never" }), el("td", {}, u.is_active ? "" : el("span", { class: "badge", text: "Inactive" }), " ", toggle));
    }))];
}

async function screenings() {
  const data = await get("/admin/screenings/");
  const open = (s) => async () => {
    const reason = await confirmDialog({ title: "Open this screening's details?", body: "Medical details are only opened for a specific reason, such as investigating a reported result. Your reason is saved in the audit log.", confirm: "Open details", input: { label: "Reason" } });
    if (reason === null) return;
    try {
      const d = await post(`/admin/screenings/${s.id}/access/`, { reason });
      mount(panel, el("button", { class: "btn btn-quiet btn-small", onclick: () => show("screenings"), text: "Back to list" }),
        el("section", { class: "panel", style: "margin-top:1rem" }, el("h2", { text: d.result?.headline || "Screening" }),
          el("p", { class: "muted", text: `${formatDateTime(d.created_at)}. ${d.status_label}.` }),
          el("div", { class: "chips" }, d.reported_symptoms.map((x) => el("span", { class: `chip${x.present ? "" : " chip-no"}`, text: x.name }))),
          d.result ? el("ul", { class: "bullets", style: "margin-top:1rem" }, d.result.ai_findings.map((f) => el("li", { text: `${f.label}: ${f.strength_label}` }))) : null));
    } catch (err) { toast(err.message, "error"); }
  };
  return [el("p", { class: "muted", text: "Metadata only. Opening details requires a reason and is audited." }),
    table(["Date", "Status", "Outcome", "Urgency", "Age band", "Model", ""], data.results.map((s) => el("tr", {},
      el("td", { text: formatDateTime(s.created_at) }), el("td", { text: s.status }), el("td", { text: s.outcome || "" }),
      el("td", {}, s.urgency ? el("span", { class: "row", style: "gap:.4rem" }, urgencyDot(s.urgency), URGENCY[s.urgency].short) : ""),
      el("td", { text: (s.age_band || "unknown").replaceAll("_", " ") }), el("td", { class: "small", text: s.model_version || "fallback" }),
      el("td", {}, el("button", { class: "link-btn", onclick: open(s), text: "Open" })))))];
}

async function models() {
  const data = await get("/admin/ai-models/");
  const active = data.models.find((m) => m.is_active);
  const details = active ? el("section", { class: "panel", style: "margin-top:1.5rem" },
    el("h2", { text: `Per-condition results for ${active.version}` }),
    el("p", { class: "small muted", text: "Held-out simulated test cases. Sensitivity is the share of true cases the model ranked first." }),
    table(["Condition", "#Precision", "#Sensitivity", "#Specificity", "#F1", "#Cases"], Object.entries(active.per_class || {}).map(([k, m]) => el("tr", {},
      el("td", { text: k.replaceAll("_", " ") }), el("td", { class: "num", text: m.precision.toFixed(2) }), el("td", { class: "num", text: m.recall_sensitivity.toFixed(2) }),
      el("td", { class: "num", text: m.specificity.toFixed(2) }), el("td", { class: "num", text: m.f1.toFixed(2) }), el("td", { class: "num", text: String(m.support) }))))) : null;
  return [
    el("div", { class: "notice", style: "margin-bottom:1.5rem" }, el("p", {},
      "Models are trained with ", el("code", { text: "python manage.py train_screening_model" }), ". ",
      data.reviews_counted ? `Professionals agreed with the screening in ${pct(data.professional_agreement)} of ${data.reviews_counted} reviews.` : "Professional agreement will appear here once reviews come in.")),
    table(["Version", "Algorithm", "#Vignette top-1", "#Vignette top-3", "#Held-out F1", "Trained", ""], data.models.map((m) => el("tr", {},
      el("td", {}, el("b", { text: m.version }), m.is_active ? el("span", { class: "badge badge-teal", style: "margin-left:.4rem", text: "Live" }) : null),
      el("td", { text: m.algorithm.replaceAll("_", " ") }), el("td", { class: "num", text: pct(m.vignette_top1) }), el("td", { class: "num", text: pct(m.vignette_top3) }),
      el("td", { class: "num", text: m.held_out_macro_f1?.toFixed(3) ?? "" }), el("td", { text: formatDateTime(m.trained_at) }),
      el("td", {}, m.is_active ? "" : el("button", { class: "btn btn-quiet btn-small", text: "Make live", onclick: async () => {
        if (!(await confirmDialog({ title: `Make ${m.version} live?`, body: "New screenings will use this model straight away.", confirm: "Make live" }))) return;
        await post(`/admin/ai-models/${m.id}/activate/`);
        toast("Model switched.");
        show("models");
      } }))))),
    details,
  ];
}

async function rules() {
  const data = await get("/admin/rules/");
  const label = { pending: "Pending review", approved: "Clinically reviewed", changes_requested: "Changes requested" };
  return [el("p", { class: "muted", text: "Record a clinician's sign-off here once they have reviewed each rule." }),
    table(["Rule", "Level", "Triggers", "Source", "Review", ""], data.map((r) => {
      const logic = r.logic;
      const triggers = [logic.all?.length ? `all of: ${logic.all.join(", ")}` : "", logic.any?.length ? `any of: ${logic.any.join(", ")}` : "", logic.context ? `when ${Object.entries(logic.context).map(([k, v]) => `${k} = ${v}`).join(", ")}` : ""].filter(Boolean).join("; ");
      const select = el("select", { class: "input", style: "min-height:38px;padding:.3rem .5rem" }, Object.entries(label).map(([v, t]) => el("option", { value: v, text: t, selected: v === r.review_status })));
      select.addEventListener("change", async () => {
        await post(`/admin/rules/${r.id}/review/`, { review_status: select.value });
        toast("Review status saved.");
      });
      return el("tr", {}, el("td", {}, el("b", { text: r.title }), el("br"), el("span", { class: "small subtle", text: r.code })),
        el("td", {}, el("span", { class: "row", style: "gap:.4rem" }, urgencyDot(r.level), r.level)), el("td", { class: "small", text: triggers.replaceAll("_", " ") }),
        el("td", { class: "small", text: r.source }), el("td", {}, select), el("td", { class: "small subtle", text: r.reviewed_at ? formatDate(r.reviewed_at) : "" }));
    }))];
}

async function questions() {
  const data = await get("/admin/questions/");
  return [el("p", { class: "muted", text: "Edit how questions are worded. Safety-check questions can be reworded but not switched off." }),
    table(["Question", "Purpose", "Active"], data.map((q) => {
      const text = el("input", { class: "input", value: q.text, style: "min-height:38px" });
      text.addEventListener("change", async () => {
        await patch(`/admin/questions/${q.id}/`, { text: text.value.trim() });
        toast("Question saved.");
      });
      const active = el("input", { type: "checkbox", checked: q.is_active, disabled: q.purpose === "safety", "aria-label": "Active" });
      active.addEventListener("change", async () => {
        try { await patch(`/admin/questions/${q.id}/`, { is_active: active.checked }); } catch (err) { toast(err.message, "error"); active.checked = !active.checked; }
      });
      return el("tr", {}, el("td", { style: "min-width:22rem" }, text), el("td", { class: "small", text: q.purpose }), el("td", {}, active));
    }))];
}

async function reports() {
  const data = await get("/admin/reports/?status=open");
  return [table(["Date", "Reason", "Details", "Result", ""], data.results.map((r) => el("tr", {},
    el("td", { text: formatDateTime(r.created_at) }), el("td", { text: r.reason_label }), el("td", { text: r.details || "" }),
    el("td", { class: "small", text: `${r.result_headline} (${r.result_outcome})` }),
    el("td", {}, el("button", { class: "btn btn-quiet btn-small", text: "Mark reviewed", onclick: async () => { await post(`/admin/reports/${r.id}/resolve/`); show("reports"); } })))))];
}

async function messages() {
  const data = await get("/admin/messages/");
  return [table(["Date", "From", "Subject", "Message", ""], data.results.map((m) => el("tr", {},
    el("td", { text: formatDate(m.created_at) }), el("td", {}, m.name, el("br"), el("a", { href: `mailto:${m.email}`, class: "small", text: m.email })),
    el("td", { text: m.subject }), el("td", { class: "small", style: "max-width:28rem", text: m.message }),
    el("td", {}, m.handled ? el("span", { class: "badge", text: "Handled" }) : el("button", { class: "btn btn-quiet btn-small", text: "Mark handled", onclick: async () => { await post("/admin/messages/", { id: m.id }); show("messages"); } })))))];
}

async function audit() {
  const data = await get("/admin/audit-logs/");
  return [el("p", { class: "muted", text: "Every sign-in, data change and access to medical details. Entries can't be edited or deleted." }),
    table(["Time", "Action", "By", "Target", "Details", "IP"], data.results.map((a) => el("tr", {},
      el("td", { class: "small", text: formatDateTime(a.created_at) }), el("td", {}, el("code", { text: a.action })), el("td", { class: "small", text: a.actor ? `${a.actor} (${a.actor_role})` : "System" }),
      el("td", { class: "small", text: a.target }), el("td", { class: "small", text: Object.keys(a.metadata).length ? JSON.stringify(a.metadata) : "" }), el("td", { class: "small", text: a.ip || "" }))))];
}

const TABS = { overview, verifications, users, screenings, models, rules, questions, reports, messages, audit };

async function show(name) {
  $$("#admin-tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === name)));
  history.replaceState(null, "", `#${name}`);
  mount(panel, el("p", { class: "loading", text: "Loading..." }));
  try {
    mount(panel, await TABS[name]());
  } catch (err) {
    mount(panel, el("div", { class: "form-error", text: err.message }));
  }
}

$$("#admin-tabs button").forEach((b) => b.addEventListener("click", () => show(b.dataset.tab)));
show(TABS[location.hash.slice(1)] ? location.hash.slice(1) : "overview");
