import { createRoot } from "react-dom/client";
import { Pilot } from "../src/admin/pilot/Pilot";
const root = createRoot(document.getElementById("root"));
const today = "2026-12-29",
  asOf = today + "T11:30:00+05:30";
const wait = () => new Promise((r) => setTimeout(r, 100));
const clinics = ["a", "b"].map((id) => ({
  id,
  name: "Fictional training and outpatient centre " + id,
}));
const facilities = [
  { id: "1", name: "Diagnostic wing for the pilot programme" },
];
const rows = clinics.map((c) => ({
  id: c.id,
  clinic: c.id,
  site: facilities[0].name,
  start: today,
  end: today,
  asOf,
  cost: 1234500,
  margin: 50000,
  perVisit: 123400,
  input: {
    reference: "REF-1",
    basis: "Measured",
    outcome: "Renewed",
    price: 1000000,
  },
  overages: {},
  stats: {
    completed: 10,
    active: 6,
    scheduled: 7,
    delivery: {},
    finance: {},
    wait: { n: 3, p90: 12, median: 7 },
    weekly: [{ start: today, roles: { clinicians: 3 } }],
    series: Array.from({ length: 7 }, (_, i) => ({
      day: "2026-12-" + (23 + i),
      completed: i,
      scheduled: true,
    })),
  },
}));
let calls = 0;
window.fetch = async (url, options) => {
  calls++;
  const { action } = JSON.parse(options.body);
  return new Response(
    JSON.stringify(
      {
        "pilot-fetch": rows[0],
        "pilot-history": { items: rows },
        "pilot-compare": {
          blockers: ["Resolve outstanding incidents"],
          paid: 1,
          renewed: 1,
          rows,
          permission: { allowed: false },
        },
        "pilot-lab-read": {
          revision: 2,
          state: "Sent",
          partner: "LAB-01",
          checks: [],
          missing: ["Amendment", "Original"],
          events: [{ result: "Retry", at: asOf }],
          samples: [{ order: "DEMO-EXAMPLE" }],
          received: [],
        },
      }[action],
    ),
  );
};
function check() {
  const doc = document.documentElement;
  if (doc.scrollWidth > doc.clientWidth + 1)
    throw Error("page overflow " + doc.scrollWidth);
  for (const el of document.querySelectorAll("select,input,button,textarea")) {
    const b = el.getBoundingClientRect();
    if (b.width && (b.left < -1 || b.right > window.innerWidth + 1))
      throw Error("offscreen " + el.outerHTML.slice(0, 68));
  }
}
async function click(label) {
  const el = [...document.querySelectorAll("button")].find(
    (x) => x.offsetWidth && x.textContent.includes(label),
  );
  if (!el) throw Error("missing " + label);
  el.click();
  await wait();
  check();
}
async function run() {
  root.render(
    <main className="orgDesk stack">
      <Pilot data={{ today, selected: "a", clinics, facilities }} />
    </main>,
  );
  await wait();
  check();
  await click("Weekdays only");
  if (calls || !document.body.textContent.includes("5 scheduled days"))
    throw Error("schedule");
  await click("Fetch activity");
  if (!document.querySelector('input[name="price"]'))
    throw Error("missing offer");
  await click("Compare");
  await click("Load saved reviews");
  await click("Compare partners");
  if (!document.querySelector('input[name="first"]'))
    throw Error("missing approval");
  await click("Lab rehearsal");
  await click("Load run");
  await click("Mismatch");
  if (!document.querySelector("textarea").value.includes("DEMO"))
    throw Error("missing reply");
  await click("Activity");
  if (calls !== 4) throw Error("unexpected reads " + calls);
  document.title = "PASS-" + window.innerWidth;
}
run()
  .catch((e) => (document.title = "FAIL " + e.message))
  .finally(() => parent.postMessage(document.title, "*"));
