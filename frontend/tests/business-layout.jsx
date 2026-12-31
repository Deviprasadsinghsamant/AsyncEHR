import { createRoot } from "react-dom/client";
import { Operations } from "../src/admin/Operations";
import { InvoiceDialog } from "../src/admin/Invoice";
import { PlanNotice, SupportPanel } from "../src/shared/Support";

const at = "2026-12-30T10:00:00+05:30";
const item = (id, support) => ({
  id,
  by: "x",
  name: "Dr. Example With A Long Name",
  role: "Facility admin",
  category: "Something is not working",
  urgent: !support,
  at,
  messages: [
    {
      id: id + "1",
      name: "Dr. Example",
      text: "The queue screen shows " + "averylongunbrokenword".repeat(8),
      at,
      support: false,
    },
    ...(support
      ? [
          {
            id: id + "2",
            name: "AsyncEHR support",
            text: "Fixed.",
            at,
            support,
          },
        ]
      : []),
  ],
});
const threads = {
  open: [item("a", false), item("b", true)],
  closed: [{ ...item("c", true), closedAt: at, closedBy: "AsyncEHR support" }],
  limit: 600,
};
const party = {
  name: "Fictional Multispecialty Clinic Private Limited",
  address: "Second floor, Example Business Centre, Example Road\nPune 411001",
  state: "27",
  stateName: "Maharashtra",
  gstin: "27AAPFU0939F1ZV",
};
const seller = {
  ...party,
  name: "Example Software",
  service: "AsyncEHR clinic software",
  sac: "998314",
  rate: 18,
  upi: "example@bank",
  revision: 1,
};
export const bill = {
  id: "i",
  status: "Outstanding",
  amount: 117999,
  tax: { price: 99999, rate: 18, cgst: 9000, sgst: 9000, igst: 0 },
  date: "2026-12-30",
  due: "2027-01-10",
  number: "AE/26-27/0001",
  reference: "SUB-01",
  seller,
  buyer: party,
};
const state = {
  revision: 1,
  checks: {},
  open: {},
  closed: [],
  invoice: bill,
  asOf: at,
  steps: ["Clinic contacts and escalation owner"],
  categories: ["Access"],
  severities: ["Routine", "High", "Critical"],
  profile: seller,
  customer: party,
  states: { 27: "Maharashtra", 29: "Karnataka" },
};
window.fetch = async (path, options) => {
  const body = options?.body ? JSON.parse(options.body) : {};
  const data = path.endsWith("v2/support")
    ? {
        ...threads,
        categories: ["Something is not working", "Plan or billing"],
        plan: {
          state: "trial",
          days: 3,
          through: "2027-01-02",
          pauses: "2027-01-09",
        },
      }
    : body.action === "support-read"
      ? threads
      : state;
  return new Response(JSON.stringify(data));
};
const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((resolve) => setTimeout(resolve, 120));
const fail = (text) => {
  throw Error(text);
};
function check(name) {
  document
    .querySelectorAll("details")
    .forEach((d) => d.setAttribute("open", ""));
  const area = document.querySelector("dialog") || document.documentElement;
  if (area.scrollWidth > area.clientWidth + 1)
    fail(name + " overflow " + area.scrollWidth + " / " + area.clientWidth);
  for (const el of area.querySelectorAll("button,select,textarea,input,p")) {
    const r = el.getBoundingClientRect();
    if (r.width && (r.left < -1 || r.right > innerWidth + 1))
      fail(name + " offscreen " + el.tagName);
  }
}
const press = (label) =>
  [...document.querySelectorAll("button")]
    .find((b) => b.textContent.trim() === label)
    .click();
async function run() {
  let topic;
  root.render(
    <PlanNotice
      plan={{
        state: "trial",
        days: 3,
        through: "2027-01-02",
        pauses: "2027-01-09",
      }}
      open={(x) => (topic = x)}
    />,
  );
  await wait();
  check("notice");
  press("Continue after trial");
  if (topic !== "Plan or billing") fail("Plan topic missing");
  root.render(<SupportPanel topic={topic} close={() => {}} />);
  await wait();
  check("support");
  if (document.querySelector('[name="category"]').value !== topic)
    fail("Topic not selected");
  root.render(
    <Operations
      key="ops"
      clinic={{ id: "asyncbros", name: "Fictional clinic" }}
      today="2026-12-30"
      back={() => {}}
    />,
  );
  await wait();
  press("Fetch operations");
  await wait();
  press("Support");
  await wait();
  await wait();
  check("requests");
  if (!document.body.textContent.includes("Requests from the clinic"))
    fail("Clinic requests missing");
  press("Subscriptions");
  await wait();
  check("billing");
  press("View invoice");
  await wait();
  check("invoice");
  if (!document.querySelector(".invoicePay svg")) fail("UPI code missing");
  root.render(<InvoiceDialog bill={bill} month="2026-12" close={() => {}} />);
  await wait();
  check("sheet");
  document.title = "PASS-" + innerWidth;
}
run()
  .catch((e) => {
    document.title = "FAIL " + e.message;
  })
  .finally(() => parent.postMessage(document.title, "*"));
