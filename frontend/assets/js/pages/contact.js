import { post } from "../api.js";
import { publicShell } from "../shell.js";
import { $, busy, clearFormErrors, el, formData, showFormErrors } from "../ui.js";

publicShell();

const form = $("#contact-form");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Sending...");
  try {
    await post("/notifications/contact/", formData(form));
    form.replaceChildren(el("div", { class: "form-ok", role: "status", text: "Message sent. We'll reply by email." }));
  } catch (err) {
    showFormErrors(form, err);
  } finally {
    busy(button, false);
  }
});
