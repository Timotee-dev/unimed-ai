import { applyContacts } from "../contacts.js";
import { get, post } from "../api.js";
import { homeFor } from "../shell.js";
import { $, busy, clearFormErrors, formData, param, showFormErrors } from "../ui.js";

const form = $("#login-form");
const next = param("next");
const safeNext = next && next.startsWith("/") && !next.startsWith("//") ? next : null;

get("/users/me/").then((me) => location.replace(safeNext || homeFor(me))).catch(() => {});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Signing in...");
  try {
    const { user } = await post("/auth/login/", formData(form));
    location.href = safeNext || homeFor(user);
  } catch (err) {
    showFormErrors(form, err);
    busy(button, false);
  }
});

applyContacts();
