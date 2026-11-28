import { get, post } from "../api.js";
import { appShell } from "../shell.js";
import { $, busy, clearFormErrors, el, mount, param, showFormErrors } from "../ui.js";

await appShell();
const id = param("id");
const form = $("#questions-form");
let current = null;

function goToResult() {
  location.replace(`/app/screening/result/?id=${id}`);
}

function render(session) {
  current = session;
  if (session.status !== "awaiting_answers") return goToResult();
  $("#q-sub").textContent = session.round === 1
    ? "These help rule out anything serious and narrow down the cause."
    : "Nearly done. Just a few more to be sure.";
  mount($("#questions"), session.questions.map((q, i) =>
    el("fieldset", { class: "question fieldset" },
      el("div", {},
        el("legend", { class: "sr-only", text: q.text }),
        el("p", { "aria-hidden": "true", text: q.text }),
        q.is_warning_sign ? el("span", { class: "flag", text: "Safety check" }) : null),
      el("div", { class: "answer-set" },
        [["yes", "Yes"], ["no", "No"], ["unsure", "Not sure"]].map(([value, label]) =>
          el("label", {}, el("input", { type: "radio", name: q.symptom, value, required: i === 0 }), el("span", { text: label })))))));
  window.scrollTo({ top: 0 });
  $("#questions input")?.focus({ preventScroll: true });
}

async function send(finish) {
  clearFormErrors(form);
  const answers = current.questions
    .map((q) => ({ symptom: q.symptom, answer: form.elements[q.symptom]?.value }))
    .filter((a) => a.answer);
  if (!finish && answers.length < current.questions.length) {
    return showFormErrors(form, { message: "Answer every question. Choose \"Not sure\" if you don't know." });
  }
  const button = finish ? $("#finish-btn") : $("#answer-btn");
  busy(button, true, finish ? "Getting result..." : "Checking...");
  try {
    const session = await post(`/screenings/${id}/responses/`, { answers, finish });
    busy(button, false);
    render(session);
  } catch (err) {
    showFormErrors(form, err);
    busy(button, false);
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  send(false);
});
$("#finish-btn").addEventListener("click", () => send(true));

try {
  render(await get(`/screenings/${id}/`));
} catch (err) {
  mount($("#questions"), el("div", { class: "form-error", text: err.status === 404 ? "This screening doesn't exist or isn't yours." : err.message }));
}
