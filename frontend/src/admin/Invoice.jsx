import { QRCodeSVG } from "qrcode.react";
import { dateText } from "../shared/api";
import { Button, Modal } from "../shared/UI";
import "./invoice.css";

const exact = (paise) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format(paise / 100);

export function upiLink(bill) {
  const fields = {
    pa: bill.seller.upi,
    pn: bill.seller.name,
    am: (bill.amount / 100).toFixed(2),
    cu: "INR",
    tn: bill.number,
  };
  // UPI apps show a plus sign literally, so spaces need %20.
  return (
    "upi://pay?" +
    Object.entries(fields)
      .map(([k, v]) => k + "=" + encodeURIComponent(v))
      .join("&")
  );
}

function Party({ title, who }) {
  return (
    <div>
      <small>{title}</small>
      <strong>{who.name}</strong>
      <p>{who.address}</p>
      <p>
        {who.stateName} ({who.state})
      </p>
      {who.gstin && <p>GSTIN {who.gstin}</p>}
    </div>
  );
}

export function InvoiceSheet({ bill, month }) {
  const { seller, buyer, tax } = bill;
  const registered = Boolean(seller.gstin);
  const period = new Date(month + "-01T12:00:00+05:30").toLocaleDateString(
    "en-IN",
    { month: "long", year: "numeric", timeZone: "Asia/Kolkata" },
  );
  return (
    <article className="invoiceSheet">
      <header>
        <h2>{registered ? "Tax invoice" : "Invoice"}</h2>
        <dl>
          <dt>Number</dt>
          <dd>{bill.number}</dd>
          <dt>Date</dt>
          <dd>{dateText(bill.date)}</dd>
          <dt>Payment due</dt>
          <dd>{dateText(bill.due)}</dd>
          <dt>Status</dt>
          <dd>{bill.status}</dd>
        </dl>
      </header>
      <section className="invoiceParties">
        <Party title="From" who={seller} />
        <Party title="Bill to" who={buyer} />
      </section>
      <table>
        <thead>
          <tr>
            <th>Description</th>
            {registered && <th>SAC</th>}
            <th>Amount</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>
              {seller.service} · {period}
            </td>
            {registered && <td>{seller.sac}</td>}
            <td>{exact(tax.price)}</td>
          </tr>
        </tbody>
        <tfoot>
          {registered && (
            <tr>
              <th colSpan={2}>Taxable value</th>
              <td>{exact(tax.price)}</td>
            </tr>
          )}
          {registered &&
            (seller.state === buyer.state
              ? [
                  ["CGST", tax.cgst, tax.rate / 2],
                  ["SGST/UTGST", tax.sgst, tax.rate / 2],
                ]
              : [["IGST", tax.igst, tax.rate]]
            ).map(([name, value, rate]) => (
              <tr key={name}>
                <th colSpan={2}>
                  {name} {rate}%
                </th>
                <td>{exact(value)}</td>
              </tr>
            ))}
          <tr className="invoiceTotal">
            <th colSpan={registered ? 2 : 1}>Total</th>
            <td>{exact(bill.amount)}</td>
          </tr>
        </tfoot>
      </table>
      {registered ? (
        <p>
          Place of supply: {buyer.stateName} ({buyer.state}). Tax payable on
          reverse charge: No.
        </p>
      ) : (
        <p>The supplier is not registered under GST. No GST is charged.</p>
      )}
      <footer>
        {seller.upi && bill.status === "Outstanding" ? (
          <div className="invoicePay">
            <QRCodeSVG value={upiLink(bill)} size={128} marginSize={2} />
            <p>
              Pay with any UPI app
              <strong>{seller.upi}</strong>
            </p>
          </div>
        ) : (
          <span />
        )}
        <p className="invoiceSign">
          For {seller.name}
          <span>Authorised signatory</span>
        </p>
      </footer>
    </article>
  );
}

export function InvoiceDialog({ bill, month, close }) {
  return (
    <Modal title="Invoice" className="rxDialog" close={close}>
      <InvoiceSheet bill={bill} month={month} />
      <div className="stack noPrint">
        <Button primary onClick={() => window.print()}>
          Print / Save PDF
        </Button>
      </div>
    </Modal>
  );
}
