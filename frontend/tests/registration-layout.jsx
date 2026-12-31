import { createRoot } from "react-dom/client";
import { Registration } from "../src/registration/Registration";
import { Intake, intakePayload } from "../src/desk/Intake";
import { QRCodeCanvas } from "qrcode.react";
import { parseFile, decode } from "../src/registration/tools";

const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((resolve) => setTimeout(resolve, 100));
const person = {
  id: "abc123",
  version: 1,
  phone: "9000000100",
  name: "Synthetic patient with a very long name",
  fields: [],
  family: [],
  card: "AE-1234567890ABCDEF",
};
const home = {
  staff: { id: "demo", role: "Dentist", directoryScope: "*" },
  canRegister: true,
  canImport: true,
  canSetup: true,
  clinic: "Example hospital and care centre",
  config: {
    steps: [],
    fields: [{ label: "Group", kind: "text", choices: [] }],
    revision: 1,
  },
  jobs: [],
};
const replies = {
  home,
  fields: home.config,
  lookup: { people: [person] },
  profile: person,
  outages: { rows: [] },
};
window.fetch = async (url, options) =>
  new Response(
    JSON.stringify(replies[JSON.parse(options?.body || "{}").action] || {}),
  );
const find = (s) => document.querySelector(s);
let context = "initial";
function check() {
  if (document.documentElement.scrollWidth > window.innerWidth + 1)
    throw Error("horizontal overflow");
  for (const node of document.querySelectorAll(
    "main button,main input,main select,main svg",
  )) {
    const r = node.getBoundingClientRect();
    if (r.width && (r.left < -1 || r.right > window.innerWidth + 1))
      throw Error("offscreen " + node.outerHTML.slice(0, 60));
  }
}
function type(raw) {
  const el = find('input[name="lookup"]');
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(
    el,
    raw,
  );
  el.dispatchEvent(new Event("input", { bubbles: true }));
}
async function click(label) {
  context = label;
  const el = [...document.querySelectorAll("main button")].find((b) =>
    b.textContent.includes(label),
  );
  if (!el) throw Error("missing button " + label);
  el.click();
  await wait();
  check();
}
async function run() {
  setTimeout(() => {
    if (document.title === "Running")
      parent.postMessage("Timeout " + context, "*");
  }, 5100);
  root.render(<Registration />);
  await wait();
  await wait();
  check();
  type(person.phone);
  await wait();
  await click("Find");
  await click(person.name);
  context = "QR";
  const svg = find(".regBadge svg");
  if (!svg) throw Error("Missing patient card");
  const node = document.createElement("div");
  createRoot(node).render(
    <QRCodeCanvas size={264} level="M" marginSize={4} value={person.card} />,
  );
  await wait();
  const decoded = decode(node.querySelector("canvas").getContext("2d"));
  if (decoded !== person.card) throw Error("QR did not round-trip");
  await click("Migration");
  const data = await parseFile(
    new File(
      ['external_id,name,phone,Group\n001,"Example, Demo",9000000100,Sample'],
      "template.csv",
    ),
    home.config,
  );
  if (data[0].fields[0] !== "Sample" || data[0].external_id !== "001")
    throw Error("CSV field mismatch");
  await click("Downtime");
  let printed = false;
  window.print = () => {
    printed = !!find(".regPaper");
  };
  await click("Print 12 new slips");
  if (!printed || document.querySelectorAll(".regPaper tbody tr").length !== 12)
    throw Error("Missing numbered register");
  await click("Clinic setup");
  await click("Registration fields");
  context = "walk-in";
  root.render(
    <main className="desk">
      <form className="card stack">
        <Intake walk />
      </form>
    </main>,
  );
  await wait();
  type(person.phone);
  await wait();
  await click(person.name);
  const d = intakePayload(Object.fromEntries(new FormData(find("form"))));
  if (d.chart !== person.id || d.name !== person.name || d.lookup)
    throw Error("Incorrect chart payload");
  document.title = "PASS-" + window.innerWidth;
}
run()
  .catch((e) => {
    document.title = "FAIL " + context + " " + e.message;
  })
  .finally(() => parent.postMessage(document.title, "*"));
