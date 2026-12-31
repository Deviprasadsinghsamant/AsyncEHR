import { useState } from "react";
import { createRoot } from "react-dom/client";
import { VisitSummary } from "../src/portal/VisitSummary";
import { summaryFor } from "../src/portal/summary";
import {
  OngoingPlan,
  VisitType,
  PatientInstructions,
} from "../src/clinical/Continuity";
const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((res) => setTimeout(res, 100));
const asOf = "2026-12-23T10:00:00+05:30";
const msg = "क्लिनिक को फ़ोन करें";
const sample = {
  id: "fake",
  duty: "General medicine",
  overview: {
    asOf,
    queue: {
      enabled: true,
      tickets: [{ token: "B03", room: "Room 2", current: "B01", position: 2 }],
    },
    visit: {
      author: "Demo clinician",
      at: asOf,
      goal: "Example",
      complaint: "Example complaint",
      tests: ["Synthetic test"],
      instructions: {
        goalHi: "उदाहरण",
        nextStep: "Call the clinic",
        nextStepHi: msg,
        reviewDate: "2026-12-27",
      },
    },
  },
  appointments: [
    { day: "2026-12-24", time: "10:30", status: "Cancelled" },
    { day: "2026-12-23", time: "08:10", status: "Scheduled" },
    { day: "2026-12-25", time: "11:00", status: "Scheduled" },
  ],
  progress: [
    { id: "1", name: "Synthetic treatment", completed: 1, sessions: [{}, {}] },
  ],
  queueEnabled: true,
  timeline: [
    {
      id: "1",
      kind: "Invoice",
      released: true,
      status: "Issued",
      balance: 25000,
    },
    {
      id: "2",
      kind: "Invoice",
      released: false,
      status: "Issued",
      balance: 50000,
    },
    { id: "3", kind: "Report", released: true, status: "Issued", at: asOf },
    { id: "4", kind: "Result", released: false, status: "Issued", at: asOf },
  ],
};
const assert = (cond, info) => {
  if (!cond) throw Error(info);
};
function check() {
  assert(
    document.documentElement.scrollWidth <= window.innerWidth + 1,
    "Page overflow",
  );
  for (const el of document.querySelectorAll(
    "main button, main input, main textarea,main select, main progress",
  )) {
    const box = el.getBoundingClientRect();
    if (box.width)
      assert(
        box.left >= -1 && box.right <= window.innerWidth + 1,
        "Control overflow " + el.outerHTML.slice(0, 30),
      );
  }
}
function Patient() {
  const [hi, setHindi] = useState(false);
  return (
    <main className="records stack portalRecords">
      <VisitSummary
        p={sample}
        staff={{ scope: "Patient" }}
        hi={hi}
        setHindi={setHindi}
      />
    </main>
  );
}
function Clinician() {
  const [draft, set] = useState({});
  const args = {
    p: sample,
    draft,
    today: "2026-12-23",
    update: (key, value) => set((old) => ({ ...old, [key]: value })),
  };
  return (
    <main className="desk stack">
      <VisitType {...args} />
      <OngoingPlan {...args} />
      <PatientInstructions {...args} />
    </main>
  );
}
async function run() {
  const model = summaryFor(sample, "Patient");
  assert(
    model.balance === 25000 &&
      model.files.length === 1 &&
      model.appt.day === "2026-12-25",
    "Projection mismatch",
  );
  assert(
    !summaryFor(sample, "Scheduling").invoices.length &&
      !summaryFor(sample, "Billing").visit &&
      !summaryFor(sample, "Family").tickets.length,
    "Scope mismatch",
  );
  root.render(<Patient />);
  await wait();
  check();
  assert(
    document.body.textContent.includes("Call the clinic"),
    "Missing patient instruction",
  );
  document.querySelector("button[lang=hi]").click();
  await wait();
  check();
  assert(
    document.body.textContent.includes(msg) &&
      document.body.textContent.includes("B03"),
    "Missing Hindi or queue",
  );
  root.render(<Clinician />);
  await wait();
  document.querySelector(".ongoingPlan button").click();
  document.querySelector(".patientInstructions summary").click();
  await wait();
  check();
  assert(
    document.querySelector(".patientInstructions textarea[lang=hi]") &&
      document.querySelector(".ongoingPlan input[type=date]"),
    "Missing care editor fields",
  );
  document.title = "PASS-" + window.innerWidth;
}
run()
  .catch((e) => (document.title = "FAIL " + e.message))
  .finally(() => parent.postMessage(document.title, "*"));
