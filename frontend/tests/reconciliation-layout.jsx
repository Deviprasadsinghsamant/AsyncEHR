import { createRoot } from "react-dom/client";
import { Reconciliation } from "../src/operations/Reconciliation";
import { Registration } from "../src/registration/Registration";
const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((resolve) => setTimeout(resolve, 100));
const today = "2026-12-29";
let calls = 0;
async function query(action) {
  calls++;
  if (action === "order-coverage")
    return {
      checked: 32,
      page: 1,
      last: 2,
      asOf: today,
      exceptions: [
        {
          id: "example",
          category: "Imaging",
          patient: "testchart",
          issue: "Outside tracking · check original account",
          day: today,
        },
      ],
    };
  if (action === "charge-history")
    return {
      asOf: today + "T11:30:00+05:30",
      days: Array.from({ length: 14 }, (_, i) => ({
        day: "2026-12-" + (29 - i),
        size: 50,
        flags: 1,
        unreviewed: 3,
      })),
    };
  return {
    day: today,
    asOf: today + "T10:30:00+05:30",
    last: 2,
    page: 0,
    stamp: "fake",
    totals: {
      size: 28,
      reviewed: 1,
      billed: 199999999,
      pending: 4280000,
      states: { Unbilled: 2, Billed: 25, "Needs pricing": 1 },
    },
    items: [
      {
        category: "Laboratory",
        id: "000111222",
        patient: "abcd123456",
        state: "Needs pricing",
        issue: "Pricing authorisation missing",
        at: today,
      },
      {
        category: "Consultation",
        id: "aaa11111",
        patient: "ababab",
        state: "Billed",
        invoice: "bbbbbbbb",
        total: 199999999,
        at: today,
      },
    ],
  };
}
function check() {
  const d = document.documentElement;
  if (d.scrollWidth > d.clientWidth + 1)
    throw Error("overflow " + d.scrollWidth);
  for (const node of document.querySelectorAll(
    "button,input,select,textarea",
  )) {
    const r = node.getBoundingClientRect();
    if (r.width && (r.left < -1 || r.right > window.innerWidth + 1))
      throw Error("offscreen " + node.outerHTML.slice(0, 60));
  }
}
async function click(label) {
  const button = [...document.querySelectorAll("button")].find((x) =>
    x.textContent.includes(label),
  );
  if (!button) throw Error("missing " + label);
  button.click();
  await wait();
  check();
}
async function run() {
  root.render(<Reconciliation today={today} supervisor query={query} />);
  await wait();
  check();
  if (calls) throw Error("Auto fetch");
  await click("Check charges");
  await click("Last 14 days");
  if (
    calls !== 2 ||
    !document.querySelector('.chargeReport input[name="reason"]')
  )
    throw Error("Missing review");
  document.querySelector(".chargeCoverage summary").click();
  await click("Check latest page");
  if (!document.querySelector(".chargeCoverage article"))
    throw Error("Missing coverage");
  window.fetch = async () =>
    new Response(
      JSON.stringify({
        today,
        clinic: "Fictional clinic",
        staff: { id: "staff", role: "Dentist" },
        canSetup: true,
        canRegister: true,
        canImport: true,
        jobs: [],
        config: {
          steps: ["team", "fields", "migration", "rehearsal", "downtime"],
          fields: [],
          revision: 5,
        },
      }),
    );
  root.render(<Registration />);
  await wait();
  await wait();
  await click("Clinic setup");
  if (!document.querySelector('input[name="recoveryMs"]'))
    throw Error("Missing recovery time");
  document.title = "PASS-" + window.innerWidth;
}
run()
  .catch((e) => (document.title = "FAIL " + e.message))
  .finally(() => parent.postMessage(document.title, "*"));
