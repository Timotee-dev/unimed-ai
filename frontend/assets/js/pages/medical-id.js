import { get } from "../api.js";
import { cardFromMe, clearCard, loadCard, saveCard } from "../device-card.js";
import { publicShell } from "../shell.js";
import { $, el, formatDate, mount, toast } from "../ui.js";

publicShell();
const root = $("#medical-id");
const dash = (v) => (v && v !== "unknown" ? v : "Not set");
const yearsOld = (c) => (c.age !== null && c.age !== undefined ? `${c.age} years` : "Not set");

function cardView(c, { live }) {
  const alerts = [];
  if (c.allergies) alerts.push(el("div", { class: "id-alert" }, el("b", { text: "Allergies: " }), c.allergies));
  if (c.chronic_conditions) alerts.push(el("div", { class: "id-alert", style: "border-left-color:var(--t-urgent);background:var(--t-urgent-wash)" }, el("b", { text: "Conditions: " }), c.chronic_conditions));
  return el("article", { class: "id-card", "aria-label": "Medical ID" },
    el("div", { class: "id-card-head" }, el("b", { text: c.name || "Medical ID" }), el("span", { class: "small", text: "UNIMED AI medical ID" })),
    el("div", { class: "id-card-body" },
      el("div", { class: "id-big" },
        el("div", {}, el("span", { text: "Blood group" }), el("b", { text: dash(c.blood_group) })),
        el("div", {}, el("span", { text: "Genotype" }), el("b", { text: dash(c.genotype) }))),
      alerts,
      el("dl", { class: "kv" },
        el("dt", { text: "Age" }), el("dd", { text: yearsOld(c) }),
        el("dt", { text: "Sex" }), el("dd", { text: c.sex ? c.sex[0].toUpperCase() + c.sex.slice(1) : "Not set" }),
        el("dt", { text: "Medicines" }), el("dd", { text: c.current_medications || "None listed" }),
        el("dt", { text: "Emergency contact" }), el("dd", {}, c.contact_phone
          ? el("a", { href: `tel:${c.contact_phone.replace(/[^\d+]/g, "")}`, text: `${c.contact_name || "Contact"}, ${c.contact_phone}` })
          : "Not set")),
      el("p", { class: "small subtle", style: "margin:1rem 0 0", text: live ? "From your profile." : `Saved on this phone ${formatDate(c.saved_at)}.` })));
}

async function render() {
  let me = null;
  try { me = await get("/users/me/"); } catch { /* offline or signed out */ }
  const saved = loadCard();

  if (me) {
    const card = cardFromMe(me);
    const toggle = el("button", { class: "btn", type: "button", text: saved ? "Update the copy on this phone" : "Save to this phone for offline use" });
    toggle.addEventListener("click", () => {
      if (saveCard(cardFromMe(me))) { toast("Saved. It will open even without internet."); render(); }
    });
    const remove = saved ? el("button", { class: "btn btn-quiet", type: "button", text: "Remove from this phone", onclick: () => { clearCard(); toast("Removed from this phone."); render(); } }) : null;
    mount(root,
      el("h1", { text: "Medical ID" }),
      el("p", { class: "lede", text: "Show this to a nurse or first-aider if you're unwell. Keep it up to date in your profile." }),
      cardView(card, { live: true }),
      el("div", { class: "row", style: "margin-top:1.5rem" }, toggle, remove, el("a", { class: "btn btn-quiet", href: "/app/profile/", text: "Edit details" })),
      el("p", { class: "small muted", style: "margin-top:1rem;max-width:40rem", text: "Saving puts a copy of this card on this phone only, so it works offline and in an emergency. Anyone using this phone can open it. It's removed when you sign out." }));
    return;
  }
  if (saved) {
    mount(root, el("h1", { text: "Medical ID" }), cardView(saved, { live: false }),
      el("p", { class: "row", style: "margin-top:1.5rem" }, el("a", { class: "btn btn-danger", href: "/sos/", text: "SOS: get help now" })));
    return;
  }
  mount(root, el("h1", { text: "Medical ID" }),
    el("div", { class: "empty" }, el("p", { text: "There's no medical ID saved on this phone. Sign in, fill in your health profile, then choose \"Save to this phone\"." }),
      el("a", { href: "/login/?next=/medical-id/", text: "Sign in" })));
}

render();
