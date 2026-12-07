// Phone features in the Android app (Capacitor plugins). On the website these fall back
// to what the browser offers, or do nothing.
const Cap = window.Capacitor;
export const isNative = Boolean(Cap && Cap.isNativePlatform && Cap.isNativePlatform());
const plugin = (name) => (isNative && Cap.Plugins ? Cap.Plugins[name] : undefined);

export const canShare = () => Boolean(plugin("Share") || navigator.share);
export const canPrint = () => !isNative && typeof window.print === "function";

export async function shareText(title, text) {
  const Share = plugin("Share");
  if (Share) return Share.share({ title, text, dialogTitle: title });
  if (navigator.share) return navigator.share({ title, text });
  throw new Error("Sharing isn't available here.");
}

// Turns a screening id into a stable notification number.
function notificationId(key) {
  let h = 0;
  for (const ch of key) h = (h * 31 + ch.charCodeAt(0)) | 0;
  return Math.abs(h) % 2000000000;
}

// Reminds the person on their phone when their follow-up check-in is due.
export async function remindFollowUp(screeningId, dueAt) {
  const Notes = plugin("LocalNotifications");
  const at = new Date(dueAt);
  if (!Notes || !(at > new Date())) return;
  try {
    let perm = await Notes.checkPermissions();
    if (perm.display !== "granted") perm = await Notes.requestPermissions();
    if (perm.display !== "granted") return;
    await Notes.schedule({ notifications: [{
      id: notificationId(screeningId),
      title: "How are you feeling now?",
      body: "Tap to tell UNIMED AI if you're better, the same or worse.",
      schedule: { at, allowWhileIdle: true },
      extra: { url: "/app/index.html" },
    }] });
  } catch {
    /* the web check-in still works */
  }
}

export async function cancelFollowUp(screeningId) {
  const Notes = plugin("LocalNotifications");
  if (Notes) Notes.cancel({ notifications: [{ id: notificationId(screeningId) }] }).catch(() => {});
}

// Speech to text with the phone's own recogniser (the app's web view has none built in).
export function nativeSpeech() {
  const Speech = plugin("SpeechRecognition");
  if (!Speech) return null;
  let partial = null;
  return {
    async available() {
      try { return (await Speech.available()).available; } catch { return false; }
    },
    async start(onText) {
      const perm = await Speech.requestPermissions();
      if (perm.speechRecognition !== "granted") throw new Error("not-allowed");
      partial = await Speech.addListener("partialResults", (data) => {
        if (data.matches && data.matches[0]) onText(data.matches[0]);
      });
      await Speech.start({ language: "en-NG", maxResults: 1, partialResults: true, popup: false });
    },
    async stop() {
      try { await Speech.stop(); } finally { partial?.remove(); partial = null; }
    },
  };
}
