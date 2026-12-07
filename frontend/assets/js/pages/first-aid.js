import { IS_APP } from "../runtime-config.js";
import { get } from "../api.js";
import { levelClass } from "../first-aid-ui.js";
import { publicShell } from "../shell.js";
import { $, el, mount } from "../ui.js";

publicShell();

const GROUPS = [
  ["emergency", "Emergencies: act now"],
  ["urgent", "Urgent: needs care soon"],
  ["minor", "Everyday problems"],
];
const guides = await get("/health/first-aid/");

function render(query) {
  const q = query.trim().toLowerCase();
  const match = (g) => !q || [g.title, g.summary, ...g.keywords].join(" ").toLowerCase().includes(q);
  const groups = GROUPS.map(([sev, label]) => {
    const items = guides.filter((g) => g.severity === sev && match(g));
    if (!items.length) return null;
    return el("section", { class: "fa-group" },
      el("h2", {}, el("span", { class: `${levelClass(sev)} urg-dot`, "aria-hidden": "true" }), label),
      el("ul", { class: "fa-grid" }, items.map((g) => el("li", {}, el("a", { href: `/first-aid/guide/?code=${g.code}` }, el("b", { text: g.title }), el("span", { text: g.summary }))))));
  }).filter(Boolean);
  mount($("#fa-list"), groups.length ? groups : el("div", { class: "empty" },
    el("p", { text: `No guide matches "${query}". Try another word, such as bleeding, breathing, burn or fever.` }),
    el("a", { href: "/register/", text: "Or describe how you feel in a screening" })));
}

$("#fa-q").addEventListener("input", (e) => render(e.target.value));
render("");

if (IS_APP) {
  let saved = null;
  try { saved = localStorage.getItem("unimed.guides-saved"); } catch { /* storage blocked */ }
  $("#offline-ready").hidden = !saved;
} else if ("serviceWorker" in navigator) {
  navigator.serviceWorker.ready.then(() => { $("#offline-ready").hidden = false; }).catch(() => {});
}
