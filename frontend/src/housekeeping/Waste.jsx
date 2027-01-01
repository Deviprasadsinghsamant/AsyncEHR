import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { csv } from "../pharmacy/bill";
import { download, until } from "../pharmacy/client";
import { PrintDialog } from "../pharmacy/Sheets";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { ask } from "./client";
import { colours, contents, grams, kg } from "./model";
import { Note, Table } from "./Parts";

const bags = (n) => (n === 1 ? "1 bag" : n + " bags");

const Colour = ({ name }) => (
  <span className="wasteColour" data-colour={name}>
    {name}
  </span>
);

function Add({ desk, save, close }) {
  const [colour, choose] = useState("");
  return (
    <Modal title="Record waste bags" close={close}>
      <Form
        label="Add to the register"
        submit={async (d) => {
          await save("waste-add", {
            colour: d.colour,
            bags: Number(d.bags),
            grams: grams(d.weight),
            area: d.area || "",
            codes: d.codes,
          });
          close();
        }}
      >
        <Field
          name="colour"
          label="Colour"
          options={[{ value: "", label: "Choose" }, ...colours]}
          value={colour}
          onChange={(e) => choose(e.target.value)}
        />
        {colour && <small>{contents[colour]}</small>}
        <div className="grid">
          <Field
            name="bags"
            type="number"
            min={1}
            max={200}
            label="Bags or boxes"
            defaultValue={1}
          />
          <Field name="weight" label="Total weight (kg)" inputMode="decimal" />
        </div>
        {desk.areas.length > 0 && (
          <Field
            name="area"
            label="From · optional"
            optional
            options={[
              { value: "", label: "Whole facility" },
              ...desk.areas.map((a) => ({ value: a.id, label: a.name })),
            ]}
          />
        )}
        <Field
          name="codes"
          label="Bar codes on the bags · optional"
          multi
          rows={2}
          maxLength={300}
          optional
        />
      </Form>
    </Modal>
  );
}

function HandOver({ rows, data, save, close }) {
  return (
    <Modal title="Hand over to the collector" close={close}>
      <Form
        label="Record hand-over"
        submit={async (d, form) => {
          await save("waste-send", { ...d, ids: form.getAll("bag") });
          close();
        }}
      >
        <div className="roundList">
          {rows.map((x) => (
            <div key={x.id}>
              <Check name="bag" value={x.id} required={false} defaultChecked>
                <span>
                  <b>
                    {x.colour} · {bags(x.bags)} · {kg(x.grams)}
                  </b>
                  <small>
                    {[dateText(x.at), clock(x.at), x.place]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </span>
              </Check>
            </div>
          ))}
        </div>
        <Field
          name="operator"
          label="Collected by"
          maxLength={120}
          defaultValue={data.operator}
        />
        <div className="grid">
          <Field
            name="vehicle"
            label="Vehicle number · optional"
            maxLength={40}
            optional
          />
          <Field
            name="receipt"
            label="Receipt number · optional"
            maxLength={80}
            optional
          />
        </div>
      </Form>
    </Modal>
  );
}

function Correct({ x, month, save, close }) {
  const [remove, set] = useState(false);
  return (
    <Modal title="Correct an entry" close={close}>
      <Form
        label={remove ? "Strike out this entry" : "Save correction"}
        submit={async (d) => {
          await save("waste-correct", {
            id: x.id,
            month,
            note: d.note,
            ...(remove
              ? { remove: true }
              : { bags: Number(d.bags), grams: grams(d.weight) }),
          });
          close();
        }}
      >
        <p>
          {x.colour} · {dateText(x.at)}, {clock(x.at)} · {x.by}
        </p>
        {!remove && (
          <div className="grid">
            <Field
              name="bags"
              type="number"
              min={1}
              max={200}
              label="Bags or boxes"
              defaultValue={x.bags}
            />
            <Field
              name="weight"
              label="Total weight (kg)"
              inputMode="decimal"
              defaultValue={x.grams / 1000}
            />
          </div>
        )}
        <Check
          name="remove"
          required={false}
          checked={remove}
          onChange={(e) => set(e.target.checked)}
        >
          This entry should not exist
        </Check>
        <Note label="Why" optional={false} />
        <small>The register keeps the old figures and your reason.</small>
      </Form>
    </Modal>
  );
}

const sheetRows = (data) => [
  [
    "Date",
    "Time",
    "Colour",
    "Bags",
    "Weight in kg",
    "From",
    "Bar codes",
    "Recorded by",
    "Handed over",
    "Collected by",
    "Vehicle",
    "Receipt",
    "Struck out",
  ],
  ...[...data.entries]
    .reverse()
    .map((x) => [
      x.day,
      clock(x.at),
      x.colour,
      x.bags,
      (x.grams / 1000).toFixed(3),
      x.place,
      x.codes,
      x.by,
      x.sent?.at.slice(0, 10),
      x.sent?.operator,
      x.sent?.vehicle,
      x.sent?.receipt,
      x.void ? "Yes" : "",
    ]),
];

const cells = (totals) =>
  totals.map((t) => (t.bags ? `${t.grams / 1000}\u00a0(${t.bags})` : "–"));

function MonthSheet({ name, data }) {
  return (
    <article className="invoiceSheet billSheet houseSheet">
      <header>
        <div>
          <h2>{name}</h2>
          <p>Medical waste record · {until(data.month + "-15")}</p>
        </div>
      </header>
      <div className="billScroll">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              {colours.map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.days.map((d) => (
              <tr key={d.day}>
                <td>{dateText(d.day)}</td>
                {cells(d.totals).map((t, i) => (
                  <td key={i}>{t}</td>
                ))}
              </tr>
            ))}
            <tr>
              <th>Month</th>
              {cells(data.totals).map((t, i) => (
                <th key={i}>{t}</th>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <p>Weight in kg, with the number of bags in brackets.</p>
    </article>
  );
}

export function Waste({ desk, post, name }) {
  const { facility } = desk;
  const [month, choose] = useState(desk.today.slice(0, 7)),
    [data, set] = useState(),
    [open, show] = useState(),
    [error, fail] = useState("");
  const lead = desk.rights.includes("lead");
  const load = async () => set(await ask("waste", { facility, month }));
  useEffect(() => {
    if (!/^20\d{2}-(0[1-9]|1[0-2])$/.test(month)) return;
    let live = true;
    fail("");
    ask("waste", { facility, month })
      .then((d) => live && set(d))
      .catch((e) => live && fail(e.message));
    return () => (live = false);
  }, [month]);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (...change) => {
    await post(...change);
    await load();
  };
  const close = () => show();
  const late = data.stored.some((x) => x.late);
  const shown = until(data.month + "-15");
  return (
    <>
      {errorBox(error)}
      <section className="card stack">
        <header>
          <h2>Waiting for the collector</h2>
          <span className="chips">
            {data.stored.length > 0 && (
              <Button onClick={() => show({ kind: "send" })}>Hand over</Button>
            )}
            <Button primary onClick={() => show({ kind: "add" })}>
              Record waste bags
            </Button>
          </span>
        </header>
        {late && (
          <p className="error" role="alert">
            Some yellow waste has been here for more than 48 hours. The 2016
            waste rules then ask you to tell the prescribed authority why, and
            to keep it from harming anyone.
            {data.phone && ` Collector: ${data.phone}.`}
          </p>
        )}
        {!data.stored.length && <Empty>No waste is waiting.</Empty>}
        {data.stored.map((x) => (
          <article className="task" key={x.id}>
            <div>
              <b>
                <Colour name={x.colour} /> {bags(x.bags)} · {kg(x.grams)}
              </b>
              <small className={x.soon ? "danger" : ""}>
                {[
                  x.hours < 1 ? "Less than an hour" : x.hours + " hours here",
                  x.place,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </div>
          </article>
        ))}
      </section>
      <section className="card stack">
        <header>
          <h2>Register · {shown}</h2>
          <Field
            name="month"
            type="month"
            label="Month"
            max={desk.today.slice(0, 7)}
            value={month}
            onChange={(e) => choose(e.target.value)}
          />
        </header>
        <div className="totals">
          {data.totals.map((t) => (
            <div key={t.colour}>
              <small>
                <Colour name={t.colour} />
              </small>
              <b>{kg(t.grams)}</b>
              <small>{bags(t.bags)}</small>
            </div>
          ))}
        </div>
        {data.entries.length > 0 ? (
          <>
            <div className="chips">
              <Button onClick={() => show({ kind: "print" })}>
                Open and print
              </Button>
              <Button
                onClick={() =>
                  download(
                    `medical-waste-${data.month}.csv`,
                    csv(sheetRows(data)),
                  )
                }
              >
                Download for a spreadsheet
              </Button>
            </div>
            <details>
              <summary>Every entry</summary>
              {data.entries.map((x) => (
                <article className="task" key={x.id}>
                  <div className={x.void ? "struck" : ""}>
                    <b>
                      {x.colour} · {bags(x.bags)} · {kg(x.grams)}
                    </b>
                    <small>
                      {[
                        x.void && "Struck out",
                        dateText(x.at),
                        clock(x.at),
                        x.by,
                        x.place,
                        x.codes,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </small>
                    {x.sent && (
                      <small>
                        Collected by{" "}
                        {[
                          x.sent.operator,
                          dateText(x.sent.at),
                          x.sent.vehicle,
                          x.sent.receipt,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </small>
                    )}
                    {x.changes?.map((c) => (
                      <small key={c.at}>
                        Was {bags(c.bags)}, {kg(c.grams)} · {c.by}: {c.reason}
                      </small>
                    ))}
                  </div>
                  {lead && !x.void && (
                    <Button
                      aria-label={`Correct ${x.colour} of ${dateText(x.at)}, ${clock(x.at)}`}
                      onClick={() => show({ kind: "correct", x })}
                    >
                      Correct
                    </Button>
                  )}
                </article>
              ))}
            </details>
          </>
        ) : (
          <Empty>Nothing was recorded in {shown}.</Empty>
        )}
        <small>
          The 2016 rules ask for a register that is updated every day, a monthly
          record on your website, and records kept for five years. Ask your
          state pollution control board what else applies to you.
        </small>
      </section>
      {open?.kind === "add" && <Add {...{ desk, save, close }} />}
      {open?.kind === "send" && (
        <HandOver rows={data.stored} {...{ data, save, close }} />
      )}
      {open?.kind === "correct" && (
        <Correct x={open.x} month={data.month} {...{ save, close }} />
      )}
      {open?.kind === "print" && (
        <PrintDialog title={"Medical waste · " + shown} close={close}>
          <MonthSheet {...{ name, data }} />
        </PrintDialog>
      )}
    </>
  );
}

export function YearTable({ data }) {
  const count = data.months.length;
  return (
    <Table
      caption={`Waste in ${data.year}, in kg`}
      head={["Month", ...colours]}
      rows={[
        ...data.months.map((m) => [
          until(m.month + "-15"),
          ...m.totals.map((t) => (t.grams / 1000).toFixed(3)),
        ]),
        [
          "Total",
          ...data.totals.map((t) => <b>{(t.grams / 1000).toFixed(3)}</b>),
        ],
        [
          "Average a month",
          ...data.totals.map((t) => (t.grams / 1000 / count).toFixed(3)),
        ],
      ]}
    />
  );
}
