import { get } from "../api.js";
import { appShell } from "../shell.js";
import { $, el, formatDateTime, mount, param, URGENCY } from "../ui.js";
import { canPrint, canShare, shareText } from "../native.js";

const me = await appShell();
const id = param("id");
$("#back-link").href = `/app/screening/result/?id=${id}`;
const root = $("#summary");
const p = me.profile ? me.profile : (await get("/users/me/")).profile;
const set = (v) => (v && v !== "unknown" ? v : "Not given");

function row(label, value) {
  return [el("dt", { text: label }), el("dd", { text: value })];
}

function plainText(s, r) {
  const yes = s.reported_symptoms.filter((x) => x.present).map((x) => x.name).join(", ");
  const no = s.reported_symptoms.filter((x) => !x.present).map((x) => x.name).join(", ");
  return [
    `UNIMED AI screening summary (not a diagnosis)`,
    `${me.first_name} ${me.last_name}, ${p.age ?? "age not given"}, ${p.sex || "sex not given"}. Genotype ${set(p.genotype)}, blood group ${set(p.blood_group)}.`,
    p.allergies ? `Allergies: ${p.allergies}` : "",
    `Screened ${formatDateTime(s.created_at)}. Duration ${s.duration_label}. Severity ${s.severity_label.split(":")[0]}.${s.temperature_c ? ` Temp ${s.temperature_c} C.` : ""}`,
    `Symptoms: ${yes}.`, no ? `Denied: ${no}.` : "",
    `Result: ${URGENCY[r.urgency].label}. ${r.headline}.`,
    r.warning_signs.length ? `Warning signs: ${r.warning_signs.map((w) => w.label).join(", ")}.` : "",
  ].filter(Boolean).join("\n");
}

try {
  const s = await get(`/screenings/${id}/`);
  const r = s.result;
  if (!r) throw new Error("This screening isn't finished yet.");
  const fa = r.first_aid || {};
  mount(root,
    el("h1", { text: "Screening summary" }),
    el("p", { class: "muted", text: `UNIMED AI, ${formatDateTime(s.created_at)}. This is a preliminary screening based on what the patient reported. It is not a diagnosis.` }),
    el("div", { class: `summary-banner urg urg-${r.urgency}` }, el("b", { text: URGENCY[r.urgency].label }), el("div", { text: r.headline })),

    el("h2", { text: "Patient" }),
    el("dl", { class: "kv" },
      row("Name", `${me.first_name} ${me.last_name}`), row("Age", p.age !== null && p.age !== undefined ? `${p.age}` : "Not given"),
      row("Sex", set(p.sex)), row("Genotype", set(p.genotype)), row("Blood group", set(p.blood_group)),
      row("Allergies", p.allergies || "None listed"), row("Long-term conditions", p.chronic_conditions || "None listed"),
      row("Regular medicines", p.current_medications || "None listed"),
      row("Emergency contact", p.emergency_contact_phone ? `${p.emergency_contact_name || ""} ${p.emergency_contact_phone}`.trim() : "Not given")),

    el("h2", { text: "What the patient reported" }),
    el("dl", { class: "kv" },
      row("Symptoms", s.reported_symptoms.filter((x) => x.present).map((x) => x.name).join(", ") || "None"),
      row("Said they don't have", s.reported_symptoms.filter((x) => !x.present).map((x) => x.name).join(", ") || "Not asked"),
      row("How long", s.duration_label), row("How bad", s.severity_label.split(":")[0]),
      row("Temperature", s.temperature_c ? `${s.temperature_c} °C (self-measured)` : "Not measured"),
      row("Pregnancy", s.is_pregnant === true ? "Possible" : s.is_pregnant === false ? "No" : "Not answered"),
      s.description ? row("In their words", `"${s.description}"`) : null),

    el("h2", { text: "Screening result" }),
    el("dl", { class: "kv" },
      row("Urgency", URGENCY[r.urgency].label),
      r.warning_signs.length ? row("Warning signs", r.warning_signs.map((w) => w.label).join("; ")) : null,
      r.ai_findings.length ? row("For the health worker: patterns matched (not a diagnosis)", r.ai_findings.map((f) => `${f.label} (${f.strength_label.toLowerCase()})`).join("; ")) : null,
      r.risk_factors.length ? row("Risk factors", r.risk_factors.join("; ")) : null,
      row("Model", `${r.model.version || "knowledge-base scoring"}, ${r.model.clinically_validated ? "clinically validated" : "not yet clinically validated"}`)),

    el("h2", { text: "First aid and medicines advised" }),
    (fa.guides || []).length ? el("p", {}, el("b", { text: "Guides shown: " }), fa.guides.map((g) => g.title).join(", ")) : null,
    (fa.medicines || []).length ? el("ul", { class: "bullets" }, fa.medicines.map((m) => el("li", { text: m.safe ? `${m.name}: ${m.dose}` : `Advised not to take ${m.name}: ${m.reasons.join("; ")}` }))) : el("p", { class: "muted", text: "No medicines advised." }),

    s.follow_up?.response ? [el("h2", { text: "Follow-up" }), el("p", { text: `${formatDateTime(s.follow_up.answered_at)}: feeling ${s.follow_up.response_label.toLowerCase()}.${s.follow_up.note ? ` "${s.follow_up.note}"` : ""}` })] : null,
    r.professional_assessment ? [el("h2", { text: "Professional review" }), el("p", { text: `${r.professional_assessment.professional} (${r.professional_assessment.profession}): ${r.professional_assessment.recommendation}. ${r.professional_assessment.advice}` })] : null,
    el("p", { class: "small subtle", style: "margin-top:2rem", text: `Screening reference ${s.id}` }));

  const print = $("#print-btn");
  if (canPrint()) print.addEventListener("click", () => window.print());
  else print.hidden = true;
  if (canShare()) {
    const share = $("#share-btn");
    share.hidden = false;
    share.addEventListener("click", () => shareText("UNIMED AI screening summary", plainText(s, r)).catch(() => {}));
  }
} catch (err) {
  mount(root, el("div", { class: "form-error", text: err.message }));
}
