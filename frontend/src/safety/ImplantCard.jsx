import { useState } from "react";
import { Button, Modal } from "../shared/UI";
import { dateText } from "../shared/api";
import "./implants.css";

const words = {
  hi: {
    title: "आपके इम्प्लांट",
    open: "इम्प्लांट कार्ड देखें",
    note: "किसी भी स्कैन, ऑपरेशन या दाँत के इलाज से पहले यह कार्ड दिखाएँ।",
  },
  en: {
    title: "Your implants",
    open: "Open implant card",
    note: "Show this card before any scan, operation or dental treatment.",
  },
};

const facts = (x) =>
  [
    ["Maker", x.maker],
    ["Model", x.model],
    ["Lot", x.lot],
    ["Serial number", x.serial],
    [
      "Where",
      [x.body, x.side].filter((s) => s !== "Not applicable").join(", "),
    ],
    ["Put in on", dateText(x.date)],
    ["By", [x.surgeon, x.place].filter(Boolean).join(", ")],
    ["MRI safety", x.mri],
    ["Removed on", x.removed && dateText(x.removed)],
  ].filter(([, value]) => value);

export function ImplantSheet({ person, items, close, text = words.en }) {
  return (
    <Modal title="Implant card" close={close} className="letterDialog">
      <div className="implantCard stack">
        <strong>{person}</strong>
        {items.map((x) => (
          <article key={x.id}>
            <h3>{x.product}</h3>
            <dl>
              {facts(x).map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          </article>
        ))}
        <p>{text.note}</p>
      </div>
      <div className="noPrint">
        <Button primary onClick={() => window.print()}>
          Print / Save PDF
        </Button>
      </div>
    </Modal>
  );
}

/** The patient's own list in the portal. */
export function MyImplants({ p, hi }) {
  const [open, show] = useState(false);
  if (!p.implants?.length) return null;
  const text = hi ? words.hi : words.en;
  return (
    <article>
      <h3>{text.title}</h3>
      {p.implants.slice(0, 3).map((x) => (
        <div key={x.id}>
          <strong>{x.product}</strong>
          <p>
            {x.body} · {dateText(x.date)}
            {x.status === "Removed" && " · " + (hi ? "निकाला गया" : "Removed")}
          </p>
        </div>
      ))}
      <Button onClick={() => show(true)}>{text.open}</Button>
      {open && (
        <ImplantSheet
          person={p.name}
          items={p.implants}
          close={() => show(false)}
          text={text}
        />
      )}
    </article>
  );
}
