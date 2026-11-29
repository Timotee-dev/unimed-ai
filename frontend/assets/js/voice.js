// Speech-to-text for the symptom box, using the browser's own recogniser.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export const voiceSupported = Boolean(Recognition);

export function attachVoice(button, textarea, status) {
  if (!Recognition) { button.hidden = true; return; }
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
