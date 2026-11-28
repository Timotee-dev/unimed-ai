import { get } from "../api.js";
import { appShell } from "../shell.js";
import { $, el, mount } from "../ui.js";

await appShell({ roles: ["patient", "professional", "admin"] });
const items = await get("/health/education/");
mount($("#articles"), items.map((a) =>
  el("article", { class: "panel", id: a.code, style: "margin-bottom:1.25rem;scroll-margin-top:1.5rem" },
    el("h2", { style: "font-size:var(--step-2)", text: a.title }),
    el("p", { class: "muted", text: a.summary }),
    el("ul", { class: "bullets" }, a.steps.map((s) => el("li", { text: s }))),
    el("p", { class: "small subtle", style: "margin:1rem 0 0" }, "Source: ", a.source_url ? el("a", { href: a.source_url, target: "_blank", rel: "noopener", text: a.source_name }) : a.source_name))));
if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
