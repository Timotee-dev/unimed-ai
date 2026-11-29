import { applyContacts } from "../contacts.js";
import { post } from "../api.js";
import { $, busy, clearFormErrors, formData, showFormErrors } from "../ui.js";

const form = $("#register-form");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const data = formData(form);
  data.accept_terms = form.elements.accept_terms.checked;
  data.accept_data_processing = form.elements.accept_data_processing.checked;
  if (!data.accept_terms || !data.accept_data_processing) {
    showFormErrors(form, { message: "Tick both boxes to continue. We need your consent to process health information." });
    return;
  }
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Creating account...");
  try {
    await post("/auth/register/", data);
    let draft = "";
    try { draft = sessionStorage.getItem("unimed.draft") || ""; } catch { /* ignore */ }
    location.href = draft ? "/app/screening/new/" : "/app/?welcome=1";
  } catch (err) {
    showFormErrors(form, err);
    busy(button, false);
  }
});

applyContacts();
