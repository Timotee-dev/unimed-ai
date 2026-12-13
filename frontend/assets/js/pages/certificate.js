import { get } from "../api.js";
import { icons } from "../icons.js";
import { $ } from "../ui.js";

const day = new Intl.DateTimeFormat("en-NG", { day: "numeric", month: "long", year: "numeric" });

async function show() {
  const params = new URLSearchParams(location.search);
  const msg = $("#cert-msg");
  try {
    const c = await get(`/workshops/certificate/?${new URLSearchParams({ ref: params.get("ref") || "", phone: params.get("phone") || "" })}`);
    const WORDS = ["", "one", "two", "three", "four", "five", "six", "seven", "eight"];
    const h = c.duration_minutes / 60;
    const hours = Number.isInteger(h) && WORDS[h] ? `${WORDS[h]}-hour` : `${c.duration_minutes}-minute`;
    $("#cert-logo").innerHTML = icons.logo;
    $("#c-name").textContent = c.full_name;
    $("#c-body").textContent = `attended ${hours.startsWith("eight") ? "an" : "a"} ${hours} practical first-aid workshop at ${c.venue} on ${day.format(new Date(c.starts_at))}.`;
    $("#c-topics").textContent = `Covered: ${c.topics}.`;
    $("#c-trainer").textContent = c.trainer || "Workshop trainer";
    $("#c-no").textContent = c.certificate_number;
    document.title = `Certificate, ${c.full_name} | UNIMED AI`;
    msg.remove();
    $("#cert").hidden = false;
    const print = $("#print");
    print.hidden = false;
    print.addEventListener("click", () => window.print());
  } catch (err) {
    msg.textContent = err.message || "We couldn't open this certificate.";
  }
}

show();
