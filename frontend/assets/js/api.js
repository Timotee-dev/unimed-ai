// Thin wrapper around fetch for the UNIMED AI REST API.
// The website uses the session cookie + CSRF token. The Android app can't use the
// site's cookies, so it signs in with a token kept on the phone.
import { API_ORIGIN, IS_APP } from "./runtime-config.js";

const BASE = `${API_ORIGIN}/api`;
const TOKEN_KEY = "unimed.token";
const CACHE_PREFIX = "unimed.cache:";
let csrfPromise = null;

export class ApiError extends Error {
  constructor(status, message, fields = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* storage full or blocked */ } },
  remove(key) { try { localStorage.removeItem(key); } catch { /* ignore */ } },
};

export const appToken = () => (IS_APP ? store.get(TOKEN_KEY) : null);

function cookie(name) {
  const match = document.cookie.split("; ").find((c) => c.startsWith(name + "="));
  return match ? decodeURIComponent(match.split("=")[1]) : "";
}

async function ensureCsrf() {
  if (cookie("csrftoken")) return cookie("csrftoken");
  if (!csrfPromise) csrfPromise = fetch(`${BASE}/auth/csrf/`, { credentials: "same-origin" });
  await csrfPromise;
  return cookie("csrftoken");
}

// Public, non-personal answers the app keeps so first aid, SOS and Find care work offline.
// (The website does the same with its service worker.)
const OFFLINE_PATHS = [/^\/health\/first-aid\//, /^\/health\/config\/$/, /^\/care\/facilities\/$/];
const keepsOffline = (path) => IS_APP && OFFLINE_PATHS.some((re) => re.test(path));

function remember(path, data) {
  store.set(CACHE_PREFIX + path, JSON.stringify(data));
  if (path === "/health/first-aid/?full=1" && Array.isArray(data)) {
    for (const guide of data) store.set(`${CACHE_PREFIX}/health/first-aid/${guide.code}/`, JSON.stringify(guide));
  }
}

function recall(path) {
  const key = path.replace(/\?lang=[a-z]+$/, "");
  const saved = store.get(CACHE_PREFIX + path) || store.get(CACHE_PREFIX + key);
  return saved ? JSON.parse(saved) : undefined;
}

// A free Render server sleeps when nobody has used it for a while and takes up to a minute to wake.
let slowNotice = null;
function warnIfSlow() {
  return setTimeout(() => {
    if (slowNotice) return;
    slowNotice = document.createElement("div");
    slowNotice.className = "toast-zone";
    slowNotice.setAttribute("role", "status");
    const message = document.createElement("div");
    message.className = "toast";
    message.textContent = "Connecting to UNIMED AI. The first request can take up to a minute.";
    slowNotice.append(message);
    document.body.append(slowNotice);
  }, 5000);
}
function clearSlow(timer) {
  clearTimeout(timer);
  slowNotice?.remove();
  slowNotice = null;
}

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = { Accept: "application/json" };
  const options = { method, headers, credentials: IS_APP ? "omit" : "same-origin" };
  const token = appToken();
  if (token) headers.Authorization = `Token ${token}`;
  if (method !== "GET" && !IS_APP) {
    headers["X-CSRFToken"] = await ensureCsrf();
  }
  if (IS_APP && (path === "/auth/login/" || path === "/auth/register/")) {
    body = { ...body, client: "mobile" };
  }
  if (form) {
    options.body = form;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  const timer = warnIfSlow();
  try {
    response = await fetch(BASE + path, options);
  } catch {
    clearSlow(timer);
    if (method === "GET" && keepsOffline(path)) {
      const saved = recall(path);
      if (saved !== undefined) return saved;
    }
    throw new ApiError(0, "Can't reach UNIMED AI. Check your internet connection and try again.");
  }
  clearSlow(timer);
  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const err = data && data.error;
    if (token && err && err.message === "Invalid token.") {
      // Signed out on the server (password reset, account removed): forget the token and try once more.
      store.remove(TOKEN_KEY);
      return api(path, { method, body, form });
    }
    if (response.status === 429) throw new ApiError(429, "Too many attempts. Wait a minute and try again.");
    throw new ApiError(response.status, err ? err.message : `Request failed (${response.status}).`, err ? err.fields : {});
  }
  if (IS_APP) {
    if (data && data.token) store.set(TOKEN_KEY, data.token);
    if (path === "/auth/logout/" || (path === "/users/me/" && method === "DELETE")) store.remove(TOKEN_KEY);
    if (method === "GET" && keepsOffline(path)) remember(path, data);
  }
  return data;
}

// Called once a day in the app so every first-aid guide is on the phone before it's needed.
export function saveGuidesForOffline() {
  if (!IS_APP) return;
  const last = Number(store.get("unimed.guides-saved") || 0);
  if (Date.now() - last < 24 * 3600 * 1000) return;
  Promise.all([api("/health/first-aid/?full=1"), api("/health/first-aid/"), api("/health/config/"), api("/care/facilities/")])
    .then(() => store.set("unimed.guides-saved", String(Date.now())))
    .catch(() => {});
}

export const get = (path) => api(path);
export const post = (path, body) => api(path, { method: "POST", body: body || {} });
export const patch = (path, body) => api(path, { method: "PATCH", body });
export const put = (path, body) => api(path, { method: "PUT", body });
export const del = (path, body) => api(path, { method: "DELETE", body });
