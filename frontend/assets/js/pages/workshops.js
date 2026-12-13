import { get, post } from "../api.js";
import { publicShell } from "../shell.js";
import { $, busy, clearFormErrors, el, formData, mount, showFormErrors } from "../ui.js";

publicShell();

const naira = (n) => `₦${Number(n).toLocaleString("en-NG")}`;
const dayFmt = new Intl.DateTimeFormat("en-NG", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const timeFmt = new Intl.DateTimeFormat("en-NG", { hour: "numeric", minute: "2-digit" });

function when(w) {
  const start = new Date(w.starts_at);
  const end = new Date(start.getTime() + w.duration_minutes * 60000);
  return `${dayFmt.format(start)}, ${timeFmt.format(start)} to ${timeFmt.format(end)}`;
}

const list = $("#workshop-list");
const form = $("#book-form");
const done = $("#book-done");
let payment = "";
let chosen = null;

async function load() {
  try {
    const data = await get("/workshops/");
    payment = data.payment_instructions;
    if (!data.workshops.length) {
      mount(list, el("div", { class: "empty" },
        el("p", { text: "No workshop dates are open right now. New dates are added here as soon as they're set." }),
        el("p", {}, "Want one for your hostel, class or fellowship? ", el("a", { href: "/contact/", text: "Ask the team" }), ".")));
      return;
    }
    const tiles = data.workshops.map((w) => {
      const full = w.seats_left <= 0;
      const input = el("input", { type: "radio", name: "workshop", value: w.id, disabled: full });
      input.addEventListener("change", () => { chosen = w; });
      return el("label", { class: "choice" }, input, el("span", {},
        el("b", { text: when(w) }),
        `${w.venue}. ${naira(w.price)}. `,
        el("strong", { class: full ? "subtle" : "muted", style: "font-weight:600", text: full ? "Full" : `${w.seats_left} ${w.seats_left === 1 ? "place" : "places"} left` }),
        el("small", { class: "hint", style: "display:block;margin-top:.2rem", text: w.topics })));
    });
    mount(list, el("fieldset", { class: "fieldset" }, el("legend", { text: "Choose a date" }), el("div", { class: "choices", style: "grid-template-columns:1fr" }, tiles)));
    const first = list.querySelector("input:not([disabled])");
    if (first) { first.checked = true; first.dispatchEvent(new Event("change")); }
    form.hidden = false;
  } catch {
    mount(list, el("p", { class: "form-error", text: "Couldn't load the workshop dates. Check your connection and refresh the page." }));
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  if (!chosen) {
    showFormErrors(form, { message: "Choose a workshop date first." });
    return;
  }
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Booking...");
  try {
    const b = await post(`/workshops/${chosen.id}/book/`, formData(form));
    form.hidden = true;
    list.hidden = true;
    done.hidden = false;
    mount(done, el("div", { class: "panel", role: "status" },
      el("p", { class: "form-ok", text: "Your place is reserved." }),
      b.reference ? el("dl", { class: "kv", style: "margin-top:1rem" },
        el("dt", { text: "Booking reference" }), el("dd", { style: "font-size:var(--step-2);letter-spacing:0.04em", text: b.reference }),
        el("dt", { text: "Workshop" }), el("dd", { text: when(b.workshop) }),
        el("dt", { text: "Venue" }), el("dd", { text: b.workshop.venue }),
        el("dt", { text: "Price" }), el("dd", { text: naira(b.workshop.price) })) : null,
      el("p", { style: "margin-top:1rem", text: b.payment_instructions || payment }),
      el("p", { class: "hint", text: "Screenshot this page or write the reference down. You'll need it, with your phone number, to get your certificate." })));
  } catch (err) {
    showFormErrors(form, err);
  } finally {
    busy(button, false);
  }
});

const lookup = $("#lookup-form");
lookup.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(lookup);
  const out = $("#lookup-result");
  out.replaceChildren();
  const { ref, phone } = formData(lookup);
  const button = lookup.querySelector("button[type=submit]");
  busy(button, true, "Checking...");
  try {
    const qs = new URLSearchParams({ ref, phone });
    const b = await get(`/workshops/booking/?${qs}`);
    const rows = [
      ["Name", b.full_name], ["Workshop", when(b.workshop)], ["Venue", b.workshop.venue], ["Status", b.status_label],
    ];
    mount(out, el("dl", { class: "kv", style: "margin-top:1.25rem" }, rows.map(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
      b.status === "attended"
        ? el("p", { style: "margin-top:1rem" }, el("a", { class: "btn", href: `/workshops/certificate/?${qs}`, text: "View my certificate" }))
        : b.status === "pending" ? el("p", { class: "hint", style: "margin-top:1rem", text: b.payment_instructions }) : null);
  } catch (err) {
    showFormErrors(lookup, err);
  } finally {
    busy(button, false);
  }
});

load();
