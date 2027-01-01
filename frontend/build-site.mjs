import { build } from "esbuild";
import { cp, mkdir, readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { createElement } from "react";
import { renderToString } from "react-dom/server";

// Pre-render the public page during the build so its content and navigation
// load without a client API call or a server-side JS runtime in Cloud Run.
export async function buildSite() {
  const fonts = "node_modules/@fontsource-variable/newsreader/";
  for (const style of ["normal", "italic"]) {
    await cp(
      fonts + "files/newsreader-latin-wght-" + style + ".woff2",
      "dist/newsreader-" + style + ".woff2",
    );
  }
  await cp(fonts + "LICENSE", "dist/newsreader-license.txt");
  await mkdir("node_modules/.cache", { recursive: true });
  await build({
    entryPoints: ["src/site/Site.jsx"],
    platform: "node",
    packages: "external",
    jsx: "automatic",
    bundle: true,
    format: "cjs",
    outfile: "node_modules/.cache/site.cjs",
  });
  const { Site } = createRequire(import.meta.url)(
    "./node_modules/.cache/site.cjs",
  );
  const body = renderToString(createElement(Site));
  await build({
    entryPoints: ["src/site/main.jsx"],
    target: "es2022",
    jsx: "automatic",
    external: ["/static/*"],
    bundle: true,
    minify: true,
    outfile: "dist/home.js",
    define: { "process.env.NODE_ENV": '"production"' },
  });
  const hash = createHash("sha256");
  for (const asset of ["home.js", "home.css", "consultation.webp"])
    hash.update(await readFile("dist/" + asset));
  const v = hash.digest("hex").slice(0, 14);
  await writeFile(
    "dist/home.html",
    `<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>AsyncEHR · Healthcare software for clinics and hospitals</title>
<meta name="description" content="AsyncEHR is software for clinics and hospital outpatient teams. Manage appointments, queues, clinical notes, prescriptions, tests, pharmacy, billing and a patient portal.">
<meta name="theme-color" content="#fcfbf7">
<meta property="og:title" content="AsyncEHR · Healthcare, connected.">
<meta property="og:description" content="Take an interactive tour from check-in to follow-up.">
<meta property="og:type" content="website">
<link rel="icon" href="/static/icon.svg">
<link rel="preload" href="/static/newsreader-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/static/home.css?v=${v}">
</head>
<body><div id="site">${body}</div><script type="module" src="/static/home.js?v=${v}"></script></body>
</html>`,
  );
}
