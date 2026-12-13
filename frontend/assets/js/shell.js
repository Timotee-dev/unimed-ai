// Page chrome: public header/footer and the signed-in app shell (sidebar + mobile tab bar).
import { get, post, saveGuidesForOffline } from "./api.js";
import { applyContacts } from "./contacts.js";
import { clearCard } from "./device-card.js";
import { icons } from "./icons.js";
import { IS_APP } from "./runtime-config.js";
import { $, el } from "./ui.js";

// Offline support: saves the first-aid guides on the device. The website uses /sw.js;
// the app already has its pages on the phone and keeps the guide data in api.js.
if (IS_APP) {
  saveGuidesForOffline();
} else if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}

// In the app, pages are files like /app/index.html; treat that the same as /app/.
const here = () => location.pathname.replace(/index\.html$/, "");
window.addEventListener("offline", () => {
  import("./ui.js").then(({ toast }) => toast("You're offline. First-aid guides still work without internet."));
});

const PUBLIC_LINKS = [
  ["/first-aid/", "First aid"],
  ["/how-it-works/", "How it works"],
  ["/features/", "Features"],
  ["/safety/", "Health and safety"],
  ["/workshops/", "Workshops"],
  ["/about/", "About"],
  ["/contact/", "Contact"],
];

function brand(href = "/") {
  return el("a", { class: "brand", href, "aria-label": "UNIMED AI home" }, el("span", { html: icons.logo }), "UNIMED AI");
}

function isCurrent(href) {
  const path = here();
  if (href === "/pro/") return path === "/pro/" || path.startsWith("/pro/case");
  return path === href || (href !== "/" && path.startsWith(href));
}

export function publicShell() {
  const header = $("#site-header");
  if (header) {
    const nav = el("nav", { class: "site-nav", id: "site-nav", "aria-label": "Main" },
      PUBLIC_LINKS.map(([href, label]) => el("a", { href, "aria-current": isCurrent(href) ? "page" : null, text: label })),
      el("a", { class: "btn btn-small", href: "/login/", id: "nav-auth", text: "Sign in" }));
    const toggle = el("button", { class: "menu-toggle", type: "button", "aria-expanded": "false", "aria-controls": "site-nav", text: "Menu" });
    toggle.addEventListener("click", () => {
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
    header.className = "site-header";
    header.append(el("div", { class: "wrap" }, brand(), toggle, nav));
    // If already signed in, the header button goes straight to the app.
    get("/users/me/").then((me) => {
      const link = $("#nav-auth");
      link.textContent = "Open my dashboard";
      link.href = homeFor(me);
    }).catch(() => {});
  }

  const footer = $("#site-footer");
  if (footer) {
    footer.className = "site-footer";
    footer.append(el("div", { class: "wrap" },
      el("div", { class: "footer-grid" },
        el("div", {},
          el("h4", { text: "In an emergency" }),
          el("p", {}, "Call ", el("a", { href: "#", "data-line": "", text: "the UNIMED Health Line" }), " or go to the nearest hospital. For infectious disease advice, call the NCDC on ", el("a", { href: "tel:6232", text: "6232" }), ".")),
        el("div", {}, el("h4", { text: "UNIMED AI" }), el("ul", {},
          [["/how-it-works/", "How it works"], ["/features/", "Features"], ["/workshops/", "First-aid workshops"], IS_APP ? null : ["/download/", "Android app"], ["/about/", "About the project"], ["/acknowledgements/", "Acknowledgements"], ["/contact/", "Contact"]].filter(Boolean).map(([h, t]) => el("li", {}, el("a", { href: h, text: t }))))),
        el("div", {}, el("h4", { text: "Your data" }), el("ul", {},
          [["/privacy/", "Privacy notice"], ["/terms/", "Terms of use"], ["/delete-account/", "Delete your account"], ["/safety/", "Limits of screening"]].map(([h, t]) => el("li", {}, el("a", { href: h, text: t })))))),
      el("div", { class: "footer-note" },
        el("p", { text: "UNIMED AI gives preliminary screening and first-aid guidance. It does not diagnose illness and is not a substitute for a qualified health worker." }),
        el("p", { text: `A Venture Creation project, University of Medical Sciences, Ondo. ${new Date().getFullYear()}.` }))));
  }
  applyContacts();
}

export function homeFor(user) {
  if (user.role === "admin") return "/admin/";
  if (user.role === "professional") return "/pro/";
  return "/app/";
}

const NAV = {
  patient: [
    ["/app/", "Home", "home"],
    ["/app/screening/new/", "New screening", "plus"],
    ["/first-aid/", "First aid", "firstaid"],
    ["/app/history/", "History", "history"],
    ["/app/learn/", "Health tips", "book", "desktop"],
    ["/app/profile/", "Profile", "user"],
  ],
  professional: [
    ["/pro/", "Cases", "stethoscope"],
    ["/pro/outbreaks/", "Outbreak watch", "radar"],
    ["/first-aid/", "First aid", "firstaid"],
    ["/app/learn/", "Health tips", "book"],
    ["/app/profile/", "Profile", "user"],
  ],
  admin: [
    ["/admin/", "Admin", "chart"],
    ["/app/profile/", "Profile", "user"],
  ],
};

function navLink([href, label, icon], exact) {
  const current = exact ? here() === href : isCurrent(href) && (href !== "/app/" || here() === "/app/");
  return el("a", { href, "aria-current": current ? "page" : null }, el("span", { html: icons[icon] }), label);
}

export async function signOut() {
  clearCard();
  try {
    await post("/auth/logout/");
  } finally {
    location.href = "/login/";
  }
}

// Shown instead of sending people to sign in when the real problem is no internet.
function offlineNotice() {
  const main = document.querySelector("main") || document.body;
  main.replaceChildren(el("section", { class: "empty", style: "margin:2rem auto;max-width:32rem" },
    el("h1", { text: "You're offline" }),
    el("p", { text: "Your account needs internet. These still work without it:" }),
    el("p", { class: "row" },
      el("a", { class: "btn btn-danger", href: "/sos/", text: "SOS" }),
      el("a", { class: "btn", href: "/first-aid/", text: "First aid" }),
      el("a", { class: "btn btn-quiet", href: "/medical-id/", text: "Medical ID" }),
      el("a", { class: "btn btn-quiet", href: "/care/", text: "Find care" })),
    el("button", { class: "btn btn-quiet", type: "button", text: "Try again", onclick: () => location.reload() })));
}

// Builds the signed-in layout and returns the current user, or redirects to sign-in.
export async function appShell({ roles = ["patient"] } = {}) {
  let me;
  try {
    me = await get("/users/me/");
  } catch (err) {
    if (err.status === 0) {
      offlineNotice();
      return new Promise(() => {});
    }
    location.replace(`/login/?next=${encodeURIComponent(here() + location.search)}`);
    return new Promise(() => {});
  }
  if (!roles.includes(me.role)) {
    location.replace(homeFor(me));
    return new Promise(() => {});
  }

  const links = NAV[me.role] || NAV.patient;
  const bell = el("a", { href: "/app/notifications/", class: "bell", "aria-current": here().startsWith("/app/notifications") ? "page" : null },
    el("span", { html: icons.bell }), "Notifications");
  const sidebar = el("aside", { class: "sidebar" },
    brand(homeFor(me)),
    el("nav", { class: "side-nav", "aria-label": "App" }, links.map((l) => navLink(l)), bell),
    el("div", { class: "side-foot" },
      el("a", { class: "btn btn-danger btn-block", href: "/sos/" }, el("span", { html: icons.alert }), "SOS: get help now"),
      el("div", { class: "side-help" }, "Feeling very unwell? Call ", el("a", { href: "#", "data-line": "", text: "the UNIMED Health Line" }), " now."),
      el("div", { class: "side-user" }, el("b", { text: `${me.first_name} ${me.last_name}`.trim() || me.email }), me.email),
      el("button", { class: "btn btn-quiet btn-small", type: "button", onclick: signOut, text: "Sign out" })));

  const bottom = el("nav", { class: "bottom-nav", "aria-label": "App" }, links.filter((l) => l[3] !== "desktop").slice(0, 5).map((l) => navLink(l)));
  const shell = $("#app-shell");
  shell.className = "app";
  const main = $("#main");
  shell.prepend(sidebar);
  shell.append(bottom);
  main.prepend(el("div", { class: "mobile-top" }, brand(homeFor(me)),
    el("div", { class: "row" },
      el("a", { href: "/sos/", class: "btn btn-danger btn-small", text: "SOS" }),
      el("a", { href: "/app/notifications/", class: "btn btn-quiet btn-small", "aria-label": "Notifications", html: icons.bell }),
      el("button", { class: "btn btn-quiet btn-small hide-narrow", type: "button", onclick: signOut, text: "Sign out" }))));

  applyContacts();
  get("/notifications/").then((n) => {
    if (n.unread) bell.append(el("span", { class: "bell-count", text: String(n.unread), "aria-label": `${n.unread} unread` }));
  }).catch(() => {});
  return me;
}
