import { facilities, facilityItem, locate } from "../care-ui.js";
import { publicShell } from "../shell.js";
import { $, busy, el, mount } from "../ui.js";

publicShell();
const list = $("#care-list");
const status = $("#care-status");
let where = null;

async function load() {
  try {
    const items = await facilities({ ...(where || {}), kind: $("#care-kind").value });
    if (!items.length) {
      mount(list, el("li", { class: "empty", style: "display:block" }, el("p", { text: "No places listed yet for this filter. The UNIMED AI team adds and checks each one." })));
      return;
    }
    mount(list, items.map(facilityItem));
  } catch (err) {
    mount(list, el("li", { class: "form-error", style: "display:block", text: err.message }));
  }
}

$("#care-locate").addEventListener("click", async (e) => {
  busy(e.currentTarget, true, "Finding you...");
  try {
    where = await locate();
    status.textContent = "Showing the nearest places first.";
  } catch (err) {
    status.textContent = err.message;
  }
  busy(e.currentTarget, false);
  load();
});
$("#care-kind").addEventListener("change", load);
load();
