import { applyContacts } from "../contacts.js";
import { post } from "../api.js";
import { $, el, mount, param } from "../ui.js";

const box = $("#verify-status");
post("/auth/verify-email/", { token: param("token") || "" })
  .then(() => mount(box, el("div", { class: "form-ok", text: "Your email is confirmed." }), el("p", { style: "margin-top:1rem" }, el("a", { class: "btn", href: "/app/", text: "Go to my dashboard" }))))
  .catch((err) => mount(box, el("div", { class: "form-error", text: err.message }), el("p", { style: "margin-top:1rem" }, el("a", { href: "/app/profile/", text: "Request a new link from your profile" }))));
box.classList.remove("loading");

applyContacts();
