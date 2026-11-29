import { get } from "../api.js";
import { applyContacts, getConfig, tel } from "../contacts.js";
import { levelClass, medicineCard } from "../first-aid-ui.js";
import { icons } from "../icons.js";
import { publicShell } from "../shell.js";
import { $, el, mount, param } from "../ui.js";

publicShell();
const root = $("#guide");

function cprTool() {
  // Visual and audio beat at 110 per minute, counting 30 pushes per cycle.
  const beat = el("div", { class: "cpr-beat", "aria-live": "off", text: "0" });
  const label = el("p", { class: "small muted", text: "Push down each time the circle flashes: 110 a minute." });
  const button = el("button", { class: "btn btn-danger", type: "button", text: "Start push rhythm" });
  let timer = null;
  let count = 0;
  let audio = null;
  const tick = () => {
    count = (count % 30) + 1;
    beat.textContent = String(count);
    beat.classList.add("push");
    setTimeout(() => beat.classList.remove("push"), 180);
    if (audio) {
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.frequency.value = count === 30 ? 660 : 880;
      gain.gain.setValueAtTime(0.25, audio.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.12);
      osc.connect(gain).connect(audio.destination);
      osc.start();
      osc.stop(audio.currentTime + 0.13);
    }
    label.textContent = count === 30 ? "30 pushes: give 2 breaths if you're trained, otherwise keep pushing." : "Push hard and fast, 5 to 6 cm deep. Let the chest come back up.";
  };
  button.addEventListener("click", () => {
    if (timer) {
      clearInterval(timer);
      timer = null;
      button.textContent = "Start push rhythm";
      return;
    }
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); } catch { audio = null; }
    count = 0;
    tick();
    timer = setInterval(tick, 60000 / 110);
    button.textContent = "Stop";
  });
  return el("section", { class: "cpr-tool" }, beat, el("div", {}, el("h2", { style: "font-size:var(--step-1)", text: "CPR rhythm helper" }), label, button));
}

const LANG_NAMES = { en: "English", pcm: "Pidgin", yo: "Yorùbá" };
const savedLang = () => { try { return localStorage.getItem("unimed.lang") || "en"; } catch { return "en"; } };
const saveLang = (v) => { try { localStorage.setItem("unimed.lang", v); } catch { /* storage unavailable */ } };

function render(g, lang, line) {
  const t = lang !== "en" && g.translations?.[lang] ? { ...g, ...g.translations[lang] } : g;
  const langs = ["en", ...Object.keys(g.translations || {})];
  const callable = g.severity !== "minor" && line.phone;
  const switcher = langs.length > 1 ? el("div", { class: "lang-switch", role: "group", "aria-label": "Language" }, langs.map((code) =>
    el("button", { type: "button", "aria-pressed": String(code === lang), lang: code === "en" ? "en" : code, text: LANG_NAMES[code] || code,
      onclick: () => { saveLang(code); render(g, code, line); } }))) : null;
  mount(root,
    el("header", { class: `guide-head ${levelClass(g.severity)}` },
      el("h1", { text: t.title }),
      el("p", { text: t.summary })),
    callable ? el("p", { style: "margin:-0.75rem 0 2rem" }, el("a", { class: "btn btn-danger", href: tel(line.phone) }, el("span", { html: icons.phone }), `Call ${line.name}`)) : null,
    switcher,
    g.tool === "cpr_metronome" ? cprTool() : null,
    el("div", { class: "result-grid", style: "margin-top:0", lang: lang === "en" ? null : lang },
      el("div", {},
        el("h2", { text: "What to do", style: "font-size:var(--step-2)" }),
        el("ol", { class: "guide-steps" }, t.steps.map((s) => el("li", { text: s })))),
      el("div", { class: "stack", style: "--gap:1.25rem" },
        t.do_not.length ? el("section", { class: "panel" }, el("h2", { text: "Don't" }), el("ul", { class: "dont" }, t.do_not.map((s) => el("li", { text: s })))) : null,
        t.get_help.length ? el("section", { class: "panel urg urg-urgent", style: "border-color:var(--t-urgent)" }, el("h2", { text: "Get help straight away if" }), el("ul", { class: "bullets" }, t.get_help.map((s) => el("li", { text: s })))) : null,
        g.medicines.length ? el("section", { class: "panel", lang: "en" }, el("h2", { text: "Medicines" }), el("div", { class: "meds" }, g.medicines.map(medicineCard))) : null,
        el("p", { class: "small muted", lang: "en" }, "Source: ", g.source.url ? el("a", { href: g.source.url, target: "_blank", rel: "noopener", text: g.source.name }) : g.source.name,
          g.review_status === "approved" ? `. Clinically reviewed by ${g.clinician}.` : ". Awaiting clinical review by UNIMED clinicians.",
          lang !== "en" ? ` ${LANG_NAMES[lang]} wording checked by ${t.translator}; meaning checked by ${t.translation_clinician}.` : ""))));
  applyContacts(root);
}

async function load() {
  let g;
  try {
    g = await get(`/health/first-aid/${encodeURIComponent(param("code") || "")}/`);
  } catch {
    mount(root, el("div", { class: "empty" }, el("p", { text: "This guide doesn't exist." }), el("a", { href: "/first-aid/", text: "See all first-aid guides" })));
    return;
  }
  document.title = `${g.title} | UNIMED AI first aid`;
  const { emergency_line: line } = await getConfig();
  const wanted = param("lang") || savedLang();
  render(g, g.translations?.[wanted] ? wanted : "en", line);
}

load();
