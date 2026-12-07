import { post } from "./api.js";
import { el, formatDateTime, mount, toast } from "./ui.js";
import { cancelFollowUp } from "./native.js";

const CHOICES = [["better", "Better"], ["same", "About the same"], ["worse", "Worse"]];

// The "How are you feeling now?" card. onDone runs after an answer is saved.
export function followUpCard(item, { headline, onDone } = {}) {
  const box = el("section", { class: "followup", "aria-labelledby": `fu-${item.screening}` });
  const saw = el("input", { type: "checkbox" });
  const buttons = CHOICES.map(([value, label]) => el("button", {
    class: value === "worse" ? "btn btn-danger" : "btn btn-quiet", type: "button", text: label,
    onclick: async () => {
      try {
        const res = await post(`/screenings/${item.screening}/follow-up/`, { response: value, saw_health_worker: saw.checked });
        cancelFollowUp(item.screening);
        const a = res.advice;
        mount(box,
          el("h2", { text: a.title, style: a.level === "act" || a.level === "emergency" ? "color:var(--t-emergency)" : "" }),
          el("ul", { class: "bullets" }, a.steps.map((s) => el("li", { text: s }))),
          a.level === "act" || a.level === "emergency"
            ? el("p", { class: "row", style: "margin-top:1rem" }, el("a", { class: "btn btn-danger", href: "/care/", text: "Find care near you" }),
              el("a", { class: "btn btn-quiet", href: `/app/screening/summary/?id=${item.screening}`, text: "Open your screening summary" }), el("a", { class: "btn btn-quiet", href: "/sos/", text: "SOS" }))
            : null);
        onDone?.(res);
      } catch (err) {
        toast(err.message, "error");
      }
    },
  }));
  mount(box,
    el("h2", { id: `fu-${item.screening}`, text: "How are you feeling now?" }),
    el("p", { class: "muted", style: "margin:0", text: `Since your screening on ${formatDateTime(item.screened_at)}${headline || item.headline ? `: ${(headline || item.headline).toLowerCase()}` : ""}.` }),
    el("div", { class: "followup-choices" }, buttons),
    el("label", { class: "check", style: "margin-top:.85rem" }, saw, el("span", { text: "I've seen a health worker since then" })));
  return box;
}
