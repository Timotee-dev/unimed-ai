import { del, get, patch, post, put } from "../api.js";
import { outbreakView } from "../outbreak-ui.js";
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
          el("p", { class: "small muted", style: "margin-top:1rem", text: `Awaiting clinical sign-off: ${d.rules_pending_review} warning-sign rules and ${d.guides_pending_review} first-aid guides.` })))),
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
      el("td", {}, v.document_url ? el("a", { href: v.document_url, text: "Download" }) : "None"),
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

const REVIEW_LABEL = { pending: "Pending review", approved: "Clinically reviewed", changes_requested: "Changes requested" };

function reviewControl(item, url, after) {
  const select = el("select", { class: "input", style: "min-height:38px;padding:.3rem .5rem;min-width:11.5rem", "aria-label": "Review status" },
    Object.entries(REVIEW_LABEL).map(([v, t]) => el("option", { value: v, text: t, selected: v === item.review_status })));
  select.addEventListener("change", async () => {
    let clinician = item.clinician || "";
    if (select.value !== "pending") {
      const name = await confirmDialog({
        title: select.value === "approved" ? "Who reviewed this?" : "Who asked for changes?",
        body: "Enter the clinician's name and title, e.g. Dr A. Bello, Family Medicine. It's shown on the guide and kept in the audit log.",
        confirm: "Save",
        input: { label: "Clinician" },
      });
      if (name === null) { select.value = item.review_status; return; }
      clinician = name;
    }
    try {
      const updated = await post(url, { review_status: select.value, clinician });
      Object.assign(item, updated);
      toast("Review saved.");
      after?.();
    } catch (err) {
      toast(err.message, "error");
      select.value = item.review_status;
    }
  });
  return select;
}

const reviewedBy = (item) => item.clinician
  ? el("span", { class: "small" }, item.clinician, el("br"), el("span", { class: "subtle", text: item.reviewed_at ? formatDate(item.reviewed_at) : "" }))
  : el("span", { class: "small subtle", text: "Not yet" });

async function rules() {
  const data = await get("/admin/rules/");
  const done = data.filter((r) => r.review_status === "approved").length;
  return [el("p", { class: "muted", text: `Record a clinician's sign-off once they have reviewed each rule. ${done} of ${data.length} reviewed.` }),
    table(["Rule", "Level", "Triggers", "Source", "Review", "Reviewed by"], data.map((r) => {
      const logic = r.logic;
      const triggers = [logic.all?.length ? `all of: ${logic.all.join(", ")}` : "", logic.any?.length ? `any of: ${logic.any.join(", ")}` : "", logic.context ? `when ${Object.entries(logic.context).map(([k, v]) => `${k} = ${v}`).join(", ")}` : ""].filter(Boolean).join("; ");
      const who = el("td", {}, reviewedBy(r));
      const select = reviewControl(r, `/admin/rules/${r.id}/review/`, () => mount(who, reviewedBy(r)));
      return el("tr", {}, el("td", {}, el("b", { text: r.title }), el("br"), el("span", { class: "small subtle", text: r.code })),
        el("td", {}, el("span", { class: "row", style: "gap:.4rem" }, urgencyDot(r.level), r.level)), el("td", { class: "small", text: triggers.replaceAll("_", " ") }),
        el("td", { class: "small", text: r.source }), el("td", {}, select), who);
    }))];
}

async function guides() {
  const data = await get("/admin/first-aid/");
  const done = data.filter((g) => g.review_status === "approved").length;
  const sev = { emergency: "emergency", urgent: "urgent", minor: "self_care" };
  return [el("p", { class: "muted", text: `Ask a clinician to read each guide in full, then record their sign-off. Approved guides show the reviewer's name to the public. ${done} of ${data.length} reviewed.` }),
    table(["Guide", "Steps", "Source", "Review", "Reviewed by"], data.map((g) => {
      const who = el("td", {}, reviewedBy(g));
      return el("tr", {},
        el("td", { style: "min-width:14rem" }, el("span", { class: "row", style: "gap:.5rem;flex-wrap:nowrap;align-items:baseline" }, urgencyDot(sev[g.severity]), el("b", { text: g.title })),
          el("br"), el("a", { class: "small", href: `/first-aid/guide/?code=${g.code}`, target: "_blank", rel: "noopener", text: "Open as the public sees it" })),
        el("td", { style: "min-width:16rem" }, el("details", {}, el("summary", { class: "small", style: "cursor:pointer", text: `${g.steps.length} steps, ${g.do_not.length} don'ts` }),
          el("ol", { class: "small", style: "padding-left:1.1rem;margin:.5rem 0" }, g.steps.map((x) => el("li", { text: x }))),
          g.do_not.length ? el("p", { class: "small", style: "margin:0" }, el("b", { text: "Don't: " }), g.do_not.join(" ")) : null)),
        el("td", { class: "small", text: g.source }),
        el("td", {}, reviewControl(g, `/admin/first-aid/${g.id}/review/`, () => mount(who, reviewedBy(g)))),
        who);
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

const LANGS = { pcm: "Nigerian Pidgin", yo: "Yoruba" };
const lines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean);

async function translations(lang = "pcm") {
  const data = await get(`/admin/translations/?lang=${lang}`);
  const picker = el("select", { class: "input", style: "max-width:14rem", "aria-label": "Language" },
    Object.entries(LANGS).map(([k, v]) => el("option", { value: k, text: v, selected: k === lang })));
  picker.addEventListener("change", async () => mount(panel, await translations(picker.value)));
  const approved = data.filter((d) => d.translation?.status === "approved").length;
  const drafts = data.filter((d) => d.translation && d.translation.status !== "approved").length;

  const editor = (d) => {
    const t = d.translation || { title: "", summary: "", steps: [], do_not: [], get_help: [], status: "draft", translator: "", clinician: "" };
    const area = (label, value, rows = 5) => {
      const id = `tr-${d.protocol_id}-${label.replace(/\W+/g, "")}`;
      const input = el("textarea", { id, class: "input", rows, text: value });
      return [el("label", { for: id, text: label }), input];
    };
    const [tl, title] = [el("label", { text: "Title" }), el("input", { class: "input", value: t.title, "aria-label": "Title" })];
    const [sl, summary] = area("Summary", t.summary, 2);
    const [stl, steps] = area("Steps, one per line", t.steps.join("\n"), 8);
    const [dl, doNot] = area("Don't, one per line", t.do_not.join("\n"), 4);
    const [gl, getHelp] = area("Get help if, one per line", t.get_help.join("\n"), 4);
    const translator = el("input", { class: "input", value: t.translator, "aria-label": "Checked by (fluent speaker)" });
    const clinician = el("input", { class: "input", value: t.clinician, "aria-label": "Checked by (clinician)" });
    const status = el("select", { class: "input", "aria-label": "Status" }, [["draft", "Draft (not shown to the public)"], ["approved", "Approved (shown to the public)"]].map(([k, v]) => el("option", { value: k, text: v, selected: t.status === k })));
    const save = el("button", { class: "btn btn-small", type: "button", text: "Save translation" });
    save.addEventListener("click", async () => {
      try {
        await put(`/admin/translations/${d.protocol_id}/${lang}/`, { title: title.value.trim(), summary: summary.value.trim(), steps: lines(steps.value), do_not: lines(doNot.value), get_help: lines(getHelp.value), status: status.value, translator: translator.value.trim(), clinician: clinician.value.trim() });
        toast("Translation saved.");
        mount(panel, await translations(lang));
      } catch (err) { toast(err.message, "error"); }
    });
    const english = el("div", { class: "small" },
      el("b", { text: d.english.title }), el("p", { style: "margin:.25rem 0", text: d.english.summary }),
      el("ol", { style: "padding-left:1.1rem" }, d.english.steps.map((x) => el("li", { text: x }))),
      d.english.do_not.length ? el("p", {}, el("b", { text: "Don't: " }), d.english.do_not.join(" ")) : null,
      d.english.get_help.length ? el("p", {}, el("b", { text: "Get help if: " }), d.english.get_help.join(" ")) : null);
    return el("div", { class: "translate-grid" },
      el("div", {}, el("h3", { class: "small", text: "English (approved source)" }), english),
      el("div", { class: "stack", style: "--gap:.5rem" }, el("h3", { class: "small", text: LANGS[lang] }),
        tl, title, sl, summary, stl, steps, dl, doNot, gl, getHelp,
        el("label", { text: "Fluent speaker who checked the wording" }), translator,
        el("label", { text: "Clinician who checked the meaning" }), clinician,
        status, el("div", {}, save)));
  };

  return [
    el("div", { class: "row", style: "margin-bottom:1rem" }, picker,
      el("span", { class: "muted small", text: `${approved} approved, ${drafts} drafts, ${data.length - approved - drafts} not started` })),
    el("p", { class: "muted", text: "A translation is only shown to the public once a fluent speaker and a clinician have both checked it. Until then people see the English guide. Leave {EMERGENCY} exactly as it is: it's replaced with the health line's name." }),
    el("div", { class: "stack", style: "--gap:.5rem" }, data.map((d) => {
      const st = d.translation?.status;
      return el("details", { class: "panel translate-item" },
        el("summary", {}, el("b", { text: d.english.title }), " ",
          el("span", { class: `badge${st === "approved" ? " badge-ok" : ""}`, text: st === "approved" ? "Approved" : st ? "Draft" : "Not started" })),
        editor(d));
    })),
  ];
}

const KINDS = [["hospital", "Hospital"], ["health_centre", "Health centre"], ["clinic", "Clinic"], ["pharmacy", "Pharmacy"], ["laboratory", "Laboratory"]];

function facilityForm(f, onSaved) {
  f = f || { name: "", kind: "hospital", address: "", town: "Ondo", latitude: null, longitude: null, phone: "", open_24h: false, hours: "", services: "", has_emergency_unit: false, verified_on: null, is_active: true };
  const input = (key, label, attrs = {}) => {
    const id = `fac-${f.id || "new"}-${key}`;
    const node = el("input", { id, class: "input", value: f[key] ?? "", ...attrs });
    return { key, node, wrap: el("div", { class: "field" }, el("label", { for: id, text: label }), node) };
  };
  const check = (key, label) => {
    const node = el("input", { type: "checkbox", checked: !!f[key] });
    return { key, node, wrap: el("label", { class: "check" }, node, el("span", { text: label })) };
  };
  const kind = el("select", { class: "input", id: `fac-${f.id || "new"}-kind` }, KINDS.map(([k, v]) => el("option", { value: k, text: v, selected: f.kind === k })));
  const fields = [input("name", "Name", { required: true }), input("address", "Address"), input("town", "Town"), input("phone", "Phone"),
    input("latitude", "Latitude", { inputmode: "decimal", placeholder: "7.0934" }), input("longitude", "Longitude", { inputmode: "decimal", placeholder: "4.8353" }),
    input("hours", "Opening hours", { placeholder: "Mon to Fri, 8am to 4pm" }), input("services", "Services"),
    input("verified_on", "Details checked on", { type: "date" })];
  const checks = [check("open_24h", "Open 24 hours"), check("has_emergency_unit", "Has an emergency unit"), check("is_active", "Show to the public")];
  const save = el("button", { class: "btn btn-small", type: "submit", text: f.id ? "Save changes" : "Add place" });
  const form = el("form", { class: "facility-form" },
    el("div", { class: "field" }, el("label", { for: kind.id, text: "Type" }), kind),
    fields.map((x) => x.wrap), el("div", { class: "row" }, checks.map((x) => x.wrap)), el("div", { class: "row" }, save,
      f.id ? el("button", { class: "btn btn-quiet btn-small", type: "button", text: "Delete", onclick: async () => {
        if (!(await confirmDialog({ title: `Delete ${f.name}?`, body: "It will no longer appear in Find care. To hide it for now, untick Show to the public instead.", confirm: "Delete", danger: true }))) return;
        await del(`/care/admin/facilities/${f.id}/`);
        toast("Place deleted.");
        onSaved();
      } }) : null));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { kind: kind.value };
    for (const x of fields) {
      const v = x.node.value.trim();
      body[x.key] = ["latitude", "longitude"].includes(x.key) ? (v === "" ? null : Number(v)) : x.key === "verified_on" ? (v || null) : v;
    }
    for (const x of checks) body[x.key] = x.node.checked;
    try {
      if (f.id) await patch(`/care/admin/facilities/${f.id}/`, body); else await post("/care/admin/facilities/", body);
      toast(f.id ? "Changes saved." : "Place added.");
      onSaved();
    } catch (err) { toast(err.message, "error"); }
  });
  return form;
}

async function facilities() {
  const data = await get("/care/admin/facilities/");
  const reload = async () => mount(panel, await facilities());
  const editorTitle = el("b", { text: "Add a place" });
  const editorBody = el("div", {}, facilityForm(null, reload));
  const editor = el("details", { class: "panel", style: "margin-bottom:1rem" }, el("summary", {}, editorTitle), editorBody);
  const edit = (f) => () => {
    editorTitle.textContent = `Edit ${f.name}`;
    mount(editorBody, facilityForm(f, reload), el("button", { class: "btn btn-quiet btn-small", type: "button", style: "margin-top:.75rem", text: "Cancel", onclick: reload }));
    editor.open = true;
    editor.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return [
    el("p", { class: "muted", text: "Places shown in Find care. Only add places a team member has visited or called, and record the date the details were checked. To add many at once, fill in docs/facilities-template.csv and run python manage.py import_facilities." }),
    editor,
    table(["Name", "Type", "Phone", "Location", "Checked", ""], data.map((f) => el("tr", {},
      el("td", {}, el("b", { text: f.name }), el("br"), el("span", { class: "small muted", text: [f.address, f.town].filter(Boolean).join(", ") }),
        f.is_active ? null : el("span", { class: "badge", style: "margin-left:.4rem", text: "Hidden" })),
      el("td", { class: "small", text: f.kind_label + (f.has_emergency_unit ? ", emergency unit" : "") + (f.open_24h ? ", 24 hours" : "") }),
      el("td", { class: "small", text: f.phone || "" }),
      el("td", { class: "small", text: f.latitude === null ? "Not set" : `${f.latitude}, ${f.longitude}` }),
      el("td", { class: "small", text: f.verified_on ? formatDate(f.verified_on) : "Not yet" }),
      el("td", {}, el("button", { class: "btn btn-quiet btn-small", type: "button", text: "Edit", onclick: edit(f) }))))),
  ];
}

async function outbreaks() {
  const areas = await get("/surveillance/admin/areas/");
  const reload = async () => mount(panel, await outbreaks());
  const name = el("input", { class: "input", placeholder: "e.g. Female hostel A", "aria-label": "New area", style: "max-width:18rem" });
  const add = el("form", { class: "row" }, name, el("button", { class: "btn btn-small", type: "submit", text: "Add area" }));
  add.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await post("/surveillance/admin/areas/", { name: name.value }); toast("Area added."); reload(); } catch (err) { toast(err.message, "error"); }
  });
  const view = el("div", {}, el("p", { class: "loading", text: "Loading..." }));
  outbreakView(view).catch((err) => mount(view, el("div", { class: "form-error", text: err.message })));
  return [
    view,
    el("section", { class: "panel", style: "margin-top:1.5rem" },
      el("h2", { text: "Campus areas" }),
      el("p", { class: "small muted", text: "People can pick one of these when they start a screening. Keep them broad (a hostel, a faculty) so no one can be identified." }),
      el("ul", { class: "list", style: "margin-bottom:1rem" }, areas.map((a) => {
        const box = el("input", { type: "checkbox", checked: a.is_active, "aria-label": `Show ${a.name}` });
        box.addEventListener("change", async () => {
          try { await post("/surveillance/admin/areas/", { name: a.name, is_active: box.checked }); } catch (err) { toast(err.message, "error"); box.checked = !box.checked; }
        });
        return el("li", { class: "row-between" }, el("span", { text: a.name }), el("label", { class: "check" }, box, el("span", { class: "small", text: "Shown" })));
      })),
      add),
  ];
}

// ---------- workshops ----------
const naira = (n) => `₦${Number(n || 0).toLocaleString("en-NG")}`;
const localInput = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

function workshopForm(w, onSaved) {
  w = w || { title: "First-aid workshop", starts_at: "", duration_minutes: 120, venue: "", topics: "CPR, choking, bleeding, burns and the recovery position", capacity: 25, price: 3000, trainer: "", is_published: true };
  const id = (k) => `ws-${w.id || "new"}-${k}`;
  const field = (key, label, attrs = {}) => {
    const node = el("input", { id: id(key), class: "input", value: key === "starts_at" ? localInput(w[key]) : (w[key] ?? ""), ...attrs });
    return { key, node, wrap: el("div", { class: "field" }, el("label", { for: id(key), text: label }), node) };
  };
  const fields = [field("title", "Title", { required: true }), field("starts_at", "Date and start time", { type: "datetime-local", required: true }),
    field("duration_minutes", "Length (minutes)", { type: "number", min: 15, step: 15 }), field("venue", "Venue", { required: true, placeholder: "e.g. Health Centre training room" }),
    field("topics", "Topics"), field("capacity", "Places", { type: "number", min: 1 }), field("price", "Price per place (₦)", { type: "number", min: 0, step: 100 }),
    field("trainer", "Trainer (printed on certificates)", { placeholder: "e.g. Nurse A. Bello, UNIMED Health Centre" })];
  const shown = el("input", { type: "checkbox", checked: !!w.is_published });
  const save = el("button", { class: "btn btn-small", type: "submit", text: w.id ? "Save changes" : "Add workshop" });
  const form = el("form", { class: "facility-form" }, fields.map((x) => x.wrap),
    el("label", { class: "check" }, shown, el("span", { text: "Show on the Workshops page" })),
    el("div", { class: "row" }, save, w.id ? el("button", { class: "btn btn-quiet btn-small", type: "button", text: "Delete", onclick: async () => {
      if (!(await confirmDialog({ title: `Delete ${w.title}?`, body: "Only workshops with no bookings can be deleted.", confirm: "Delete", danger: true }))) return;
      try { await del(`/workshops/admin/${w.id}/`); toast("Workshop deleted."); onSaved(); } catch (err) { toast(err.message, "error"); }
    } }) : null));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { is_published: shown.checked };
    for (const x of fields) {
      const v = x.node.value.trim();
      body[x.key] = x.key === "starts_at" ? (v ? new Date(v).toISOString() : null) : x.node.type === "number" ? Number(v) : v;
    }
    try {
      if (w.id) await patch(`/workshops/admin/${w.id}/`, body); else await post("/workshops/admin/", body);
      toast(w.id ? "Changes saved." : "Workshop added.");
      onSaved();
    } catch (err) { toast(err.message, "error"); }
  });
  return form;
}

const BOOKING_ACTIONS = {
  pending: [["Paid in cash", { status: "paid", payment_method: "cash" }], ["Paid by transfer", { status: "paid", payment_method: "transfer" }], ["Cancel", { status: "cancelled" }]],
  paid: [["Attended", { status: "attended" }], ["Cancel", { status: "cancelled" }]],
  attended: [["Undo attendance", { status: "paid" }]],
  cancelled: [["Restore", { status: "pending" }]],
};

async function workshopBookings(w, box) {
  const bookings = await get(`/workshops/admin/${w.id}/bookings/`);
  const reload = () => workshopBookings(w, box).catch((err) => toast(err.message, "error"));
  const act = (b, body, label) => async () => {
    if (body.status === "cancelled" && !(await confirmDialog({ title: `Cancel ${b.full_name}'s place?`, body: "The place becomes free for someone else.", confirm: "Cancel place", danger: true }))) return;
    try { await patch(`/workshops/admin/bookings/${b.id}/`, body); toast(`${b.full_name}: ${label.toLowerCase()}.`); reload(); } catch (err) { toast(err.message, "error"); }
  };
  mount(box,
    el("div", { class: "row-between", style: "margin:1rem 0 .75rem" },
      el("b", { text: `${bookings.filter((b) => b.status !== "cancelled").length} of ${w.capacity} places taken` }),
      bookings.length ? el("a", { class: "btn btn-quiet btn-small", href: `/api/workshops/admin/${w.id}/bookings/?export=csv`, text: "Download list (CSV)" }) : null),
    bookings.length ? table(["Reference", "Name", "Phone", "Status", "Paid", ""], bookings.map((b) => el("tr", {},
      el("td", { class: "small", style: "white-space:nowrap", text: b.reference }),
      el("td", {}, el("b", { text: b.full_name }), b.email ? [el("br"), el("span", { class: "small muted", text: b.email })] : null),
      el("td", { class: "small" }, el("a", { href: `tel:${b.phone}`, text: b.phone })),
      el("td", {}, el("span", { class: `badge${b.status === "paid" || b.status === "attended" ? " badge-ok" : ""}`, style: "white-space:nowrap", text: b.status_label })),
      el("td", { class: "small num", text: b.amount_paid ? `${naira(b.amount_paid)}${b.payment_method ? `, ${b.payment_method}` : ""}` : "" }),
      el("td", {}, el("div", { class: "row", style: "gap:.35rem" }, (BOOKING_ACTIONS[b.status] || []).map(([label, body]) =>
        el("button", { class: "btn btn-quiet btn-small", type: "button", text: label, onclick: act(b, body, label) }))))))) :
      el("p", { class: "muted", text: "No bookings yet." }));
}

async function workshops() {
  const data = await get("/workshops/admin/");
  const reload = async () => mount(panel, await workshops());
  const editorTitle = el("b", { text: "Add a workshop" });
  const editorBody = el("div", {}, workshopForm(null, reload));
  const editor = el("details", { class: "panel", style: "margin-bottom:1rem" }, el("summary", {}, editorTitle), editorBody);
  const edit = (w) => () => {
    editorTitle.textContent = `Edit ${w.title}, ${formatDate(w.starts_at)}`;
    mount(editorBody, workshopForm(w, reload), el("button", { class: "btn btn-quiet btn-small", type: "button", style: "margin-top:.75rem", text: "Cancel", onclick: reload }));
    editor.open = true;
    editor.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const totals = data.reduce((t, w) => ({ booked: t.booked + w.seats_taken, attended: t.attended + w.attended, money: t.money + w.money_received }), { booked: 0, attended: 0, money: 0 });
  return [
    el("p", { class: "muted", text: "Students book from the Workshops page and pay in cash at the workshop or by bank transfer. Mark each person as paid when the money arrives, and as attended at the end of the session; attended people can then print their certificate with their booking reference." }),
    el("div", { class: "stats", style: "margin-bottom:1rem" },
      el("div", { class: "stat" }, el("b", { text: String(data.length) }), el("span", { text: "Workshops" })),
      el("div", { class: "stat" }, el("b", { text: String(totals.booked) }), el("span", { text: "Places booked" })),
      el("div", { class: "stat" }, el("b", { text: String(totals.attended) }), el("span", { text: "Attended" })),
      el("div", { class: "stat" }, el("b", { text: naira(totals.money) }), el("span", { text: "Money received" }))),
    editor,
    data.length ? el("div", {}, data.map((w) => {
      const box = el("div");
      const open = el("button", { class: "btn btn-small", type: "button", text: "Bookings" });
      open.addEventListener("click", () => {
        if (box.childElementCount) { box.replaceChildren(); return; }
        mount(box, el("p", { class: "loading", text: "Loading..." }));
        workshopBookings(w, box).catch((err) => mount(box, el("div", { class: "form-error", text: err.message })));
      });
      return el("section", { class: "panel", style: "margin-bottom:.75rem" },
        el("div", { class: "row-between" },
          el("div", {}, el("b", { text: `${formatDateTime(w.starts_at)}, ${w.venue}` }), " ",
            w.is_published ? null : el("span", { class: "badge", text: "Hidden" }),
            el("br"), el("span", { class: "small muted", text: `${w.title}. ${naira(w.price)} a place. ${w.seats_taken} of ${w.capacity} booked, ${w.paid} paid, ${w.attended} attended. ${naira(w.money_received)} received.` })),
          el("div", { class: "row", style: "gap:.4rem" }, open, el("button", { class: "btn btn-quiet btn-small", type: "button", text: "Edit", onclick: edit(w) }))),
        box);
    })) : el("div", { class: "empty" }, el("p", { text: "No workshops yet. Add the first date above and it appears on the Workshops page straight away." })),
  ];
}

const TABS = { overview, verifications, users, screenings, models, rules, guides, translations, facilities, workshops, outbreaks, questions, reports, messages, audit };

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
