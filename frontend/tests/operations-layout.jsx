import { createRoot } from "react-dom/client";
import { Operations } from "../src/admin/Operations";
const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((r) => setTimeout(r, 120));
const today = "2026-12-31";
let calls = 0;
window.fetch = async (path, options) => {
  if (JSON.parse(options.body).action === "support-read")
    return new Response(JSON.stringify({ open: [], closed: [], limit: 600 }));
  calls++;
  return new Response(
    JSON.stringify({
      steps: ["Backup verification and recovery drill"],
      checks: {},
      open: {
        A: {
          id: "A",
          category: "Availability",
          severity: "Critical",
          reference: "SUP-392",
          at: today,
          owner: "Fictional operations lead",
        },
      },
      closed: [],
      severities: ["Routine", "High", "Critical"],
      categories: ["Privacy incident"],
      asOf: today,
      revision: 2,
      invoice: {
        id: "INV",
        status: "Outstanding",
        amount: 500000,
        number: "AE-202612-1234567890",
        reference: "ABC-01",
        due: today,
      },
    }),
  );
};
async function click(label) {
  const item = [...document.querySelectorAll("button")].find(
    (el) => el.textContent === label,
  );
  if (!item) throw Error(label);
  item.click();
  await wait();
  document.querySelectorAll("details").forEach((e) => (e.open = true));
  await wait();
  if (document.documentElement.scrollWidth > innerWidth + 1)
    throw Error("page overflow");
  for (const e of document.querySelectorAll("input,select,button,summary")) {
    const b = e.getBoundingClientRect();
    if (b.width && (b.left < -1 || b.right > innerWidth + 1))
      throw Error("offscreen " + e.outerHTML.slice(0, 52));
  }
}
async function run() {
  root.render(
    <main className="orgDesk">
      <Operations
        clinic={{
          id: "clinic",
          name: "Fictional regional healthcare and diagnostic centre",
        }}
        today={today}
        back={() => {}}
      />
    </main>,
  );
  await wait();
  if (calls) throw Error("loads without request");
  await click("Fetch operations");
  await click("Support");
  await click("Subscriptions");
  if (calls !== 1 || !document.body.textContent.includes("AE-202612"))
    throw Error("request count or invoice");
  document.title = "PASS-" + innerWidth;
}
run()
  .catch((e) => (document.title = "FAIL " + e.message))
  .finally(() => parent.postMessage(document.title, "*"));
