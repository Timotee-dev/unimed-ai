import { IS_APP } from "../runtime-config.js";
import { publicShell } from "../shell.js";
import { $ } from "../ui.js";

publicShell();

const APK = "/downloads/unimed-ai.apk";
const status = $("#apk-status");
const link = $("#apk-link");
const meta = $("#apk-meta");

function sizeLabel(bytes) {
  return bytes > 0 ? `${(bytes / 1048576).toFixed(1)} MB` : "";
}

async function check() {
  if (IS_APP) {
    status.textContent = "You're already using the app. To update it, open unimedai.com.ng/download/ in your phone's browser.";
    return;
  }
  try {
    const res = await fetch(APK, { method: "HEAD", cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    const size = sizeLabel(Number(res.headers.get("Content-Length")));
    const changed = res.headers.get("Last-Modified");
    status.textContent = "Tap the button on your Android phone. The file saves to your Downloads folder.";
    link.hidden = false;
    const parts = [size, changed ? `updated ${new Date(changed).toLocaleDateString("en-NG", { day: "numeric", month: "long", year: "numeric" })}` : ""].filter(Boolean);
    if (parts.length) {
      meta.textContent = `APK file, ${parts.join(", ")}.`;
      meta.hidden = false;
    }
  } catch {
    status.textContent = "The Android app is being prepared and will be available here soon. Until then, everything works in your phone's browser on this website.";
  }
}

check();
