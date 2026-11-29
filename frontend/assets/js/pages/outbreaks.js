import { appShell } from "../shell.js";
import { outbreakView } from "../outbreak-ui.js";
import { $, el, mount } from "../ui.js";

await appShell({ roles: ["professional", "admin"] });
const target = $("#outbreaks");
try {
  await outbreakView(target, { intro: false });
} catch (err) {
  mount(target, el("div", { class: "form-error", text: err.message }));
}
