// Rendering for first-aid guides, symptom relief and medicine cards.
// Used by the public guide pages and by screening results.
import { el } from "./ui.js";

const LEVEL = { emergency: "emergency", urgent: "urgent", minor: "self_care" };

export function levelClass(severity) {
  return `urg urg-${LEVEL[severity] || "self_care"}`;
}

export function guideCard(g, { open = false } = {}) {
  return el("article", { class: `guide-card ${levelClass(g.severity)}` },
    el("h3", { text: g.title }),
    el("p", { class: "muted", text: g.summary }),
    el("ol", { class: "guide-steps compact" }, g.steps.map((s) => el("li", { text: s }))),
    g.do_not.length ? el("details", { open: open || null }, el("summary", { text: "Don't do this" }), el("ul", { class: "dont", style: "margin-top:.6rem" }, g.do_not.map((s) => el("li", { text: s })))) : null,
    g.get_help.length ? el("details", { open: open || null }, el("summary", { text: "Get help straight away if" }), el("ul", { class: "bullets", style: "margin-top:.6rem" }, g.get_help.map((s) => el("li", { text: s })))) : null,
    el("p", { class: "small", style: "margin:.9rem 0 0" }, el("a", { href: `/first-aid/guide/?code=${g.code}`, text: "Open the full guide" }),
      g.tool === "cpr_metronome" ? " (with a CPR rhythm helper)" : ""));
}

export function reliefPanel(items) {
  if (!items.length) return null;
  return el("section", { class: "panel relief" },
    el("h2", { text: "Ease your symptoms" }),
    items.map((r, i) => el("details", { open: i < 2 || null },
      el("summary", { text: r.name }),
      el("ul", { class: "bullets" }, r.steps.map((s) => el("li", { text: s }))))));
}

export function medicineCard(m) {
  if (m.safe === false) {
    return el("div", { class: "med med-blocked" },
      el("h4", { text: `Don't take ${m.name.split(" (")[0].toLowerCase()} for now` }),
      el("p", { text: `Because ${m.reasons.join(", and ")}.` }));
  }
  return el("div", { class: "med" },
    el("h4", { text: m.name }),
    el("p", { class: "for", text: m.for }),
    el("dl", {},
      el("dt", { text: "Dose" }), el("dd", { text: m.dose }),
      el("dt", { text: "Limit" }), el("dd", { text: m.max }),
      el("dt", { text: "How" }), el("dd", { text: m.how })),
    m.notes?.length ? el("ul", { class: "bullets small", style: "margin-top:.6rem" }, m.notes.map((n) => el("li", { text: n }))) : null,
    m.avoid_if?.length ? el("p", { class: "small muted", style: "margin:.6rem 0 0" }, `Don't take it if ${m.avoid_if.join("; ")}.`) : null);
}

export function medicinesPanel(meds, note) {
  if (!meds.length && !note) return null;
  return el("section", { class: "panel" },
    el("h2", { text: "Medicines" }),
    note ? el("div", { class: "notice notice-warn", style: "margin-bottom:1rem" }, el("p", { text: note })) : null,
    el("div", { class: "meds" }, meds.map(medicineCard)),
    el("p", { class: "small muted", style: "margin:1rem 0 0", text: "Doses are for adults and young people aged 16 and over. Read the pack, and ask a pharmacist if you take other medicines or have a long-term condition." }));
}
