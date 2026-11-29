import { get } from "./api.js";
import { tel } from "./contacts.js";
import { el } from "./ui.js";

function distanceKm(lat1, lng1, lat2, lng2) {
  const rad = (d) => (d * Math.PI) / 180;
  const a = Math.sin(rad(lat2 - lat1) / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lng2 - lng1) / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(a));
}

// Fetches the whole list once (one URL, so the saved offline copy always matches) and filters and sorts here.
export async function facilities({ lat, lng, kind } = {}) {
  let items = await get("/care/facilities/");
  if (kind === "emergency") items = items.filter((f) => f.has_emergency_unit);
  else if (kind) items = items.filter((f) => f.kind === kind);
  if (lat !== undefined) {
    items = items.map((f) => ({ ...f, distance_km: f.latitude === null ? null : distanceKm(lat, lng, f.latitude, f.longitude) }));
    items.sort((a, b) => (a.distance_km ?? Infinity) - (b.distance_km ?? Infinity));
  }
  return items;
}

export function locate() {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) return reject(new Error("This device can't share its location."));
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
      (e) => reject(new Error(e.code === 1 ? "Location permission was refused. Showing all places instead." : "Couldn't get your location. Showing all places instead.")),
      { enableHighAccuracy: false, timeout: 12000, maximumAge: 300000 },
    );
  });
}

export function facilityItem(f) {
  const meta = [f.kind_label, f.open_24h ? "Open 24 hours" : f.hours, f.has_emergency_unit ? "Emergency unit" : ""].filter(Boolean).join(". ");
  const directions = f.latitude !== null
    ? `https://www.google.com/maps/dir/?api=1&destination=${f.latitude},${f.longitude}`
    : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${f.name}, ${f.address}, ${f.town}`)}`;
  return el("li", {},
    el("div", {},
      el("h3", { text: f.name }),
      el("p", { class: "care-meta", text: meta }),
      el("p", { class: "care-meta", text: `${f.address}, ${f.town}` }),
      f.services ? el("p", { class: "care-meta", text: f.services }) : null),
    el("div", { style: "display:grid;gap:.5rem;justify-items:end" },
      f.distance_km !== undefined && f.distance_km !== null ? el("span", { class: "care-distance", text: f.distance_km < 1 ? `${Math.round(f.distance_km * 1000)} m` : `${f.distance_km.toFixed(1)} km` }) : null,
      el("div", { class: "care-actions" },
        f.phone ? el("a", { class: "btn btn-small", href: tel(f.phone), text: "Call" }) : null,
        el("a", { class: "btn btn-quiet btn-small", href: directions, target: "_blank", rel: "noopener", text: "Directions" }))));
}
