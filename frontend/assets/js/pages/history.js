import { get } from "../api.js";
import { historyItem } from "../screening-ui.js";
import { appShell } from "../shell.js";
import { $, el, formatDateTime, mount, urgencyDot, URGENCY } from "../ui.js";

await appShell();
const list = $("#history");
const more = $("#more-btn");
const picked = new Map();
const DURATION = { less_than_day: "Less than a day", "1_3_days": "1 to 3 days", "4_7_days": "4 to 7 days", more_than_week: "More than a week" };
const cap = (t) => (t ? t[0].toUpperCase() + t.slice(1) : "");
let page = 1;
let items = [];

function renderCompare() {
  const box = $("#compare");
  if (picked.size < 2) {
    mount(box, picked.size === 1 ? el("p", { class: "small muted", style: "margin-bottom:1rem", text: "Choose one more screening to compare." }) : null);
    return;
  }
  const [a, b] = [...picked.values()].sort((x, y) => new Date(x.created_at) - new Date(y.created_at));
  const row = (label, fa, fb) => el("tr", {}, el("th", { scope: "row", text: label }), el("td", {}, fa(a)), el("td", {}, fb ? fb(b) : fa(b)));
  const all = (s) => new Set(s.symptoms);
  const diff = (s, other) => s.symptoms.map((n) => el("span", { class: all(other).has(n) ? "chip chip-same" : "chip", style: "margin:0 .25rem .25rem 0", text: n }));
  mount(box, el("section", { class: "panel", style: "margin-bottom:1.5rem" },
    el("div", { class: "row-between" }, el("h2", { style: "margin:0", text: "Comparison" }), el("button", { class: "link-btn", type: "button", onclick: () => { picked.clear(); render(); }, text: "Clear" })),
    el("p", { class: "small muted", text: "Highlighted symptoms are new or no longer present compared with the other screening." }),
    el("div", { class: "table-wrap" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", { text: "" }), el("th", { text: "Earlier" }), el("th", { text: "Later" }))),
      el("tbody", {},
        row("Date", (s) => formatDateTime(s.created_at)),
        row("Urgency", (s) => s.urgency ? el("span", { class: "row", style: "gap:.4rem" }, urgencyDot(s.urgency), URGENCY[s.urgency].short) : "Not finished"),
        row("Main finding", (s) => s.top_finding || ""),
        row("Symptoms", (s) => diff(s, b), (s) => diff(s, a)),
        row("Duration", (s) => DURATION[s.duration] || s.duration),
        row("Severity", (s) => cap(s.severity)))))));
}

function render() {
  if (!items.length) {
    mount(list, el("li", { class: "empty" }, el("p", { text: "No screenings yet." }), el("a", { href: "/app/screening/new/", text: "Start a screening" })));
    return;
  }
  mount(list, items.map((s) => {
    const box = el("input", { type: "checkbox", "aria-label": `Compare screening from ${formatDateTime(s.created_at)}`, style: "width:20px;height:20px;accent-color:var(--blue)" });
    box.checked = picked.has(s.id);
    box.disabled = !s.urgency || (!box.checked && picked.size >= 2);
    box.addEventListener("change", () => {
      if (box.checked) picked.set(s.id, s);
      else picked.delete(s.id);
      render();
    });
    return historyItem(s, { checkbox: box });
  }));
  renderCompare();
}

async function load() {
  const data = await get(`/screenings/?page=${page}`);
  items = items.concat(data.results);
  more.hidden = !data.next;
  render();
}

more.addEventListener("click", () => { page += 1; load(); });
load().catch((err) => mount(list, el("li", { class: "form-error", text: err.message })));
