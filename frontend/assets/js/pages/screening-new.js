import { get, post } from "../api.js";
import { mountBodyMap, REGIONS } from "../body-map.js";
import { icons } from "../icons.js";
import { fillIcons } from "../screening-ui.js";
import { appShell } from "../shell.js";
import { $, $$, busy, clearFormErrors, el, mount, showFormErrors } from "../ui.js";
import { attachVoice } from "../voice.js";

const COMMON = ["fever", "headache", "body_aches", "fatigue", "cough", "runny_nose", "sore_throat", "diarrhoea", "vomiting", "abdominal_pain", "painful_urination", "rash"];

await appShell();
const form = $("#screening-form");
const picker = $("#picker");
const description = $("#description");
const selected = new Set();
let recognised = [];
let symptomsByCode = {};
let groups = [];
let map = { reset: () => {} };

const me = await get("/users/me/");
const sex = me.profile.sex;
if (sex === "male") $("#pregnancy-field").hidden = true;

function chip(symptom) {
  const pressed = selected.has(symptom.code);
  const button = el("button", { type: "button", class: "chip chip-pick", "aria-pressed": String(pressed), text: symptom.name, title: symptom.description });
  button.addEventListener("click", () => {
    if (selected.has(symptom.code)) selected.delete(symptom.code);
    else selected.add(symptom.code);
    $$(`[data-code="${symptom.code}"]`).forEach((b) => b.setAttribute("aria-pressed", String(selected.has(symptom.code))));
    updateSummary();
  });
  button.dataset.code = symptom.code;
  return button;
}

function applies(s) {
  return !s.applies_to_sex || !sex || s.applies_to_sex === sex;
}

function renderBrowse() {
  const common = COMMON.map((c) => symptomsByCode[c]).filter(Boolean);
  mount(picker,
    el("div", { class: "picker-group" }, el("h4", { text: "Common" }), el("div", { class: "chips" }, common.map(chip))),
    groups.map((g) => el("details", { class: "picker-group" },
      el("summary", { style: "cursor:pointer;font-weight:600;padding:.35rem 0" }, `${g.label} `, el("span", { class: "subtle", text: `(${g.symptoms.length})` })),
      el("div", { class: "chips", style: "margin-top:.6rem" }, g.symptoms.map(chip)))));
}

function renderRegion(key) {
  const region = REGIONS[key];
  const blocks = region.groups.map(([label, codes]) => {
    const items = codes.map((c) => symptomsByCode[c]).filter(Boolean);
    return items.length ? el("div", { class: "picker-group" }, label ? el("h4", { text: label }) : null, el("div", { class: "chips" }, items.map(chip))) : null;
  });
  const back = el("button", { type: "button", class: "btn btn-quiet btn-small", text: "Show all symptoms" });
  back.addEventListener("click", () => { map.reset(); renderBrowse(); });
  mount(picker, el("div", { class: "row-between", style: "margin-bottom:.5rem" }, el("h3", { style: "margin:0", text: region.label }), back), blocks);
}

async function search(query) {
  if (!query) return renderBrowse();
  map.reset();
  const results = (await get(`/symptoms/?q=${encodeURIComponent(query)}`)).filter(applies);
  if (!results.length) {
    mount(picker, el("p", { class: "muted", text: `No symptom matches "${query}". Try a different word, or describe it in the box above.` }));
    return;
  }
  mount(picker, el("div", { class: "chips" }, results.map(chip)));
}

function updateSummary() {
  const fromText = recognised.filter((r) => r.present && !selected.has(r.code));
  const total = selected.size + fromText.length;
  $("#selected-summary").textContent = total === 0
    ? "No symptoms added yet"
    : `${total} symptom${total === 1 ? "" : "s"} added`;
}

let timer;
let lastText = "";
description.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const text = description.value.trim();
    if (text === lastText) return;
    lastText = text;
    if (text.length < 3) {
      recognised = [];
      mount($("#recognised"));
    } else {
      try {
        recognised = await post("/symptoms/understand/", { text });
      } catch {
        recognised = [];
      }
      mount($("#recognised"), recognised.length
        ? [el("span", { class: "small muted", style: "align-self:center", text: "Picked up:" }),
            recognised.map((r) => el("span", { class: `chip${r.present ? "" : " chip-no"}`, text: r.present ? r.name : `No ${r.name.toLowerCase()}` }))]
        : []);
    }
    updateSummary();
  }, 350);
});

let searchTimer;
$("#symptom-search").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => search(e.target.value.trim()), 200);
});

groups = (await get("/symptoms/")).map((g) => ({ ...g, symptoms: g.symptoms.filter(applies) })).filter((g) => g.symptoms.length);
groups.forEach((g) => g.symptoms.forEach((s) => { symptomsByCode[s.code] = s; }));
renderBrowse();
map = mountBodyMap($("#bodymap"), $("#bodymap-extra"), renderRegion);
fillIcons(form, icons);
attachVoice($("#mic"), description, $("#mic-status"));
$("#mic").hidden = !(window.SpeechRecognition || window.webkitSpeechRecognition);

get("/surveillance/areas/").then((areas) => {
  if (!areas.length) return;
  const select = $("#area");
  areas.forEach((a) => select.append(el("option", { value: String(a.id), text: a.name })));
  $("#area-field").hidden = false;
}).catch(() => {});

try {
  const draft = sessionStorage.getItem("unimed.draft");
  if (draft) {
    description.value = draft;
    sessionStorage.removeItem("unimed.draft");
    description.dispatchEvent(new Event("input"));
  }
} catch { /* storage unavailable */ }

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFormErrors(form);
  const duration = form.elements.duration.value;
  const severity = form.elements.severity.value;
  const text = description.value.trim();
  if (!selected.size && !text) return showFormErrors(form, { message: "Describe how you feel or choose at least one symptom." });
  if (!duration || !severity) return showFormErrors(form, { message: "Tell us how long you've had the symptoms and how bad they are." });

  const pregnancy = form.elements.is_pregnant ? form.elements.is_pregnant.value : "";
  const temp = form.elements.temperature_c.value;
  const body = {
    symptoms: [...selected],
    description: text,
    duration,
    severity,
    temperature_c: temp ? Number(temp) : null,
    is_pregnant: pregnancy === "yes" ? true : pregnancy === "no" ? false : null,
  };
  if (form.elements.area.value) body.area = Number(form.elements.area.value);
  const button = $("#start-btn");
  busy(button, true, "Checking...");
  try {
    const session = await post("/screenings/", body);
    location.href = session.status === "awaiting_answers"
      ? `/app/screening/questions/?id=${session.id}`
      : `/app/screening/result/?id=${session.id}`;
  } catch (err) {
    showFormErrors(form, err);
    busy(button, false);
  }
});
