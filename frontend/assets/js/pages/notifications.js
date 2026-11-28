import { get, post } from "../api.js";
import { appShell } from "../shell.js";
import { $, el, mount, relative } from "../ui.js";

await appShell({ roles: ["patient", "professional", "admin"] });

async function load() {
  const data = await get("/notifications/");
  if (!data.results.length) {
    mount($("#notes"), el("li", { class: "empty" }, el("p", { text: "No notifications. You'll see updates here, such as when a professional reviews your screening." })));
    return;
  }
  mount($("#notes"), data.results.map((n) => {
    const link = el("a", { href: n.link || "#", style: "display:block;padding:1rem .25rem;text-decoration:none;color:var(--ink)" },
      el("div", { class: "row-between" }, el("b", { text: n.title }), el("span", { class: "small subtle", text: relative(n.created_at) })),
      n.body ? el("p", { class: "small muted", style: "margin:.25rem 0 0", text: n.body }) : null,
      !n.read_at ? el("span", { class: "badge badge-blue", style: "margin-top:.4rem", text: "New" }) : null);
    link.addEventListener("click", () => { if (!n.read_at) post(`/notifications/${n.id}/read/`); });
    return el("li", {}, link);
  }));
}

$("#read-all").addEventListener("click", async () => { await post("/notifications/read/"); load(); });
load();
