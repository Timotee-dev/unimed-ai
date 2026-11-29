import { get, post } from "./api.js";
import { confirmDialog, el, formatDate, formatDateTime, mount, toast } from "./ui.js";

const LEVEL = { high: "emergency", watch: "urgent" };

function alertItem(a, refresh) {
  const act = (status, label) => el("button", {
    class: status === "closed" ? "btn btn-quiet btn-small" : "btn btn-small", type: "button", text: label,
    onclick: async () => {
      const note = await confirmDialog({ title: `${label}: ${a.name} in ${a.area}`, body: status === "closed" ? "Close this alert once the cases have been followed up." : "Record what the health centre is doing about it.", confirm: label, input: { label: "Note", value: a.note || "" } });
      if (note === null) return;
      try {
        await post(`/surveillance/alerts/${a.id}/`, { status, note });
        toast(status === "closed" ? "Alert closed." : "Alert acknowledged.");
        refresh();
      } catch (err) { toast(err.message, "error"); }
    },
  });
  return el("li", { class: `outbreak-alert level-${LEVEL[a.level] || "see_soon"}` },
    el("div", { class: "row-between", style: "align-items:baseline" },
      el("h3", { text: `${a.name}: ${a.count} in ${a.area}` }),
      el("span", { class: "badge", text: a.status_label })),
    el("p", { class: "small muted", style: "margin:.25rem 0 .5rem", text: `Counted over ${a.window_days} days from ${formatDate(a.window_start)}. Raised ${formatDateTime(a.created_at)}.` }),
    el("p", { style: "margin:0 0 .5rem", text: a.concern }),
    el("p", { class: "small", style: "margin:0 0 .75rem" }, el("b", { text: "What to do: " }), a.action),
    a.note ? el("p", { class: "small notice", text: `${a.handled_by || "Staff"}: ${a.note}` }) : null,
    el("div", { class: "row" }, a.status === "open" ? act("acknowledged", "Acknowledge") : null, act("closed", "Close")));
}

function signalRow(s) {
  const max = Math.max(1, ...s.weekly);
  return el("tr", {},
    el("td", {}, el("b", { text: s.name }), el("br"), el("span", { class: "small subtle", text: `Alert at ${s.threshold} in ${s.window_days} days, per area` })),
    el("td", { class: "num", text: String(s.total) }),
    el("td", { class: "small" }, s.by_area.length
      ? s.by_area.map((b) => el("div", { style: b.over ? "color:var(--t-emergency);font-weight:600" : "", text: `${b.area}: ${b.count}` }))
      : el("span", { class: "subtle", text: "None" })),
    el("td", {}, el("div", { class: "bars bars-mini", role: "img", "aria-label": `Last 8 weeks: ${s.weekly.join(", ")}` },
      s.weekly.map((n) => el("span", { style: `height:${Math.max(4, (n / max) * 100)}%`, title: String(n) })))));
}

// Renders the whole outbreak view into `target`.
export async function outbreakView(target, { intro = true } = {}) {
  const refresh = () => outbreakView(target, { intro });
  const d = await get("/surveillance/");
  mount(target,
    intro && el("p", { class: "muted", text: "Counts come from anonymous screening patterns, grouped by the campus area people chose. A count is a reason to look closer, not a confirmed outbreak. No names are shown here." }),
    el("section", { class: "panel", style: "margin-bottom:1.5rem" },
      el("h2", { text: d.alerts.length ? `Open alerts (${d.alerts.length})` : "Open alerts" }),
      d.alerts.length ? el("ul", { class: "list outbreak-list" }, d.alerts.map((a) => alertItem(a, refresh)))
        : el("p", { class: "muted", style: "margin:0", text: "No open alerts. You'll get a notification if a pattern crosses its threshold." })),
    el("section", { class: "panel" },
      el("h2", { text: "Patterns being watched" }),
      el("div", { class: "table-wrap" }, el("table", {},
        el("thead", {}, el("tr", {}, ["Pattern", "#Cases", "By area", "Last 8 weeks"].map((h) => el("th", { text: h.replace("#", ""), class: h.startsWith("#") ? "num" : null })))),
        el("tbody", {}, d.signals.map(signalRow))))));
}
