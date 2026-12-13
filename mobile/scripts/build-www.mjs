// Builds the app's web files (mobile/www) from the website in ../frontend.
//
//   UNIMED_API_URL=https://unimedai.com.ng npm run build
//
// What changes compared with the website:
//  * runtime-config.js points the API at the live server and turns on app mode
//    (token sign-in, guides saved on the phone, phone share/notifications/voice).
//  * The website's home page moves to /welcome/; the root index.html becomes a small
//    launcher that opens the right page (see app-files/assets/js/app-launch.js).
//  * Every page loads app-native.js for the back button and notification taps.
//  * The service worker is left out: the app already has every page on the phone.
//  * frontend/downloads/ (the APK offered on the website) is left out too.
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "..");
const site = join(root, "..", "frontend");
const www = join(root, "www");

const api = (process.env.UNIMED_API_URL || "https://unimedai.com.ng").replace(/\/+$/, "");
if (!/^https:\/\/[^/]+$/.test(api)) {
  console.error(`UNIMED_API_URL must be an https address with no path, like https://unimed-ai.onrender.com (got "${api}").`);
  process.exit(1);
}

rmSync(www, { recursive: true, force: true });
// Leave out the service worker and the downloadable APK itself (the app must not contain a copy of itself).
const skip = (src) => src.endsWith("sw.js") || /[\\/]downloads([\\/]|$)/.test(src);
cpSync(site, www, { recursive: true, filter: (src) => !skip(src) });
cpSync(join(root, "app-files"), www, { recursive: true });

mkdirSync(join(www, "welcome"), { recursive: true });
renameSync(join(www, "index.html"), join(www, "welcome", "index.html"));
writeFileSync(join(www, "index.html"), `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>UNIMED AI</title>
  <style>html,body{margin:0;height:100%;background:#0e2a47}</style>
  <script type="module" src="/assets/js/app-launch.js"></script>
</head>
<body></body>
</html>
`);

writeFileSync(join(www, "assets", "js", "runtime-config.js"), `// Written by mobile/scripts/build-www.mjs for the Android app.
export const API_ORIGIN = ${JSON.stringify(api)};
export const IS_APP = true;
`);

const tag = '<script type="module" src="/assets/js/app-native.js"></script>';
let pages = 0;
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (name === "index.html" && path !== join(www, "index.html")) {
      const html = readFileSync(path, "utf8")
        .replace(/\s*<link rel="manifest"[^>]*>/, "")
        .replace("</head>", `  ${tag}\n</head>`);
      writeFileSync(path, html);
      pages += 1;
    }
  }
})(www);

if (!existsSync(join(www, "welcome", "index.html"))) throw new Error("welcome page missing");
console.log(`Built ${pages} pages into mobile/www for ${api}`);
