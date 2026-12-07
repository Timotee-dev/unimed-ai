import { get } from "../api.js";
import { applyContacts, getConfig, tel } from "../contacts.js";
import { intlPhone, loadCard } from "../device-card.js";
import { icons } from "../icons.js";
import { publicShell } from "../shell.js";
import { $, el, mount, toast } from "../ui.js";
import { canShare, shareText } from "../native.js";

publicShell();
const line = await applyContacts();
if (!line.phone) $("#sos-no-line").hidden = false;

// Who to message: the medical ID saved on this phone, or the signed-in profile if online.
let card = loadCard();
if (!card) {
  try {
    const me = await get("/users/me/");
    const p = me.profile;
    card = { name: `${me.first_name} ${me.last_name}`.trim(), contact_name: p.emergency_contact_name, contact_phone: p.emergency_contact_phone };
  } catch { /* signed out or offline */ }
}
const contactName = card?.contact_name || "your emergency contact";
if (card?.contact_phone) {
  $("#sos-contact-text").textContent = `We'll prepare a message to ${contactName} with your location.`;
  mount($("#sos-calls"), $("#sos-calls").firstElementChild,
    el("a", { class: "btn btn-quiet sos-big", href: tel(card.contact_phone) }, el("span", { html: icons.phone }), `Call ${contactName}`));
  applyContacts($("#sos-calls"));
} else {
  $("#sos-contact-text").replaceChildren("You haven't saved an emergency contact on this phone. You can still send your location to anyone. ",
    el("a", { href: "/app/profile/", text: "Add a contact" }), ".");
}

function message(position) {
  const who = card?.name ? `SOS from ${card.name}: ` : "SOS: ";
  const where = position
    ? `My location: https://maps.google.com/?q=${position.coords.latitude.toFixed(6)},${position.coords.longitude.toFixed(6)} (accurate to about ${Math.round(position.coords.accuracy)} m).`
    : "I couldn't share my exact location.";
  return `${who}I need urgent medical help. ${where} Please come or send help. (Sent from UNIMED AI)`;
}

function showSend(text) {
  const enc = encodeURIComponent(text);
  const buttons = [];
  if (card?.contact_phone) {
    buttons.push(
      el("a", { class: "btn btn-whatsapp sos-big", href: `https://wa.me/${intlPhone(card.contact_phone)}?text=${enc}` }, `WhatsApp ${contactName}`),
      el("a", { class: "btn sos-big", href: `sms:${card.contact_phone.replace(/\s/g, "")}?body=${enc}` }, `Text ${contactName} (works without data)`));
  }
  buttons.push(
    el("a", { class: "btn btn-quiet", href: `https://wa.me/?text=${enc}` }, "Send on WhatsApp to someone else"),
    el("a", { class: "btn btn-quiet", href: `sms:?body=${enc}` }, "Send as a text to someone else"),
    canShare() ? el("button", { class: "btn btn-quiet", type: "button", text: "Send with another app",
      onclick: () => shareText("SOS", text).catch(() => {}) }) : null,
    el("button", { class: "btn btn-quiet", type: "button", onclick: async () => {
      try { await navigator.clipboard.writeText(text); toast("Message copied."); } catch { toast("Couldn't copy. Select the text below instead.", "error"); }
    } }, "Copy the message"));
  const box = $("#sos-send");
  mount(box, buttons, el("p", { class: "small muted", style: "margin:.25rem 0 0", text: text }));
  box.hidden = false;
}

$("#sos-locate").addEventListener("click", () => {
  const status = $("#sos-status");
  if (!("geolocation" in navigator)) {
    status.textContent = "This phone can't share location. You can still send a message.";
    showSend(message(null));
    return;
  }
  status.textContent = "Finding your location...";
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      status.textContent = `Location found (accurate to about ${Math.round(pos.coords.accuracy)} m).`;
      showSend(message(pos));
    },
    (err) => {
      status.textContent = err.code === 1
        ? "Location permission was refused. You can still send a message and describe where you are."
        : "Couldn't get your location. You can still send a message and describe where you are.";
      showSend(message(null));
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 },
  );
});

get("/health/first-aid/").then((guides) => {
  const pick = ["cpr", "choking", "severe_bleeding", "recovery_position", "seizure", "anaphylaxis"];
  mount($("#sos-guides"), pick.map((c) => guides.find((g) => g.code === c)).filter(Boolean).map((g) =>
    el("li", {}, el("a", { href: `/first-aid/guide/?code=${g.code}` }, el("b", { text: g.title }), el("span", { text: g.summary })))));
}).catch(() => {});
