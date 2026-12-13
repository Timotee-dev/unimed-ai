import { post } from "../api.js";
import { IS_APP } from "../runtime-config.js";
import { publicShell } from "../shell.js";
import { $, el, mount } from "../ui.js";

publicShell();

// The app is already installed, so the "Get the Android app" box is only for the website.
if (IS_APP) document.querySelectorAll("[data-web-only]").forEach((n) => n.remove());

const text = $("#try-text");
const out = $("#try-out");
const go = $("#try-go");
let timer;
let lastQuery = "";

async function recognise() {
  const value = text.value.trim();
  if (value === lastQuery) return;
  lastQuery = value;
  if (value.length < 3) {
    mount(out, el("p", { text: "Symptoms we recognise will appear here as you type." }));
    go.disabled = true;
    return;
  }
  try {
    const found = await post("/symptoms/understand/", { text: value });
    if (!found.length) {
      mount(out, el("p", { text: "Nothing recognised yet. Try words like headache, fever, running stomach or swollen feet." }));
      go.disabled = true;
      return;
    }
    mount(out,
      el("p", { text: "Recognised so far:" }),
      el("div", { class: "chips" }, found.map((s) => el("span", { class: `chip${s.present ? "" : " chip-no"}`, text: s.present ? s.name : `No ${s.name.toLowerCase()}` }))));
    go.disabled = !found.some((s) => s.present);
  } catch {
    mount(out, el("p", { text: "Couldn't check right now. You can still continue." }));
    go.disabled = false;
  }
}

text.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(recognise, 350);
});

$("#try").addEventListener("submit", (e) => {
  e.preventDefault();
  try { sessionStorage.setItem("unimed.draft", text.value.trim()); } catch { /* storage unavailable */ }
  location.href = "/app/screening/new/";
});
