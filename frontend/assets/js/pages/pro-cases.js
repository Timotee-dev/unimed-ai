import { get, post } from "../api.js";
import { appShell } from "../shell.js";
import { $, $$, el, mount, relative, toast, urgencyDot } from "../ui.js";

await appShell({ roles: ["professional"] });
let scope = "mine";

get("/professionals/me/").then((p) => {
  if (!p.accepting_cases) mount($("#pro-status"), el("div", { class: "notice notice-warn", style: "margin-bottom:1.5rem" }, el("p", { text: "You're not accepting new cases, so none will be assigned to you automatically." })));
}).catch(() => {});

async function load() {
  const list = $("#cases");
  mount(list, el("li", { class: "loading", text: "Loading..." }));
  const cases = await get(`/professionals/cases/?scope=${scope}`);
  if (!cases.length) {
    const msg = { mine: "No cases are assigned to you right now.", pool: "No unassigned requests. New ones are assigned automatically.", done: "You haven't reviewed any cases yet." }[scope];
    mount(list, el("li", { class: "empty" }, el("p", { text: msg })));
    return;
  }
  mount(list, cases.map((c) => {
    const claim = scope === "pool" ? el("button", { class: "btn btn-small", type: "button", text: "Take this case", onclick: async () => {
      await post(`/professionals/cases/${c.id}/claim/`);
      toast("Case assigned to you.");
      location.href = `/pro/case/?id=${c.id}`;
    } }) : null;
    const body = el("div", { style: "display:grid;grid-template-columns:auto 1fr auto;gap:1rem;align-items:center;padding:1rem .25rem" },
      urgencyDot(c.urgency),
      el("div", {}, el("b", { text: c.headline || "Screening" }), el("span", { class: "small muted", style: "display:block", text: `${c.patient_first_name}. ${c.urgency_label || ""}` })),
      el("span", { class: "small subtle", text: relative(c.created_at) }));
    return el("li", { class: "row-between" },
      scope === "pool" ? body : el("a", { href: `/pro/case/?id=${c.id}`, style: "flex:1;text-decoration:none;color:var(--ink)" }, body),
      claim);
  }));
}

$$(".tabs button").forEach((b) => b.addEventListener("click", () => {
  $$(".tabs button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
  scope = b.dataset.scope;
  load();
}));
load();
