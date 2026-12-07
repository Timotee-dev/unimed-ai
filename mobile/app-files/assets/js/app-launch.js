// The app's pages are files on the phone (/app/index.html). Capacitor sends any address
// without a file name (/app/, /first-aid/guide/?code=cpr) to the root index.html, which
// loads this script, so here we forward to the real file.
const { pathname, search, hash } = location;

function signedIn() {
  try { return Boolean(localStorage.getItem("unimed.token")); } catch { return false; }
}

let target;
if (pathname === "/" || pathname === "/index.html") {
  target = signedIn() ? "/app/index.html" : "/welcome/index.html";
} else {
  target = `${pathname.endsWith("/") ? pathname : `${pathname}/`}index.html${search}`;
}
location.replace(target + hash);
