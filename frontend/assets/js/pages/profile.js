import { api, del, get, patch, post } from "../api.js";
import { appShell, signOut } from "../shell.js";
import { $, busy, clearFormErrors, confirmDialog, el, formatDate, mount, showFormErrors, toast } from "../ui.js";

const me = await appShell({ roles: ["patient", "professional", "admin"] });
const PROFILE_FIELDS = ["phone", "matric_or_staff_number", "date_of_birth", "sex", "genotype", "blood_group", "allergies", "chronic_conditions", "current_medications", "emergency_contact_name", "emergency_contact_phone"];
const form = $("#profile-form");

async function loadProfile() {
  const full = await get("/users/me/");
  form.elements.first_name.value = full.first_name;
  form.elements.last_name.value = full.last_name;
  for (const name of PROFILE_FIELDS) form.elements[name].value = full.profile[name] || "";
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const profile = {};
  for (const name of PROFILE_FIELDS) profile[name] = form.elements[name].value.trim();
  profile.date_of_birth = profile.date_of_birth || null;
  const button = form.querySelector("button[type=submit]");
  busy(button, true, "Saving...");
  try {
    await patch("/users/me/", { first_name: form.elements.first_name.value.trim(), last_name: form.elements.last_name.value.trim(), profile });
    toast("Profile saved.");
  } catch (err) {
    // Profile errors come back nested under "profile"
    showFormErrors(form, { message: err.message, fields: { ...err.fields, ...(err.fields?.profile || {}) } });
  } finally {
    busy(button, false);
  }
});

async function loadConsents() {
  const consents = await get("/users/me/consents/");
  mount($("#consents"), consents.map((c) => {
    const actions = c.is_active && c.kind === "share_with_professional"
      ? el("button", { class: "btn btn-quiet btn-small", type: "button", text: "Withdraw", onclick: async () => {
          const ok = await confirmDialog({ title: "Withdraw this consent?", body: "The professional will no longer be able to see this screening, and any open review request will be cancelled.", confirm: "Withdraw" });
          if (!ok) return;
          await post(`/users/me/consents/${c.id}/withdraw/`);
          toast("Consent withdrawn.");
          loadConsents();
        } })
      : el("span", { class: `badge${c.is_active ? " badge-teal" : ""}`, text: c.is_active ? "Active" : "Withdrawn" });
    return el("li", { class: "row-between", style: "padding:.75rem 0" },
      el("div", {}, el("b", { text: c.kind_label }), el("span", { class: "small muted", style: "display:block", text: `Given ${formatDate(c.created_at)}, version ${c.version}` })),
      actions);
  }));
}

const passwordForm = $("#password-form");
passwordForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(passwordForm);
  try {
    await post("/auth/password-change/", { current_password: passwordForm.elements.current_password.value, new_password: passwordForm.elements.new_password.value });
    passwordForm.reset();
    toast("Password changed.");
  } catch (err) {
    showFormErrors(passwordForm, err);
  }
});

function applyForm() {
  const f = el("form", { novalidate: true },
    el("div", { class: "form-error", role: "alert", tabindex: "-1", hidden: true }),
    el("p", { class: "muted", text: "Doctors, nurses, pharmacists and community health workers can review screenings that patients choose to share. We check your registration before giving access." }),
    el("div", { class: "grid-2" },
      el("div", { class: "field" }, el("label", { for: "p-prof", text: "Profession" }),
        el("select", { class: "input", id: "p-prof", name: "profession" }, [["doctor", "Medical doctor"], ["nurse", "Nurse / midwife"], ["pharmacist", "Pharmacist"], ["chew", "Community health worker"], ["other", "Other licensed professional"]].map(([v, t]) => el("option", { value: v, text: t })))),
      el("div", { class: "field", style: "margin-top:0" }, el("label", { for: "p-reg", text: "Registered with" }),
        el("select", { class: "input", id: "p-reg", name: "regulator" }, [["MDCN", "MDCN"], ["NMCN", "NMCN"], ["PCN", "PCN"], ["CHPRBN", "CHPRBN"], ["OTHER", "Other"]].map(([v, t]) => el("option", { value: v, text: t })))),
      el("div", { class: "field", style: "margin-top:0" }, el("label", { for: "p-lic", text: "Licence number" }), el("input", { class: "input", id: "p-lic", name: "license_number", required: true })),
      el("div", { class: "field", style: "margin-top:0" }, el("label", { for: "p-inst", text: "Where you practise" }), el("input", { class: "input", id: "p-inst", name: "institution", required: true }))),
    el("div", { class: "field" }, el("label", { for: "p-spec", text: "Specialty (optional)" }), el("input", { class: "input", id: "p-spec", name: "specialty" })),
    el("div", { class: "field" }, el("label", { for: "p-doc", text: "Licence or ID document (PDF, JPG or PNG, up to 5 MB)" }), el("input", { class: "input", id: "p-doc", name: "document", type: "file", accept: ".pdf,.jpg,.jpeg,.png" })),
    el("p", { style: "margin-top:1.25rem" }, el("button", { class: "btn btn-quiet", type: "submit", text: "Apply for verification" })));
  f.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearFormErrors(f);
    const data = new FormData(f);
    if (!data.get("document")?.size) data.delete("document");
    try {
      await api("/professionals/apply/", { method: "POST", form: data });
      toast("Application sent.");
      loadPro();
    } catch (err) {
      showFormErrors(f, err);
    }
  });
  return f;
}

async function loadPro() {
  if (me.role === "admin") { $("#pro-panel").hidden = true; return; }
  try {
    const pro = await get("/professionals/me/");
    const v = pro.verification_status;
    const text = pro.is_verified
      ? `Verified ${pro.profession_label.toLowerCase()} (${pro.regulator} ${pro.license_number}).`
      : v?.status === "rejected"
        ? `Your application wasn't approved. ${v.notes || ""}`
        : "Your application is being checked. We'll notify you when it's done.";
    mount($("#pro-body"), el("p", { class: "muted", text: text }),
      pro.is_verified ? el("a", { class: "btn btn-quiet btn-small", href: "/pro/", text: "Open shared cases" }) : null,
      v?.status === "rejected" ? applyForm() : null);
  } catch {
    mount($("#pro-body"), applyForm());
  }
}

$("#delete-btn").addEventListener("click", async () => {
  const password = await confirmDialog({
    title: "Delete your account?",
    body: "Everything will be deleted: your profile, screenings, results and referrals. This can't be undone.",
    confirm: "Delete permanently",
    danger: true,
    input: { label: "Enter your password to confirm", type: "password", autocomplete: "current-password" },
  });
  if (password === null) return;
  try {
    await del("/users/me/", { password });
    location.href = "/?deleted=1";
  } catch (err) {
    toast(err.message, "error");
  }
});

loadProfile();
loadConsents();
loadPro();
if (location.hash === "#delete") $("#delete").scrollIntoView();

$("#signout-btn").addEventListener("click", signOut);
