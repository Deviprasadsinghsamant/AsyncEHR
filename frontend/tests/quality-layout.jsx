import { createRoot } from "react-dom/client";
import { ClinicalQuality } from "../src/quality/ClinicalQuality";
import { DraftChanges } from "../src/quality/Compare";

const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((r) => setTimeout(r, 65));
const today = "2026-12-31";
const view = {
  name: "General outpatient consultation",
  service: "service",
  related: { sibling: "Follow-up clinic" },
  specialty: "General medicine",
  today,
  latest: 2,
  form: {
    kind: "general",
    voice: true,
    revision: 2,
    printVersion: 1,
    pages: ["notes", "assessment", "prescription", "investigations"],
    fields: { systemsExam: "Examination by system" },
    summary: ["complaint", "assessment", "followUp"],
    requiredOnSign: ["complaint"],
  },
  lead: "lead",
  leadName: "Dr Fictional Lead",
  candidates: { lead: "Dr Fictional Lead" },
  through: today,
  maxThrough: today,
  canReview: true,
  canManage: true,
  authorised: true,
  stamp: "demo",
  issues: ["Summary"],
  languages: ["English", "Hindi"],
};
let calls = 0,
  score,
  report = 0;
window.fetch = async (url, options) => {
  calls++;
  if (options.body) {
    score = JSON.parse(options.body);
    return new Response("{}");
  }
  if (url.includes("/report?")) {
    report++;
    return new Response(
      JSON.stringify({
        asOf: today,
        totals: {
          Hindi: { samples: 1, matched: 2, omitted: 1, incorrect: 1 },
          English: { samples: 1, matched: 0, omitted: 0, incorrect: 1 },
        },
      }),
    );
  }
  return new Response(JSON.stringify(view));
};
function check() {
  if (document.documentElement.scrollWidth > innerWidth + 1)
    throw Error("horizontal overflow");
  for (const el of document.querySelectorAll("button,input,select,textarea")) {
    const b = el.getBoundingClientRect();
    if (b.width && (b.left < -1 || b.right > innerWidth + 1))
      throw Error("offscreen " + el.outerHTML.slice(0, 55));
  }
}
async function click(label) {
  const button = [...document.querySelectorAll("button")].find(
    (b) => b.textContent === label,
  );
  if (!button) throw Error("missing " + label);
  button.click();
  await wait();
  check();
}
async function fill(el, value) {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set.call(
    el,
    value,
  );
  el.dispatchEvent(
    new Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true }),
  );
  await wait();
}
async function run() {
  root.render(
    <main className="directoryPage stack">
      <ClinicalQuality
        data={{
          items: [
            {
              kind: "service",
              id: "service",
              name: "Long fictional service name across many departments",
              active: true,
              facility: "site",
            },
          ],
        }}
        facility="site"
      />
    </main>,
  );
  await wait();
  await click("Review quality");
  await fill(document.querySelector("select"), "service");
  if (calls) throw Error("automatic reads");
  await click("Open review");
  if (!document.querySelector('option[value="sibling"]'))
    throw Error("missing specialty service");
  await click("Lead access");
  await click("Compare");
  const [draft, correction] = document.querySelectorAll("textarea");
  await fill(draft, "Fictional Alpha\nBeta\nWrong");
  await fill(correction, "Fictional Alpha\nEquivalent\nMissing");
  await click("Compare locally");
  if (calls !== 1) throw Error("comparison uploaded");
  await fill(document.querySelector('input[type="number"]'), "7");
  await fill(document.querySelector(".cqGrid select"), "Hindi");
  const facts = () => document.querySelectorAll(".cqFact select");
  await fill(facts()[0], "matched");
  await fill(facts()[1], "pair-3");
  await fill(facts()[2], "omitted");
  await fill(facts()[3], "incorrect");
  document.querySelector("input[type=checkbox]").click();
  await click("Submit reviewed counts");
  if (
    score?.data.matched !== 2 ||
    score.data.incorrect !== 1 ||
    score.data.omitted !== 1 ||
    JSON.stringify(score).includes("Fictional")
  )
    throw Error("wrong counts or text leakage");
  await click("Results");
  if (report) throw Error("automatic results");
  await click("Fetch results");
  if (
    !document.body.textContent.includes("33.3%") ||
    !document.body.textContent.includes("N/A")
  )
    throw Error("rates");
  await click("Template");
  await click("Results");
  if (report !== 1 || !document.body.textContent.includes("Last updated"))
    throw Error("report cache");
  root.render(
    <main className="directoryPage">
      <DraftChanges
        before={{ complaint: "Example".repeat(18) }}
        after={{ complaint: "Revised example" }}
        labels={{ complaint: "Chief complaint" }}
      />
    </main>,
  );
  await wait();
  check();
  document.title = "PASS-" + innerWidth;
}
run()
  .catch((e) => (document.title = "FAIL " + e.message))
  .finally(() => parent.postMessage(document.title, "*"));
