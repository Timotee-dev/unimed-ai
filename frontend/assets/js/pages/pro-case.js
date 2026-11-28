import { get, post } from "../api.js";
import { appShell } from "../shell.js";
import { $, busy, clearFormErrors, el, formatDateTime, mount, param, showFormErrors, toast, URGENCY } from "../ui.js";

await appShell({ roles: ["professional"] });
const id = param("id");
const root = $("#case");
const cap = (t) => (t ? String(t)[0].toUpperCase() + String(t).slice(1) : t);
const ANSWER = { yes: "Yes", no: "No", unsure: "Not sure" };

function panel(title, ...children) {
  return el("section", { class: "panel" }, el("h2", { text: title }), ...children);
}

function reviewForm(c) {
  const form = el("form", { class: "panel", novalidate: true, style: "border-color:var(--blue)" },
    el("h2", { text: "Your review" }),
    el("div", { class: "form-error", role: "alert", tabindex: "-1", hidden: true }),
    el("div", { class: "field" }, el("label", { for: "r-rec", text: "Recommendation" }),
      el("select", { class: "input", id: "r-rec", name: "recommendation" },
        [["clinic_visit", "Visit the health centre for assessment"], ["tests", "Get specific tests done"], ["self_care", "Self-care is appropriate"], ["urgent_care", "Seek urgent care today"], ["emergency", "Go to emergency now"]]
          .map(([v, t]) => el("option", { value: v, text: t })))),
    el("div", { class: "field" }, el("label", { for: "r-advice", text: "Advice to the patient" }), el("p", { class: "hint", text: "The patient will see this on their result." }),
      el("textarea", { class: "input", id: "r-advice", name: "advice_to_patient", required: true, maxlength: "2000" })),
    el("div", { class: "field" }, el("label", { for: "r-notes", text: "Clinical notes" }), el("p", { class: "hint", text: "Kept with the case. Not shown to the patient." }),
      el("textarea", { class: "input", id: "r-notes", name: "assessment_notes", required: true, maxlength: "4000" })),
    el("fieldset", { class: "fieldset", style: "margin-top:1.1rem" }, el("legend", { text: "Do you broadly agree with the screening result?" }),
      el("div", { class: "answer-set" }, [["true", "Yes"], ["false", "No"], ["", "Can't say"]].map(([v, t]) => el("label", {}, el("input", { type: "radio", name: "agrees", value: v }), el("span", { text: t }))))),
    el("p", { style: "margin-top:1.5rem" }, el("button", { class: "btn", type: "submit", text: "Send review to patient" })));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearFormErrors(form);
    const agrees = form.elements.agrees.value;
    const button = form.querySelector("button[type=submit]");
    busy(button, true, "Sending...");
    try {
      await post(`/professionals/cases/${c.id}/review/`, {
        recommendation: form.elements.recommendation.value,
        advice_to_patient: form.elements.advice_to_patient.value.trim(),
        assessment_notes: form.elements.assessment_notes.value.trim(),
        agrees_with_screening: agrees === "" ? null : agrees === "true",
      });
      toast("Review sent to the patient.");
      load();
    } catch (err) {
      showFormErrors(form, err);
      busy(button, false);
    }
  });
  return form;
}

async function load() {
  let c;
  try {
    c = await get(`/professionals/cases/${id}/`);
  } catch (err) {
    mount(root, el("div", { class: "form-error", text: err.message }));
    return;
  }
  const s = c.screening;
  const r = c.ai_result;
  const p = c.patient;
  const profileRows = [["Age", p.age], ["Sex", cap(p.sex)], ["Genotype", p.genotype], ["Blood group", p.blood_group], ["Allergies", p.allergies], ["Long-term conditions", p.chronic_conditions], ["Medicines", p.current_medications]]
    .filter(([, v]) => v !== undefined && v !== null && v !== "");
  mount(root,
    el("div", { class: "main-head" },
      el("h1", { text: `${p.first_name}'s screening` }),
      el("p", { class: "muted", text: `Shared ${formatDateTime(c.created_at)}. ${c.status_label}.` })),
    el("div", { class: "result-grid", style: "margin-top:0" },
      el("div", { class: "stack", style: "--gap:1.5rem" },
        panel("Reported by the patient",
          c.patient_note ? el("div", { class: "notice", style: "margin-bottom:1rem" }, el("p", {}, el("b", { text: "Note: " }), c.patient_note)) : null,
          s.description ? el("p", {}, "In their words: ", el("q", { text: s.description })) : null,
          el("div", { class: "chips" }, s.reported_symptoms.filter((x) => x.present).map((x) => el("span", { class: "chip", text: x.name }))),
          el("p", { class: "small muted", style: "margin:1rem 0 .4rem", text: "Denied:" }),
          el("div", { class: "chips" }, s.reported_symptoms.filter((x) => !x.present).map((x) => el("span", { class: "chip chip-no", text: x.name }))),
          el("dl", { class: "kv small", style: "margin-top:1.25rem" },
            el("dt", { text: "Duration" }), el("dd", { text: s.duration }),
            el("dt", { text: "Severity" }), el("dd", { text: s.severity }),
            el("dt", { text: "Temperature" }), el("dd", { text: s.temperature_c ? `${s.temperature_c} °C` : "Not measured" }),
            el("dt", { text: "Pregnancy" }), el("dd", { text: s.is_pregnant === true ? "Possible" : s.is_pregnant === false ? "No" : "Not answered" }))),
        panel("Follow-up answers", el("div", { class: "table-wrap" }, el("table", {},
          el("thead", {}, el("tr", {}, el("th", { text: "Question" }), el("th", { text: "Answer" }))),
          el("tbody", {}, s.answers.map((a) => el("tr", {}, el("td", { text: a.question }), el("td", { text: ANSWER[a.answer] || a.answer }))))))),
        c.review ? panel("Your review", el("p", {}, el("b", { text: "Advice sent: " }), c.review.advice_to_patient), el("p", { class: "muted", style: "white-space:pre-line", text: c.review.assessment_notes })) : (c.assigned_to_me ? reviewForm(c) : null)),
      el("div", { class: "stack", style: "--gap:1.5rem" },
        r ? el("section", { class: `panel urg urg-${r.urgency}`, style: "border-left:6px solid var(--band)" },
          el("h2", { text: "AI screening result" }),
          el("p", { class: "urg-text", text: URGENCY[r.urgency].label }),
          el("p", {}, el("b", { text: r.headline })),
          r.ai_findings.length ? el("ul", { class: "bullets" }, r.ai_findings.map((f) => el("li", { text: `${f.label}: ${f.strength_label.toLowerCase()}` }))) : null,
          r.warning_signs.length ? [el("h4", { text: "Warning signs", style: "margin-top:1rem" }), el("ul", { class: "bullets" }, r.warning_signs.map((w) => el("li", { text: w.label })))] : null,
          el("p", { class: "small muted", style: "margin-top:1rem", text: `Model ${r.model.version || "fallback"}. ${r.model.clinically_validated ? "Clinically validated." : "Not clinically validated."}` })) : null,
        panel("Patient", profileRows.length ? el("dl", { class: "kv" }, profileRows.map(([k, v]) => [el("dt", { text: k }), el("dd", { text: String(v) })])) : el("p", { class: "muted", text: "The patient chose not to share their health profile." })))));
}

load();
