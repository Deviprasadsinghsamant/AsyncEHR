import { Button, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { exact, until } from "./client";
import { count } from "./bill";
import "../admin/invoice.css";
import "./pharmacy.css";

const titles = {
  Regular: "Tax invoice",
  Composition: "Bill of supply",
};

function Head({ shop, title, rows }) {
  return (
    <header>
      <div>
        <h2>{shop.name}</h2>
        <p>{shop.address}</p>
        {shop.phone && <p>Phone {shop.phone}</p>}
        <p>Drug licence {shop.licence}</p>
        {shop.gstin && <p>GSTIN {shop.gstin}</p>}
      </div>
      <dl>
        <dt className="billTitle">{title}</dt>
        <dd />
        {rows
          .filter(([, v]) => v)
          .map(([k, v]) => [<dt key={k}>{k}</dt>, <dd key={k + "v"}>{v}</dd>])}
      </dl>
    </header>
  );
}

function Taxes({ tax }) {
  const rows = Object.entries(tax || {}).filter(([, x]) => x.taxable);
  if (!rows.length) return null;
  return (
    <div className="billScroll">
      <table>
        <thead>
          <tr>
            <th>GST rate</th>
            <th>Taxable value</th>
            <th>CGST</th>
            <th>SGST/UTGST</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([rate, x]) => {
            const half = Math.floor(x.tax / 2);
            return (
              <tr key={rate}>
                <td>{rate}%</td>
                <td>{exact(x.taxable)}</td>
                <td>{exact(x.tax - half)}</td>
                <td>{exact(half)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const Sign = ({ shop }) => (
  <footer>
    <span />
    <p className="invoiceSign">
      {shop.pharmacist}
      <span>Registered pharmacist {shop.registration}</span>
    </p>
  </footer>
);

const paid = (c) =>
  c.amount
    ? [exact(c.amount), c.method, c.reference].filter(Boolean).join(" · ")
    : "Nothing to pay";

export function BillSheet({ bill }) {
  const { shop, prescriber } = bill;
  const registered = shop.tax === "Regular";
  return (
    <article className="invoiceSheet billSheet">
      <Head
        shop={shop}
        title={titles[shop.tax] || "Bill"}
        rows={[
          ["Number", bill.number],
          ["Date", dateText(bill.at) + ", " + clock(bill.at)],
          ["Patient", bill.name],
          ["Address", bill.address],
          [
            "Doctor",
            prescriber &&
              [prescriber.name, prescriber.registration]
                .filter(Boolean)
                .join(", "),
          ],
          ["Prescription", prescriber && dateText(prescriber.date)],
        ]}
      />
      <div className="billScroll">
        <table>
          <thead>
            <tr>
              <th>Medicine</th>
              <th>Batch</th>
              <th>Expiry</th>
              <th>Quantity</th>
              <th>MRP</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {bill.lines.map((x, i) => (
              <tr key={i}>
                <td>
                  {x.name}
                  <small>
                    {[
                      x.maker,
                      registered && x.hsn && "HSN " + x.hsn,
                      x.schedule !== "No prescription needed" && x.schedule,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </td>
                <td>{x.lot}</td>
                <td>{until(x.expiry)}</td>
                <td>{count(x.units, x.unit)}</td>
                <td>
                  {exact(x.mrp)}
                  {x.size > 1 && <small>for {x.size}</small>}
                </td>
                <td>{exact(x.gross)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            {bill.discount > 0 && (
              <tr>
                <th colSpan={5}>Discount {bill.percent}%</th>
                <td>−{exact(bill.discount)}</td>
              </tr>
            )}
            {bill.rounding !== 0 && (
              <tr>
                <th colSpan={5}>Rounded down</th>
                <td>−{exact(-bill.rounding)}</td>
              </tr>
            )}
            <tr className="invoiceTotal">
              <th colSpan={5}>Total</th>
              <td>{exact(bill.amount)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p>Paid: {paid(bill)}</p>
      {bill.repeat && <p>Repeat: {bill.repeat}</p>}
      {registered && (
        <>
          <p>Prices include GST.</p>
          <Taxes tax={bill.tax} />
        </>
      )}
      {shop.tax === "Composition" && (
        <p>
          Composition taxable person, not eligible to collect tax on supplies.
        </p>
      )}
      <Sign shop={shop} />
    </article>
  );
}

export function CreditSheet({ note }) {
  return (
    <article className="invoiceSheet billSheet">
      <Head
        shop={note.shop}
        title="Credit note"
        rows={[
          ["Number", note.number],
          ["Date", dateText(note.at) + ", " + clock(note.at)],
          ["For bill", note.bill + ", " + dateText(note.billed)],
          ["Patient", note.name],
        ]}
      />
      <div className="billScroll">
        <table>
          <thead>
            <tr>
              <th>Medicine returned</th>
              <th>Batch</th>
              <th>Quantity</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {note.lines.map((x, i) => (
              <tr key={i}>
                <td>
                  {x.name}
                  <small>{x.maker}</small>
                </td>
                <td>{x.lot}</td>
                <td>{count(x.units, x.unit)}</td>
                <td>{exact(x.net)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="invoiceTotal">
              <th colSpan={3}>Refund</th>
              <td>{exact(note.amount)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p>Refunded: {paid(note)}</p>
      <p>Reason: {note.reason}</p>
      <Taxes tax={note.tax} />
      <Sign shop={note.shop} />
    </article>
  );
}

export function PrintDialog({ title, close, children, more }) {
  return (
    <Modal title={title} className="rxDialog" close={close}>
      {children}
      <div className="stack noPrint">
        <Button primary onClick={() => window.print()}>
          Print / Save PDF
        </Button>
        {more}
      </div>
    </Modal>
  );
}

export function OrderSheet({ order, shop, supplier }) {
  return (
    <article className="invoiceSheet billSheet">
      <Head
        shop={shop}
        title="Purchase order"
        rows={[
          ["Number", order.number],
          ["Date", dateText(order.at)],
          ["Supplier", order.supplierName],
          ["Address", supplier?.address],
          ["Drug licence", supplier?.licence],
          ["Status", order.status],
        ]}
      />
      <div className="billScroll">
        <table>
          <thead>
            <tr>
              <th>Medicine</th>
              <th>Packs</th>
              <th>Received</th>
              <th>Price, before GST</th>
              <th>GST</th>
            </tr>
          </thead>
          <tbody>
            {order.lines.map((x) => (
              <tr key={x.item}>
                <td>
                  {x.name}
                  <small>{x.maker}</small>
                </td>
                <td>
                  {x.packs}
                  {x.size > 1 && <small>of {x.size}</small>}
                </td>
                <td>{x.got}</td>
                <td>{exact(x.cost)}</td>
                <td>{x.rate}%</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="invoiceTotal">
              <th colSpan={4}>Total with GST, about</th>
              <td>{exact(order.total)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      {order.note && <p>{order.note}</p>}
    </article>
  );
}

export function RegisterSheet({ shop, title, rows }) {
  return (
    <article className="invoiceSheet billSheet">
      <Head
        shop={shop}
        title="Schedule H1 register"
        rows={[["Month", title]]}
      />
      <div className="billScroll">
        <table>
          <thead>
            <tr>
              <th>Date and bill</th>
              <th>Patient</th>
              <th>Doctor</th>
              <th>Medicine</th>
              <th>Batch</th>
              <th>Quantity</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((x) => (
              <tr key={x.id}>
                <td>
                  {dateText(x.at)}
                  <small>{x.number}</small>
                </td>
                <td>
                  {x.name}
                  <small>{x.address}</small>
                </td>
                <td>
                  {x.doctor}
                  <small>{x.doctorAddress}</small>
                </td>
                <td>
                  {x.medicine}
                  <small>{x.maker}</small>
                </td>
                <td>
                  {x.lot}
                  <small>{until(x.expiry)}</small>
                </td>
                <td>
                  {x.units < 0
                    ? `${-x.units} returned`
                    : count(x.units, x.unit)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Sign shop={shop} />
    </article>
  );
}
