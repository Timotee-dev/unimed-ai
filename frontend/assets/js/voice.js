// Speech-to-text for the symptom box: the phone's recogniser in the app, the browser's on the web.
import { nativeSpeech } from "./native.js";

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export const voiceSupported = Boolean(Recognition);

function attachNative(native, button, textarea, status) {
  let listening = false;
  let base = "";
  const label = button.querySelector("span:last-child");
  const set = (on, message = "") => {
    listening = on;
    button.setAttribute("aria-pressed", String(on));
    label.textContent = on ? "Stop" : "Speak";
    status.textContent = on ? "Listening. Speak in English or Pidgin, then tap Stop." : message;
  };
  native.available().then((ok) => { button.hidden = !ok; });
  button.addEventListener("click", async () => {
    if (listening) { await native.stop().catch(() => {}); set(false); return; }
    base = textarea.value.trim();
    set(true);
    try {
      await native.start((said) => {
        textarea.value = [base, said.trim()].filter(Boolean).join(base.endsWith(".") ? " " : ". ");
        textarea.dispatchEvent(new Event("input"));
      });
    } catch (err) {
      set(false, err.message === "not-allowed"
        ? "Microphone access is blocked. Allow it in your phone's settings, or type instead."
        : "Didn't catch that. Try again or type instead.");
    }
  });
}

export function attachVoice(button, textarea, status) {
  const native = nativeSpeech();
  if (native) { attachNative(native, button, textarea, status); return; }
  if (!Recognition) { button.hidden = true; return; }
  button.hidden = false;
  let rec = null;
  let base = "";
  const stop = () => {
    rec?.stop();
  };
  const setListening = (on) => {
    button.setAttribute("aria-pressed", String(on));
    button.querySelector("span:last-child").textContent = on ? "Stop" : "Speak";
    status.textContent = on ? "Listening. Speak in English or Pidgin, then tap Stop." : "";
  };
  button.addEventListener("click", () => {
    if (rec) return stop();
    rec = new Recognition();
    rec.lang = "en-NG";
    rec.interimResults = true;
    rec.continuous = true;
    base = textarea.value.trim();
    rec.onresult = (e) => {
      let said = "";
      for (const r of e.results) said += r[0].transcript;
      textarea.value = [base, said.trim()].filter(Boolean).join(base.endsWith(".") ? " " : ". ");
      textarea.dispatchEvent(new Event("input"));
    };
    rec.onerror = (e) => {
      status.textContent = e.error === "not-allowed" || e.error === "service-not-allowed"
        ? "Microphone access is blocked. Allow it in your browser settings, or type instead."
        : e.error === "network" ? "Voice needs an internet connection. Type instead for now." : "Didn't catch that. Try again or type instead.";
    };
    rec.onend = () => {
      const msg = status.textContent;
      rec = null;
      setListening(false);
      if (msg && !msg.startsWith("Listening")) status.textContent = msg;
    };
    setListening(true);
    try { rec.start(); } catch { rec = null; setListening(false); }
  });
}
