// Thin wrapper around fetch for the UNIMED AI REST API.
// Web uses the session cookie + CSRF token. The same API accepts token auth for the mobile app.

const BASE = "/api";
let csrfPromise = null;

export class ApiError extends Error {
  constructor(status, message, fields = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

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

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = { Accept: "application/json" };
  const options = { method, headers, credentials: "same-origin" };
  if (method !== "GET") {
    headers["X-CSRFToken"] = await ensureCsrf();
  }
  if (form) {
    options.body = form;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(BASE + path, options);
  } catch {
    throw new ApiError(0, "Can't reach UNIMED AI. Check your internet connection and try again.");
  }
  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const err = data && data.error;
    if (response.status === 429) throw new ApiError(429, "Too many attempts. Wait a minute and try again.");
    throw new ApiError(response.status, err ? err.message : `Request failed (${response.status}).`, err ? err.fields : {});
  }
  return data;
}

export const get = (path) => api(path);
export const post = (path, body) => api(path, { method: "POST", body: body || {} });
export const patch = (path, body) => api(path, { method: "PATCH", body });
export const put = (path, body) => api(path, { method: "PUT", body });
export const del = (path, body) => api(path, { method: "DELETE", body });
