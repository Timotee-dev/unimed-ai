import { el, relative, urgencyDot, URGENCY } from "./ui.js";

export function historyItem(s, { checkbox } = {}) {
  const urgency = s.urgency || "none";
  const label = s.urgency ? URGENCY[s.urgency].short : s.status === "awaiting_answers" ? "Not finished" : "";
  const href = s.status === "awaiting_answers" ? `/app/screening/questions/?id=${s.id}` : `/app/screening/result/?id=${s.id}`;
  const link = el("a", { class: "history-item", href },
    urgencyDot(urgency),
    el("div", {},
      el("b", { text: s.top_finding || "Screening in progress" }),
      el("span", { class: "syms", text: s.symptoms.slice(0, 4).join(", ") + (s.symptoms.length > 4 ? ` and ${s.symptoms.length - 4} more` : "") })),
    el("span", { class: "when" }, relative(s.created_at), label ? el("span", { class: `urg urg-${urgency} urg-text`, style: "display:block;text-align:right", text: label }) : null));
  if (!checkbox) return el("li", {}, link);
  return el("li", { style: "display:grid;grid-template-columns:auto 1fr;align-items:center;gap:.5rem" }, checkbox, link);
}

export function fillIcons(root, icons) {
  root.querySelectorAll("[data-icon]").forEach((node) => { node.innerHTML = icons[node.dataset.icon] || ""; });
}
