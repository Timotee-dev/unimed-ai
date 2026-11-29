import { applyContacts } from "../contacts.js";
import { post } from "../api.js";
import { $, busy, clearFormErrors, el, formData, param, showFormErrors } from "../ui.js";

const form = $("#reset-form");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Saving...");
  try {
    await post("/auth/password-reset/confirm/", { uid: param("uid"), token: param("token"), ...formData(form) });
    form.replaceChildren(el("div", { class: "form-ok", role: "status", text: "Password changed. You can sign in with it now." }),
      el("p", { style: "margin-top:1rem" }, el("a", { class: "btn", href: "/login/", text: "Sign in" })));
  } catch (err) {
    showFormErrors(form, err);
    busy(button, false);
  }
});

applyContacts();
