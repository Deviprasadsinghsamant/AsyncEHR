// Run with node tests/workflow-layout.mjs after npm run build. Uses a disposable browser profile.
import { build } from "esbuild";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const chrome =
  process.env.CHROME_BIN ||
  (process.platform === "win32"
    ? "C:/Program Files/Google/Chrome/Application/chrome.exe"
    : "google-chrome");
const root = fileURLToPath(new URL("../", import.meta.url));
const fixture = process.argv.includes("--business")
  ? "business-layout.jsx"
  : process.argv.includes("--operations")
    ? "operations-layout.jsx"
    : process.argv.includes("--quality")
      ? "quality-layout.jsx"
      : process.argv.includes("--interop")
        ? "interop-layout.jsx"
        : process.argv.includes("--pilot")
          ? "pilot-layout.jsx"
          : process.argv.includes("--reconciliation")
            ? "reconciliation-layout.jsx"
            : process.argv.includes("--summary")
              ? "summary-layout.jsx"
              : process.argv.includes("--registration")
                ? "registration-layout.jsx"
                : null;
const folder = mkdtempSync(join(tmpdir(), "ehr-layout-"));
try {
  const script = join(folder, "workflow.js");
  await build({
    stdin: {
      resolveDir: fixture ? join(root, "tests") : root,
      loader: "jsx",
      contents: fixture
        ? readFileSync(join(root, "tests", fixture), "utf8")
        : `
import {createRoot} from "react-dom/client";
import {PendingActions} from "./src/actions/PendingActions";
import {Personal} from "./src/portal/Patient";
let rows=[{id:"example",key:"request",kind:"case",owner:"Clinical team",title:"Review handover",subject:"Fictional patient with a long name",due:"2026-01-10",urgent:true,handover:true,location:"Outpatient centre"}];
const staff={id:"staff",role:"Doctor"};
const snapshot={items:rows,actor:"staff",asOf:"2026-01-11T09:00:00+05:30",today:"2026-01-11",more:[],workflow:{canPause:true,revision:1,policies:{one:{name:"Outpatient centre"}}}};
window.fetch=async path=>new Response(JSON.stringify(path.endsWith("example")?{...rows[0],kind:"Refill",text:"Check my request.",actions:["acknowledge","close"],revision:1}:snapshot));
const root=createRoot(document.getElementById("root"));
const wait=()=>new Promise(resolve=>setTimeout(resolve,80));
function check(){
 const d=document.querySelector("dialog")||document.documentElement;
 if(d.scrollWidth>d.clientWidth+1) throw Error("Horizontal overflow "+d.scrollWidth+" / "+d.clientWidth);
 for(const el of document.querySelectorAll("button,select,textarea,input")){
  const r=el.getBoundingClientRect();
  if(r.width && (r.left < -1|| r.right>window.innerWidth+1)) throw Error("Offscreen "+el.tagName);
 }
}
async function run(){
 root.render(<PendingActions staff={staff} close={()=>{}}/>);
 await wait();await wait();
 document.querySelector(".workPanel summary").click();
 document.querySelectorAll(".workPanel details summary").forEach(e=>e.click());
 await wait();check();
 document.querySelector(".workItem button").click();
 await wait();await wait();check();
 if(!document.querySelector(".workCase textarea"))throw Error("Request detail missing");
 root.render(<Personal staff={{scope:"Patient"}} p={{requests:[],requestSites:[{id:"site",name:"Example",services:{s:"Example service"}}]}} tab="Requests" />);
 await wait();
 const type=document.querySelector('[name="kind"]');
 type.value="Refill";type.dispatchEvent(new Event("change",{bubbles:true}));
 await wait();check();
 if(!document.querySelector('[name="service"]'))throw Error("Missing specialty selector");
 document.title="PASS-"+window.innerWidth;
}
run().catch(e=>{document.title="FAIL "+e.message}).finally(()=>parent.postMessage(document.title,"*"));
`,
    },
    external: ["/static/*"],
    outfile: script,
    jsx: "automatic",
    bundle: true,
    define: { "process.env.NODE_ENV": '"production"' },
  });
  const html = join(folder, "viewport.html");
  writeFileSync(
    join(folder, "layout.html"),
    '<!DOCTYPE html><meta charset="utf-8"><title>Running</title><style>' +
      readFileSync(join(root, "dist/app.css"), "utf8") +
      '</style><div id="root"></div><script>window.onerror=m=>parent.postMessage("FAIL "+m,"*")</script><script src="workflow.js"></script>',
  );
  for (const w of [320, 390, 768, 1280]) {
    writeFileSync(
      html,
      '<!DOCTYPE html><title>Running</title><script>onmessage=e=>document.title=e.data</script><iframe style="border:0" width="' +
        w +
        '" height="820" src="layout.html"></iframe>',
    );
    const dom = execFileSync(
      chrome,
      [
        "--headless",
        "--disable-gpu",
        "--disable-background-networking",
        "--no-first-run",
        "--no-default-browser-check",
        "--hide-scrollbars",
        "--user-data-dir=" + join(folder, "profile" + w),
        "--window-size=" + w + ",860",
        "--dump-dom",
        "--virtual-time-budget=6000",
        pathToFileURL(html).href,
      ],
      {
        encoding: "utf8",
        windowsHide: true,
        timeout: 90000,
        maxBuffer: 8e6,
        stdio: ["ignore", "pipe", "ignore"],
      },
    );
    const title = dom.match(/<title>([^<]+)/)?.[1];
    console.log(w, title);
    assert.equal(title, "PASS-" + w);
  }
} finally {
  rmSync(folder, { recursive: true, force: true, maxRetries: 3 });
}
