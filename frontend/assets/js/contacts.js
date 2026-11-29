// The emergency line comes from the server (EMERGENCY_LINE_NAME / EMERGENCY_LINE_PHONE),
// so changing the number never needs a code change.
import { get } from "./api.js";

let cache = null;

export function getConfig() {
  if (!cache) {
    cache = get("/health/config/").catch(() => ({ emergency_line: { name: "UNIMED Health Line", phone: "" }, ncdc_line: "6232" }));
  }
  return cache;
}

export function tel(phone) {
  return `tel:${String(phone).replace(/[^\d+]/g, "")}`;
}

export function lineLabel(line) {
  return line.phone ? `${line.name} (${line.phone})` : line.name;
}

// Fills every element marked with a data-line* attribute.
export async function applyContacts(root = document) {
  const { emergency_line: line } = await getConfig();
  root.querySelectorAll("[data-line-name]").forEach((n) => { n.textContent = line.name; });
  root.querySelectorAll("[data-line]").forEach((n) => {
    if (line.phone) {
      n.textContent = lineLabel(line);
      n.href = tel(line.phone);
    } else {
      n.replaceWith(document.createTextNode(line.name));
    }
  });
  root.querySelectorAll("[data-line-button]").forEach((n) => {
    n.textContent = `Call ${line.name}`;
    if (line.phone) n.href = tel(line.phone);
    else n.hidden = true;
  });
  root.querySelectorAll("[data-line-card]").forEach((n) => {
    if (!line.phone) { n.hidden = true; return; }
    n.href = tel(line.phone);
    n.querySelector("[data-line-phone]").textContent = line.phone;
  });
  return line;
}
