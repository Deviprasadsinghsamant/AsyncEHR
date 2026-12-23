import { Modal, Button } from "../shared/UI";
import { PrescriptionSheet } from "./PrescriptionSheet";
import { dateText, clock, money, demographics } from "../shared/api";
const hidden = [
  "owner",
  "fromTemplate",
  "insertedTests",
  "revision",
  "entry",
  "actor",
  "active",
  "author",
  "digest",
  "pieces",
  "image",
  "mime",
  "request",
  "procedure",
  "alias",
  "id",
  "at",
  "source",
  "rank",
  "items",
  "pending",
  "reviewedBy",
];
const prices = ["amount", "price", "total", "discount", "balance"];
export function Details({ data }) {
  return (
    <dl>
      {Object.entries(data).map(([key, v]) => {
        if (
          v == null ||
          v === "" ||
          hidden.includes(key) ||
          (Array.isArray(v) && !v.length)
        )
          return null;
        return (
          <div key={key}>
            <dt>{key === "rx" ? "Medicines" : key}</dt>
            <dd>
              {Array.isArray(v) ? (
                v.map((x, i) => (
                  <article className="report" key={i}>
                    {typeof x === "object" ? (
                      <Details data={x} />
                    ) : typeof x === "number" ? (
                      String(x + 1)
                    ) : (
                      String(x)
                    )}
                  </article>
                ))
              ) : typeof v === "object" ? (
                <Details data={v} />
              ) : prices.includes(key) ? (
                money(v)
              ) : v === true ? (
                "Yes"
              ) : (
                String(v)
              )}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
export function Document({ doc, close, children }) {
  const printable = ["Summary", "Prescription"].includes(doc.kind);
  return (
    <Modal
      title={doc.kind}
      className={printable ? "rxDialog" : undefined}
      close={close}
    >
      {printable ? (
        <PrescriptionSheet doc={doc} />
      ) : (
        <div className="paper stack">
          <h2>{doc.clinic}</h2>
          <strong>
            {doc.subject.name} · {demographics(doc.subject)}
          </strong>
          <p>
            {doc.author} · {dateText(doc.at)} · {clock(doc.at)} IST
          </p>
          <small>
            {doc.status} · {doc.id}
          </small>
          <Details data={doc.content} />
          {doc.content.image && (
            <img
              src={"data:" + doc.content.mime + ";base64," + doc.content.image}
              alt={doc.content.caption}
            />
          )}
          {doc.pages?.map((x, i) => (
            <img
              key={i}
              src={"data:image/jpeg;base64," + x}
              alt={"Rendered report page " + (i + 1)}
            />
          ))}
        </div>
      )}
      <div className="stack noPrint">
        <Button primary onClick={() => window.print()}>
          Print / Save PDF
        </Button>
        {children}
      </div>
    </Modal>
  );
}
