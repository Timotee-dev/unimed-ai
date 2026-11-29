import { applyContacts } from "../contacts.js";
import { post } from "../api.js";
import { $, busy, clearFormErrors, el, formData, showFormErrors } from "../ui.js";

const form = $("#forgot-form");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Sending...");
  try {
    const res = await post("/auth/password-reset/", formData(form));
    form.replaceChildren(el("div", { class: "form-ok", role: "status", text: res.message }), el("p", {}, el("a", { href: "/login/", text: "Back to sign in" })));
  } catch (err) {
    showFormErrors(form, err);
    busy(button, false);
  }
});

applyContacts();
