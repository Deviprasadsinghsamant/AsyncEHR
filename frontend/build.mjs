import { build } from "esbuild";
import { buildSite } from "./build-site.mjs";
import { cp, rm, writeFile, readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
await cp("public", "dist", { recursive: true });
await buildSite();
await build({
  entryPoints: ["src/registration/tools.js"],
  bundle: true,
  minify: true,
  target: "es2022",
  format: "esm",
  outfile: "dist/registration-tools.js",
});
await build({
  entryPoints: ["src/display/main.jsx"],
  bundle: true,
  external: ["/static/*"],
  minify: true,
  jsx: "automatic",
  target: "es2022",
  outfile: "dist/display.js",
  define: { "process.env.NODE_ENV": '"production"' },
});
const tv = createHash("sha256")
  .update(await readFile("dist/display.js"))
  .update(await readFile("dist/display.css"))
  .digest("hex")
  .slice(0, 14);
await writeFile(
  "dist/display.html",
  `<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Waiting room · AsyncEHR</title><link rel="icon" href="/static/icon.svg"><link rel="stylesheet" href="/static/display.css?v=${tv}"></head><body><div id="root"></div><script type="module" src="/static/display.js?v=${tv}"></script></body></html>`,
);
const font = "node_modules/@fontsource-variable/dm-sans/";
await cp(font + "files/dm-sans-latin-wght-normal.woff2", "dist/dm-sans.woff2");
await cp(font + "LICENSE", "dist/dm-sans-license.txt");
await build({
  entryPoints: ["src/main.jsx"],
  bundle: true,
  external: ["/static/*"],
  minify: true,
  jsx: "automatic",
  target: "es2022",
  outfile: "dist/app.js",
  define: { "process.env.NODE_ENV": '"production"' },
  legalComments: "eof",
});
const hash = createHash("sha256");
for (const file of [
  "app.js",
  "registration-tools.js",
  "dm-sans.woff2",
  "icon.svg",
  "app.css",
  "sw.js",
  "manifest.webmanifest",
  "portal.webmanifest",
])
  hash.update(await readFile("dist/" + file));
const version = hash.digest("hex").slice(0, 14);
for (const portal of [false, true]) {
  await writeFile(
    portal ? "dist/portal.html" : "dist/index.html",
    `<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#087968"><link rel="manifest" href="/static/${portal ? "portal" : "manifest"}.webmanifest"><link rel="icon" href="/static/icon.svg"><link rel="apple-touch-icon" href="/static/icon-192.png"><title>${portal ? "My care" : "Clinic desk"} · AsyncEHR</title><link rel="stylesheet" href="/static/app.css?v=${version}"></head><body><div id="root"><div class="opening" role="status"><span class="brand"><img src="/static/icon.svg" alt="" width="34" height="34"><span>Async<span class="wordmarkAccent">EHR</span></span></span><p>Opening…</p><small>Starting up. This can take a few seconds.</small></div></div><script type="module" src="/static/app.js?v=${version}"></script></body></html>`,
  );
}
await writeFile(
  "dist/sw.js",
  (await readFile("public/sw.js", "utf8")).replaceAll("BUNDLE_HASH", version),
);
// Firebase Hosting serves the same pages without waiting for the app to wake.
// firebase.json lists them. Everything else still reaches Cloud Run.
const site = "../hosting/site";
await rm(site, { recursive: true, force: true });
await cp("dist", site + "/static", {
  recursive: true,
  filter: (file) => !file.endsWith(".html"),
});
for (const [from, to] of [
  ["home.html", "index.html"],
  ["index.html", "app.html"],
  ["portal.html", "portal.html"],
  ["display.html", "display.html"],
  ["sw.js", "sw.js"],
])
  await cp("dist/" + from, site + "/" + to);
