import { del, get, post } from "../api.js";
import { icons } from "../icons.js";
import { applyContacts, getConfig, tel } from "../contacts.js";
import { facilities, facilityItem, locate } from "../care-ui.js";
import { guideCard, medicinesPanel, reliefPanel } from "../first-aid-ui.js";
import { followUpCard } from "../followup-ui.js";
import { appShell } from "../shell.js";
import { $, confirmDialog, el, formatDateTime, mount, param, toast, URGENCY } from "../ui.js";
import { remindFollowUp } from "../native.js";

await appShell();
const id = param("id");
const root = $("#result");
const LEVELS = ["self_care", "see_soon", "urgent", "emergency"];

function section(title, ...content) {
  return el("section", { class: "panel" }, el("h2", { text: title }), ...content);
}

function reported(session) {
  const yes = session.reported_symptoms.filter((s) => s.present);
  const no = session.reported_symptoms.filter((s) => !s.present);
  return section("What you told us",
    el("div", { class: "chips" }, yes.map((s) => el("span", { class: "chip", text: s.name }))),
    no.length ? el("p", { class: "small muted", style: "margin:1rem 0 .4rem", text: "You said you don't have:" }) : null,
    no.length ? el("div", { class: "chips" }, no.map((s) => el("span", { class: "chip chip-no", text: s.name }))) : null,
    el("dl", { class: "kv small", style: "margin-top:1.25rem" },
      el("dt", { text: "How long" }), el("dd", { text: session.duration_label }),
      el("dt", { text: "How bad" }), el("dd", { text: session.severity_label.split(":")[0] }),
      session.temperature_c ? [el("dt", { text: "Temperature" }), el("dd", { text: `${session.temperature_c} °C` })] : null,
      el("dt", { text: "Screened" }), el("dd", { text: formatDateTime(session.created_at) })),
    session.description ? el("p", { class: "small muted", style: "margin-top:1rem" }, "In your words: ", el("q", { text: session.description })) : null);
}

function tag(r) {
  const level = LEVELS.indexOf(r.urgency);
  return el("article", { class: `tag urg urg-${r.urgency} tag-arrive`, "aria-labelledby": "tag-level" },
    el("div", { class: "tag-band", "aria-hidden": "true" }),
    el("div", { class: "tag-body" },
      el("p", { class: "tag-level", id: "tag-level", text: URGENCY[r.urgency].label }),
      el("p", { class: "tag-hint", text: r.urgency_hint }),
      el("h1", { class: "tag-headline", text: r.headline }),
      el("p", { class: "muted", style: "margin:0", text: r.explanation }),
      el("div", { class: "tag-scale", role: "img", "aria-label": `Urgency ${level + 1} of 4` }, LEVELS.map((_, i) => el("span", { class: i <= level ? "on" : "" }))),
      el("div", { class: "tag-scale-labels", "aria-hidden": "true" }, el("span", { text: "Self-care" }), el("span", { text: "Emergency" }))));
}

function firstAid(r, title) {
  const fa = r.first_aid || {};
  const guides = fa.guides || [];
  const relief = reliefPanel(fa.symptom_relief || []);
  const meds = medicinesPanel(fa.medicines || [], fa.medicine_note);
  if (!guides.length && !relief && !meds) return null;
  return el("section", { class: "first-aid", "aria-labelledby": "fa-title", style: "margin-top:2rem" },
    el("h2", { id: "fa-title", style: "font-size:var(--step-3)", text: title }),
    guides.map((g, i) => guideCard(g, { open: i === 0 && g.severity === "emergency" })),
    el("div", { class: "result-grid", style: guides.length ? "" : "margin-top:0" }, relief || el("div"), meds || el("div")));
}

function followUp(session) {
  const f = session.follow_up;
  if (!f) return null;
  if (!f.response && !f.is_due) remindFollowUp(session.id, f.due_at);
  if (f.is_due) return followUpCard({ screening: session.id, screened_at: session.created_at, ...f }, { headline: session.result.headline, onDone: () => {} });
  if (f.response) {
    return el("p", { class: "notice", style: "margin-top:1.25rem" }, `Your check-in on ${formatDateTime(f.answered_at)}: feeling ${f.response_label.toLowerCase()}.`);
  }
  return el("p", { class: "small muted", style: "margin-top:1rem", text: `We'll ask how you're doing on ${formatDateTime(f.due_at)}.` });
}

function careNearby(r) {
  if (r.urgency === "self_care") return null;
  const list = el("ul", { class: "list care-list" });
  const button = el("button", { class: "btn btn-quiet", type: "button", text: "Show the nearest places" });
  button.addEventListener("click", async () => {
    button.disabled = true;
    let where = {};
    try { where = await locate(); } catch (err) { toast(err.message); }
    try {
      const items = await facilities({ ...where, kind: r.urgency === "emergency" ? "emergency" : "" });
      mount(list, items.length ? items.slice(0, 3).map(facilityItem) : el("li", { class: "muted", style: "display:block", text: "No places listed yet." }));
    } catch (err) { toast(err.message, "error"); }
    button.disabled = false;
  });
  return el("section", { class: "panel" },
    el("h2", { text: r.urgency === "emergency" ? "Nearest emergency care" : "Where to get seen" }),
    el("div", { class: "row" }, button, el("a", { href: "/care/", text: "See all places" })), list);
}

function findings(r) {
  if (!r.ai_findings.length) return null;
  return section("What the screening found",
    el("p", { class: "small muted", text: "Patterns your answers resemble, from the screening model. These are possibilities, not a diagnosis." }),
    r.ai_findings.map((f) => el("div", { class: "match" },
      el("div", { class: "match-head" },
        el("p", { class: "match-name", text: f.label }),
        el("span", { class: "row", style: "gap:0" },
          el("span", { class: "meter", "data-level": f.strength, "aria-hidden": "true" }, el("i"), el("i"), el("i")),
          el("span", { class: "meter-label", text: f.strength_label }))),
      f.explanation ? el("p", { class: "small muted", style: "margin:.35rem 0 0", text: f.explanation }) : null)));
}

function guidance(r) {
  const g = r.clinical_guidance;
  return [
    g.next_steps.length ? section("Next steps", el("ol", { class: "steps" }, g.next_steps.map((s) => el("li", { text: s })))) : null,
    g.avoid.length ? section("Avoid", el("ul", { class: "bullets" }, g.avoid.map((s) => el("li", { text: s })))) : null,
    g.seek_care_if.length ? el("section", { class: "panel urg urg-urgent", style: "border-color:var(--t-urgent)" },
      el("h2", { text: "Get help straight away if" }),
      el("ul", { class: "bullets" }, g.seek_care_if.map((s) => el("li", { text: s }))),
      el("p", { class: "small", style: "margin-top:1rem" }, "In an emergency, call ", el("a", { href: "#", "data-line": "", text: "the UNIMED Health Line" }), ".")) : null,
  ];
}

function warnings(r) {
  const parts = [];
  if (r.warning_signs.length) {
    parts.push(section("Warning signs we noticed",
      el("ul", { class: "list" }, r.warning_signs.map((w) => el("li", { style: "padding:.6rem 0" }, el("b", { text: w.label }), el("p", { class: "small muted", style: "margin:.2rem 0 0", text: w.explanation }))))));
  }
  if (r.risk_factors.length) {
    parts.push(section("Personal risk factors", el("p", { class: "small muted", text: "These made us more cautious about urgency:" }), el("ul", { class: "bullets" }, r.risk_factors.map((f) => el("li", { text: f })))));
  }
  return parts;
}

function reviewPanel(session) {
  const r = session.result;
  if (r.professional_assessment) {
    const p = r.professional_assessment;
    return el("section", { class: "panel", style: "border-color:var(--teal)" },
      el("h2", { text: "Professional review" }),
      el("p", { class: "small muted", text: `${p.professional}, ${p.profession}. ${formatDateTime(p.reviewed_at)}` }),
      el("p", {}, el("b", { text: p.recommendation })),
      el("p", { style: "white-space:pre-line", text: p.advice }));
  }
  if (session.referral) {
    return section("Professional review", el("p", { class: "muted", text: `Shared for review. Status: ${session.referral.status_label}.` }),
      el("p", { class: "small muted", text: "You'll get a notification when a professional responds." }));
  }
  const button = el("button", { class: "btn btn-quiet", type: "button", text: "Ask a professional to review this" });
  button.addEventListener("click", () => requestReview(session));
  return section("Want a second opinion?", el("p", { class: "muted", text: "Share this screening with a verified health professional, who can add advice to it." }), button);
}

function requestReview(session) {
  const note = el("textarea", { class: "input", id: "ref-note", maxlength: "1000", placeholder: "Anything else they should know (optional)", style: "min-height:90px" });
  const share = el("input", { type: "checkbox", checked: true });
  const consent = el("input", { type: "checkbox" });
  const ok = el("button", { class: "btn", type: "button", text: "Share for review" });
  const cancel = el("button", { class: "btn btn-quiet", type: "button", text: "Cancel" });
  const error = el("div", { class: "form-error", hidden: true });
  const dlg = el("dialog", { "aria-labelledby": "ref-title" },
    el("div", { class: "dialog-body" },
      el("h2", { id: "ref-title", style: "font-size:var(--step-2)", text: "Share with a professional" }),
      error,
      el("div", { class: "field" }, el("label", { for: "ref-note", text: "Note for the professional" }), note),
      el("label", { class: "check", style: "margin-top:1rem" }, share, el("span", { text: "Also share my health profile (genotype, allergies, conditions, medicines)" })),
      el("label", { class: "check", style: "margin-top:.6rem" }, consent, el("span", { text: "I agree to share this screening with a verified UNIMED AI health professional. I can withdraw this at any time from my profile." }))),
    el("div", { class: "dialog-actions" }, cancel, ok));
  document.body.append(dlg);
  cancel.addEventListener("click", () => { dlg.close(); dlg.remove(); });
  ok.addEventListener("click", async () => {
    try {
      await post("/referrals/", { screening: session.id, note: note.value.trim(), share_profile: share.checked, consent: consent.checked });
      dlg.close(); dlg.remove();
      toast("Shared for review.");
      load();
    } catch (err) {
      error.hidden = false;
      error.textContent = err.message;
    }
  });
  dlg.showModal();
  note.focus();
}

function reportProblem(session) {
  const reason = el("select", { class: "input", id: "rep-reason" },
    [["inaccurate", "The result seems wrong"], ["unsafe", "The advice seems unsafe"], ["offensive", "Offensive or inappropriate"], ["other", "Something else"]]
      .map(([v, t]) => el("option", { value: v, text: t })));
  const details = el("textarea", { class: "input", id: "rep-details", maxlength: "1000", style: "min-height:90px" });
  const ok = el("button", { class: "btn", type: "button", text: "Send report" });
  const cancel = el("button", { class: "btn btn-quiet", type: "button", text: "Cancel" });
  const dlg = el("dialog", { "aria-labelledby": "rep-title" },
    el("div", { class: "dialog-body" },
      el("h2", { id: "rep-title", style: "font-size:var(--step-2)", text: "Report a problem with this result" }),
      el("p", { class: "muted", text: "Reports go to the UNIMED AI team and help us correct the screening." }),
      el("div", { class: "field" }, el("label", { for: "rep-reason", text: "What's wrong?" }), reason),
      el("div", { class: "field" }, el("label", { for: "rep-details", text: "Details (optional)" }), details)),
    el("div", { class: "dialog-actions" }, cancel, ok));
  document.body.append(dlg);
  cancel.addEventListener("click", () => { dlg.close(); dlg.remove(); });
  ok.addEventListener("click", async () => {
    await post(`/screenings/${session.id}/result/report/`, { reason: reason.value, details: details.value.trim() });
    dlg.close(); dlg.remove();
    toast("Report sent. Thank you.");
  });
  dlg.showModal();
}

async function deleteScreening(session) {
  const ok = await confirmDialog({ title: "Delete this screening?", body: "It will be removed from your history permanently.", confirm: "Delete", danger: true });
  if (!ok) return;
  try {
    await del(`/screenings/${session.id}/`);
    location.href = "/app/history/";
  } catch (err) {
    toast(err.message, "error");
  }
}

function about(session) {
  const r = session.result;
  const report = el("button", { class: "link-btn", type: "button", text: "Report a problem with this result" });
  report.addEventListener("click", () => reportProblem(session));
  const remove = el("button", { class: "btn-ghost-danger btn btn-small", type: "button", text: "Delete screening" });
  remove.addEventListener("click", () => deleteScreening(session));
  const sources = r.clinical_guidance.sources;
  return el("section", { class: "panel panel-mist" },
    el("h2", { text: "About this result" }),
    el("p", { class: "small", text: r.disclaimer }),
    sources.length ? [el("h4", { text: "Guidance sources", style: "margin-top:1rem" }),
      el("ul", { class: "source-list" }, sources.map((s) => el("li", {}, s.url ? el("a", { href: s.url, target: "_blank", rel: "noopener", text: s.name }) : s.name,
        s.review_status === "approved" ? el("span", { class: "badge badge-teal", style: "margin-left:.4rem", text: "Clinically reviewed" }) : null)))] : null,
    el("p", { class: "small muted", style: "margin-top:1rem" },
      r.model.version ? `Screening model ${r.model.version}. ` : "",
      r.model.clinically_validated ? "Clinically validated." : "Not yet clinically validated."),
    el("div", { class: "row", style: "margin-top:1rem;justify-content:space-between" }, report, remove));
}

function emergencyView(session, line) {
  const r = session.result;
  const patterns = r.ai_findings;
  const crisis = r.kind === "crisis";
  return [
    el("div", { class: `emergency-screen${crisis ? " crisis-screen" : ""}`, role: "alert" },
      el("h1", { text: crisis ? "Please talk to someone now" : r.headline }),
      el("p", { text: r.explanation }),
      el("div", { class: "row", style: "margin:1.5rem 0" },
        line.phone ? el("a", { class: "btn", href: tel(line.phone) }, el("span", { html: icons.phone, style: "width:24px" }), `Call ${line.name}`) : null,
        el("a", { class: "btn", href: "/sos/", text: "Send my location to someone" })),
      el("ol", {}, r.clinical_guidance.next_steps.map((s) => el("li", { text: s })))),
    firstAid(r, "While you wait for help"),
    patterns.length ? el("section", { class: "panel", style: "margin-top:1.5rem" },
      el("h2", { text: "What else your answers resemble" }),
      el("p", { class: "small muted", text: `Your symptoms also match the pattern${patterns.length > 1 ? "s" : ""} below. Even if one of these turns out to be the cause, the warning sign above still needs urgent care. Severe malaria, for example, is itself an emergency.` }),
      patterns.map((f) => el("div", { class: "match" },
        el("div", { class: "match-head" },
          el("p", { class: "match-name", text: f.label }),
          el("span", { class: "row", style: "gap:0" }, el("span", { class: "meter", "data-level": f.strength, "aria-hidden": "true" }, el("i"), el("i"), el("i")), el("span", { class: "meter-label", text: f.strength_label }))),
        f.explanation ? el("p", { class: "small muted", style: "margin:.35rem 0 0", text: f.explanation }) : null))) : null,
    el("div", { class: "result-grid" },
      el("div", { class: "stack", style: "--gap:1.5rem" }, warnings({ ...r, warning_signs: r.warning_signs.filter((w) => w.label !== r.headline) }), reported(session)),
      el("div", { class: "stack", style: "--gap:1.5rem" }, careNearby(r), followUp(session), about(session),
        el("a", { class: "btn btn-quiet", href: `/app/screening/summary/?id=${session.id}`, text: "Show this to the nurse" }),
        el("a", { class: "btn btn-quiet", href: "/app/", text: "Back to home" }))),
  ];
}

function normalView(session) {
  const r = session.result;
  return [
    el("ol", { class: "stepper", "aria-label": "Screening progress" },
      el("li", { class: "done", text: "Your symptoms" }), el("li", { class: "done", text: "A few questions" }), el("li", { "aria-current": "step", text: "Your result" })),
    tag(r),
    followUp(session),
    el("p", { class: "row", style: "margin-top:1rem" },
      el("a", { class: "btn btn-quiet btn-small", href: `/app/screening/summary/?id=${session.id}`, text: "Show this to the nurse" }),
      r.urgency !== "self_care" ? el("a", { class: "btn btn-quiet btn-small", href: "/care/", text: "Find care near you" }) : null),
    r.uncertainty_note ? el("div", { class: "notice notice-warn", style: "margin-top:1.25rem" }, el("span", { class: "notice-icon", html: icons.info }), el("p", { text: r.uncertainty_note })) : null,
    firstAid(r, "First aid: what to do now"),
    el("h2", { style: "font-size:var(--step-3);margin-top:2.5rem", text: "About your result" }),
    el("div", { class: "result-grid", style: "margin-top:1rem" },
      el("div", { class: "stack", style: "--gap:1.5rem" }, guidance(r), findings(r)),
      el("div", { class: "stack", style: "--gap:1.5rem" }, careNearby(r), warnings(r), reported(session), reviewPanel(session), about(session))),
    el("p", { class: "row", style: "margin-top:2rem" }, el("a", { class: "btn", href: "/app/screening/new/", text: "Start another screening" }), el("a", { class: "btn btn-quiet", href: "/app/", text: "Back to home" })),
  ];
}

async function load() {
  try {
    const session = await get(`/screenings/${id}/`);
    if (session.status === "awaiting_answers") return location.replace(`/app/screening/questions/?id=${id}`);
    const { emergency_line: line } = await getConfig();
    mount(root, session.result.outcome === "emergency" ? emergencyView(session, line) : normalView(session));
    applyContacts(root);
    document.title = `${URGENCY[session.result.urgency].label} | UNIMED AI`;
  } catch (err) {
    mount(root, el("div", { class: "empty" }, el("p", { text: err.status === 404 ? "This screening doesn't exist or has been deleted." : err.message }), el("a", { href: "/app/history/", text: "Go to your history" })));
  }
}

load();
