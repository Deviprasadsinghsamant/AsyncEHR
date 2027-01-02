// Checks the running fictional demo for common accessibility faults.
// Start the demo, then run (the flag is only needed before Node 22):
// node --experimental-websocket tests/accessibility.mjs http://127.0.0.1:8766
// Add a page name such as pharmacy, or home, to check that page only.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const origin = process.argv[2] || "http://127.0.0.1:8766";
if (!["127.0.0.1", "localhost"].includes(new URL(origin).hostname))
  throw Error("Use the local fictional demo only.");
const chrome =
  process.env.CHROME_BIN ||
  (process.platform === "win32"
    ? "C:/Program Files/Google/Chrome/Application/chrome.exe"
    : "google-chrome");
const only =
  process.argv[3] && "/" + process.argv[3].replace(/^(\/|home$)/, "");
const second = "/c/org-000000000002";
const password = "demo-visit-only";
const visits = [
  ["", null, ["/", "/desk", "/portal", "/activate"]],
  ["", "9000000000", ["/desk", "/care", "/registration"]],
  ["portal", "demo-patient", ["/portal"]],
  [second, "9000000001", ["/desk", "/bookings", "/transfers", "/safety"]],
  [
    second,
    "9000000088",
    [
      "/desk",
      "/desk/settings",
      "/wards",
      "/hospital",
      "/diagnostics",
      "/library",
      "/safety",
    ],
  ],
  [
    second,
    "9000000000",
    [
      "/bookings",
      "/transfers",
      "/safety",
      "/pharmacy",
      "/housekeeping",
      "/roster",
    ],
  ],
  [
    second,
    "9000000068",
    ["/desk", "/registration", "/billing", "/desk/settings"],
  ],
  [second, "9000000077", ["/nursing", "/safety"]],
  [second, "9000000078", ["/roster"]],
  [second, "9000000067", ["/housekeeping"]],
  [second, "9000000061", ["/diagnostics"]],
  [second, "9000000065", ["/billing"]],
  [second, "9000000066", ["/pharmacy"]],
];
if (only && !visits.some(([, , pages]) => pages.includes(only)))
  throw Error("No such page in this check: " + only);

// Buttons that open a panel, checked after the desk itself.
const panels = [
  ["Account and reminders"],
  ["Account and reminders", "Help & support"],
  ["Pending actions"],
  ["Open menu"],
];
// Forms on the shared registers. A button that a role does not have is skipped.
const forms = {
  "/": [
    ["Sign in"],
    ["Navigation"],
    ["Show details for Front desk"],
    ["See an example for Pharmacy"],
  ],
  "/bookings": [
    ["Offer time"],
    ["Day list"],
    ["Rooms"],
    ["Rooms", "Add a room"],
  ],
  "/transfers": [
    ["Patient coming here"],
    ["Refer or transfer"],
    ["Linked hospitals"],
    ["Open"],
  ],
  "/safety": [
    ["Open a police case"],
    ["Report an incident"],
    ["Record feedback"],
    ["Open"],
    ["Report a disease"],
    ["Implants"],
    ["Implants", "Add an implant"],
  ],
  "/library": [
    ["Add one"],
    ["Add a list"],
    ["Order sets", "New set"],
    ["Most common"],
  ],
  "/wards": [
    ["Meals"],
    ["Infection rates"],
    ["Open menu", "Meals"],
    ["Open menu", "Infection rates"],
  ],
  "/billing": [["Tariffs", "Add service"]],
  "/pharmacy": [
    ["New bill"],
    ["New bill", "Outside prescription"],
    ["Bills"],
    ["Stock"],
    ["Stock", "Add a medicine"],
    ["Stock", "Add a list"],
    ["Stock", "Opening stock"],
    ["Stock", "Open Example Tablet"],
    ["Stock", "Find a batch"],
    ["Buying"],
    ["Buying", "New order"],
    ["Buying", "Record a delivery"],
    ["Buying", "Add a supplier"],
    ["Buying", "Open Sample Medical Agencies"],
    ["Reports"],
    ["Reports", "Open and print"],
    ["Settings"],
    ["Ward orders"],
  ],
  "/housekeeping": [
    ["Partly done"],
    ["Add a job"],
    ["Requests"],
    ["Requests", "Ask for cleaning"],
    ["Requests", "Record extra cleaning"],
    ["Linen"],
    ["Linen", "Linen round"],
    ["Linen", "Count linen"],
    ["Linen", "Change East ward"],
    ["Waste"],
    ["Waste", "Record waste bags"],
    ["Waste", "Hand over"],
    ["Waste", "Open and print"],
    ["Reports"],
    ["Settings"],
    ["Settings", "Add places"],
    ["Settings", "Change Hema Housekeeping"],
    ["Settings", "Add a person"],
  ],
  "/roster": [
    ["My duties"],
    ["My duties", "Swap"],
    ["My duties", "Ask for leave"],
    ["My duties", "All my leave"],
    ["Roster", "Repeat this week"],
    ["Roster", "Print"],
    ["Requests"],
    ["Requests", "Open"],
    ["Roster", "Ask the team"],
    ["On duty now"],
    ["Attendance"],
    ["Attendance", "Record"],
    ["Reports"],
    ["Reports", "Print"],
    ["Settings"],
    ["Settings", "Add people"],
    ["Settings", "Change Joseph Example"],
    ["Settings", "Add a shift"],
    ["Settings", "Change Nursing"],
    ["Settings", "Add a lead"],
    ["Settings", "Add a type"],
    ["Settings", "Change limits"],
  ],
};

// Runs inside the page and returns a list of faults.
function inspect() {
  const faults = [];
  const dialog = document.querySelector("dialog[open]");
  const area = dialog || document.body;
  const shown = (el) => {
    const r = el.getBoundingClientRect(),
      s = getComputedStyle(el);
    return (
      r.width > 0 &&
      r.height > 0 &&
      s.visibility !== "hidden" &&
      !el.closest("[aria-hidden=true],[inert]") &&
      Number(s.opacity) > 0
    );
  };
  const describe = (el) =>
    el.tagName.toLowerCase() +
    (el.className && typeof el.className === "string"
      ? "." + el.className.trim().split(/\s+/).join(".")
      : "") +
    ' "' +
    (el.textContent || el.name || "").trim().slice(0, 40) +
    '"';
  const label = (el) =>
    el.getAttribute("aria-label") ||
    (el.getAttribute("aria-labelledby") || "")
      .split(" ")
      .map((id) => document.getElementById(id)?.textContent)
      .join("") ||
    [...(el.labels || [])].map((l) => l.textContent).join("") ||
    el.title ||
    "";
  if (!document.documentElement.lang) faults.push("Page language missing");
  if (!document.title) faults.push("Page title missing");
  const heads = [...document.querySelectorAll("h1")].filter(shown);
  if (!dialog && heads.length !== 1)
    faults.push(heads.length + " main headings");
  if (!dialog && !document.querySelector("main"))
    faults.push("Main area missing");
  if (dialog && !dialog.contains(document.activeElement))
    faults.push("Keyboard focus is outside the panel");
  const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
  for (const id of new Set(ids.filter((x, i) => ids.indexOf(x) !== i)))
    faults.push("Repeated id " + id);
  for (const el of area.querySelectorAll("button,a[href],summary"))
    if (shown(el)) {
      if (!(el.textContent.trim() || label(el)))
        faults.push("No name: " + describe(el));
      const r = el.getBoundingClientRect();
      if (r.height < 24 && getComputedStyle(el).display !== "inline")
        faults.push(
          "Small target " + Math.round(r.height) + "px: " + describe(el),
        );
    }
  for (const el of area.querySelectorAll("input,select,textarea"))
    if (shown(el) && el.type !== "hidden" && !label(el).trim())
      faults.push("No label: " + describe(el));
  for (const el of area.querySelectorAll("img"))
    if (!el.hasAttribute("alt")) faults.push("Image without text");
  const canvas = document.createElement("canvas").getContext("2d", {
    willReadFrequently: true,
  });
  const colour = (value) => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = value;
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top, under) =>
    [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const light = (c) => {
    const [r, g, b] = c.map((v) => {
      v /= 255;
      return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const seen = new Set();
  const walk = document.createTreeWalker(area, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const el = walk.currentNode.parentElement;
    if (
      !walk.currentNode.data.trim() ||
      !shown(el) ||
      el.closest("svg,option,script,style,:disabled")
    )
      continue;
    const layers = [];
    let picture = false;
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.backgroundImage !== "none") picture = true;
      layers.push(colour(s.backgroundColor));
      if (layers.at(-1)[3] === 1) break;
    }
    if (picture) continue;
    let back = [255, 255, 255, 1];
    for (const layer of layers.reverse()) back = over(layer, back);
    const style = getComputedStyle(el);
    const front = over(colour(style.color), back);
    const [a, b] = [light(front), light(back)].sort((x, y) => y - x);
    const ratio = (a + 0.05) / (b + 0.05);
    const size = parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && +style.fontWeight >= 700);
    if (ratio < (large ? 3 : 4.5)) {
      const text = "Low contrast " + ratio.toFixed(2) + ": " + describe(el);
      if (!seen.has(text)) faults.push(text);
      seen.add(text);
    }
  }
  if (document.documentElement.scrollWidth > innerWidth + 1)
    faults.push("Page is wider than the screen");
  return faults;
}

const profile = mkdtempSync(join(tmpdir(), "ehr-a11y-"));
const browser = spawn(chrome, [
  "--headless=new",
  "--disable-gpu",
  "--no-first-run",
  "--remote-debugging-port=0",
  "--user-data-dir=" + profile,
  "about:blank",
]);
let failed = 0;
try {
  const endpoint = await new Promise((resolve, reject) => {
    let text = "";
    browser.stderr.on("data", (d) => {
      text += d;
      const found = text.match(/ws:\/\/\S+/);
      if (found) resolve(found[0]);
    });
    browser.on("exit", () => reject(Error("Chrome closed. " + text)));
  });
  const socket = new WebSocket(endpoint);
  await new Promise((resolve) => (socket.onopen = resolve));
  let count = 0;
  const waiting = new Map();
  socket.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (waiting.has(m.id)) waiting.get(m.id)(m);
  };
  const send = (method, params = {}, sessionId) =>
    new Promise((resolve, reject) => {
      const id = ++count;
      waiting.set(id, (m) =>
        m.error ? reject(Error(m.error.message)) : resolve(m.result),
      );
      socket.send(JSON.stringify({ id, method, params, sessionId }));
    });
  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  for (const [area, account, every] of visits) {
    const pages = every.filter((x) => !only || x === only);
    if (!pages.length) continue;
    // A separate browser context keeps each person's session apart.
    const { browserContextId } = await send("Target.createBrowserContext");
    const { targetId } = await send("Target.createTarget", {
      url: "about:blank",
      browserContextId,
    });
    const { sessionId } = await send("Target.attachToTarget", {
      targetId,
      flatten: true,
    });
    const run = async (expression) => {
      const r = await send(
        "Runtime.evaluate",
        { expression, awaitPromise: true, returnByValue: true },
        sessionId,
      );
      if (r.exceptionDetails)
        throw Error(r.exceptionDetails.exception?.description);
      return r.result.value;
    };
    const base = area === "portal" ? "" : area;
    const open = async (path) => {
      await send("Page.navigate", { url: origin + base + path }, sessionId);
      // The start screen can stay up briefly while the demo wakes.
      for (let i = 0; i < 20; i++) {
        await pause(400);
        if (i > 2 && (await run('!document.querySelector(".opening")'))) break;
      }
    };
    if (account) {
      await open("/activate");
      const portal = area === "portal";
      const status = await run(
        `fetch(${JSON.stringify(base + (portal ? "/api/portal/login" : "/api/login"))},{method:"POST",headers:{"Content-Type":"application/json","X-Clinic":"1","X-Clinic-Protocol":"2"},body:${JSON.stringify(
          JSON.stringify({
            [portal ? "account" : "phone"]: account,
            password,
          }),
        )}}).then(r=>r.status)`,
      );
      if (status !== 200) throw Error("Demo sign-in failed for " + account);
    }
    for (const path of pages)
      for (const width of [1280, 360]) {
        await send(
          "Emulation.setDeviceMetricsOverride",
          { width, height: 800, deviceScaleFactor: 1, mobile: width < 768 },
          sessionId,
        );
        const report = async (name) => {
          const faults = await run(`(${inspect})()`);
          failed += faults.length;
          console.log(
            `${faults.length ? "FAULT" : "ok"} ${base + path} ${account || "signed out"} ${width} ${name}`,
          );
          for (const text of faults) console.log("   " + text);
        };
        await open(path);
        await report("");
        if (!account && !forms[path]) continue;
        const extra = ["/desk", "/portal"].includes(path)
          ? panels
          : forms[path] || [];
        for (const steps of extra) {
          await open(path);
          let found = true;
          for (const step of steps) {
            found &&= await run(
              `(()=>{const b=[...document.querySelectorAll("button")].find(b=>b.getClientRects().length&&((b.ariaLabel||b.textContent.trim().replace(/ \\(\\d+\\)$/,""))+":").startsWith(${JSON.stringify(step + ":")}));b?.click();return !!b})()`,
            );
            await pause(900);
          }
          if (found) await report(steps.join(" > "));
        }
      }
    await send("Target.disposeBrowserContext", { browserContextId });
  }
  socket.close();
} finally {
  browser.kill();
  await new Promise((resolve) => setTimeout(resolve, 500));
  rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
process.exitCode = failed ? 1 : 0;
