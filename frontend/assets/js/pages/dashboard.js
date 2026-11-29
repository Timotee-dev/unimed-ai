import { get, post } from "../api.js";
import { icons } from "../icons.js";
import { followUpCard } from "../followup-ui.js";
import { fillIcons, historyItem } from "../screening-ui.js";
import { appShell } from "../shell.js";
import { $, el, mount, toast } from "../ui.js";

const me = await appShell();
fillIcons(document, icons);

const hour = new Date().getHours();
const part = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
$("#greeting").textContent = `${part}, ${me.first_name || "there"}`;

if (!me.email_verified) {
  const resend = el("button", { class: "link-btn", type: "button", text: "Send the link again" });
  resend.addEventListener("click", async () => {
    await post("/auth/verify-email/resend/");
    toast("Verification email sent.");
  });
  mount($("#verify-banner"), el("div", { class: "notice", style: "margin-bottom:1.5rem" },
    el("span", { class: "notice-icon", html: icons.info }),
    el("div", {}, el("p", {}, `Confirm your email address so we can tell you when a professional reviews a screening. We sent a link to ${me.email}. `, resend))));
}

get("/screenings/?page=1").then((data) => {
  const list = $("#recent");
  if (!data.results.length) {
    mount(list, el("li", { class: "empty" }, el("p", { text: "You haven't done a screening yet. When you do, it will appear here so you can come back to the advice." }), el("a", { href: "/app/screening/new/", text: "Start your first screening" })));
    return;
  }
  mount(list, data.results.slice(0, 5).map((s) => historyItem(s)));
}).catch(() => mount($("#recent"), el("li", { class: "muted", text: "Couldn't load your screenings." })));

get("/users/me/").then((full) => {
  const pct = full.profile.completion;
  $("#profile-bar").style.width = `${pct}%`;
  $("#profile-text").textContent = pct >= 100
    ? "Your profile is complete."
    : `${pct}% complete. Adding your genotype, sex and date of birth makes screening more accurate.`;
});

get("/health/education/").then((items) => {
  mount($("#tips"), items.slice(0, 3).map((a) => el("li", { style: "padding:.6rem 0" }, el("a", { href: `/app/learn/#${a.code}`, text: a.title }))));
}).catch(() => {});

get("/health/first-aid/").then((guides) => {
  const pick = ["cpr", "choking", "severe_bleeding", "seizure", "burns"];
  mount($("#fa-quick"), pick.map((c) => guides.find((g) => g.code === c)).filter(Boolean)
    .map((g) => el("li", { style: "padding:.55rem 0" }, el("a", { href: `/first-aid/guide/?code=${g.code}`, text: g.title }))));
}).catch(() => {});

get("/screenings/follow-ups/").then((due) => {
  if (due.length) $("#verify-banner").before(...due.slice(0, 2).map((item) => followUpCard(item)));
}).catch(() => {});
