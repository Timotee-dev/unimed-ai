import { get } from "../api.js";
import { publicShell } from "../shell.js";
import { $, el, mount, urgencyDot, URGENCY } from "../ui.js";

publicShell();

get("/health/conditions/").then((conditions) => {
  mount($("#condition-list"), conditions.map((c) =>
    el("li", { style: "padding:.7rem 0" },
      el("div", { class: "row-between" }, el("b", { text: c.name }),
        el("span", { class: "row small muted", style: "gap:.4rem" }, urgencyDot(c.baseline_urgency), URGENCY[c.baseline_urgency]?.short || "")),
      el("span", { class: "small muted", text: c.summary }))));
}).catch(() => mount($("#condition-list"), el("li", { class: "muted", text: "Couldn't load the list. Try again later." })));
