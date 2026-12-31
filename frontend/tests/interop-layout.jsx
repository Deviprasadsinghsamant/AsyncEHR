import { createRoot } from "react-dom/client";
import { Partners } from "../src/admin/Partners";
import { LabExchange, Packet, Reply } from "../src/interop/Exchange";
const root = createRoot(document.getElementById("root"));
const wait = () => new Promise((r) => setTimeout(r, 100));
const today = "2026-12-31",
  partner = "Long fictional testing laboratory and research institute";
let calls = 0;
window.fetch = async () => {
  calls++;
  return new Response(
    JSON.stringify({
      revision: 1,
      items: {
        DEMO: {
          name: partner,
          partner: "DEMO",
          local: "HERE",
          active: true,
          kind: "Lab",
          evidence: "TEST-CODE",
          at: today,
        },
      },
    }),
  );
};
const packet = {
  schema: "lab-order.v1",
  from: "HERE",
  to: "DEMO",
  id: "0".repeat(32),
  test: "A".repeat(120),
};
function check() {
  const d = document.documentElement;
  if (d.scrollWidth > innerWidth + 1) throw Error("overflow " + d.scrollWidth);
  for (const el of document.querySelectorAll("input,textarea,button,select")) {
    const b = el.getBoundingClientRect();
    if (b.width && (b.left < -1 || b.right > innerWidth + 1))
      throw Error("offscreen " + el.outerHTML.slice(0, 51));
  }
}
async function click(label) {
  const btn = [...document.querySelectorAll("button")].find((x) =>
    x.textContent.includes(label),
  );
  if (!btn) throw Error("missing " + label);
  btn.click();
  await wait();
  check();
}
async function run() {
  root.render(
    <main className="orgDesk">
      <Partners
        data={{
          facilities: [{ id: "site", name: partner }],
          selected: "org",
          clinics: [{ id: "org", name: "Training clinic" }],
        }}
      />
    </main>,
  );
  await wait();
  check();
  if (calls) throw Error("loaded automatically");
  await click("Load partners");
  if (!document.querySelector("input[name=local]"))
    throw Error("setup missing");
  root.render(
    <main className="nursePage stack ops">
      <section className="card stack">
        <LabExchange
          key="start"
          today={today}
          r={{
            actions: ["partner-prepare"],
            labPartners: [{ value: "DEMO", label: partner }],
          }}
        />
      </section>
    </main>,
  );
  await wait();
  await click("Prepare lab order");
  if (!document.querySelector("input[name=expected]"))
    throw Error("due date missing");
  root.render(
    <main className="nursePage stack ops">
      <section className="card stack">
        <LabExchange
          key="send"
          today={today}
          r={{
            actions: ["partner-send", "partner-receive", "partner-revoke"],
            partnerLink: {
              name: partner,
              expires: today,
              subject: "B".repeat(60),
            },
            partnerState: "Awaiting acknowledgement",
            dispatch: packet,
          }}
        />
      </section>
    </main>,
  );
  await wait();
  document.querySelector("summary").click();
  await click("Receive reply");
  if (!document.querySelector("textarea[name=payload]"))
    throw Error("no reply");
  root.render(
    <main className="hospital wardPage stack">
      <div className="card stack">
        <Packet packet={{ ...packet, schema: "summary.v2" }} />
        <Reply />
      </div>
    </main>,
  );
  await wait();
  check();
  document.title = "PASS-" + innerWidth;
}
run()
  .catch((e) => (document.title = "FAIL " + e.message))
  .finally(() => parent.postMessage(document.title, "*"));
