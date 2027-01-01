import { useEffect, useRef, useState } from "react";
import { useCommands } from "../operations/client";
import { errorBox, Pages } from "../operations/Parts";
import { Button, Empty, Field, Form, Modal } from "../shared/UI";
import { api, clock, dateText, uuid } from "../shared/api";
import { ImplantSheet } from "./ImplantCard";
import { PatientFields } from "./Reports";
import "./implants.css";

const read = (action, data) =>
  api("v2/implants/read", { action, data, request_id: uuid() });
const day = () => new Date(Date.now() + 19800000).toISOString().slice(0, 10);
const steps = {
  correct: "Correct details",
  removed: "Record removal",
  told: "Patient told about a recall",
  mistake: "Entered by mistake",
};
const past = {
  Added: "Added",
  correct: "Details corrected",
  removed: "Removed",
  told: "Patient told about a recall",
  mistake: "Marked as a mistake",
};
const MRI = ["Not known", "MR safe", "MR conditional", "MR unsafe"];
const SIDES = ["Not applicable", "Left", "Right", "Both sides"];

export function ImplantFields({ c = {}, choices = {} }) {
  const field = (name, label, more) => (
    <Field
      name={name}
      label={label}
      maxLength={120}
      defaultValue={c[name]}
      {...more}
    />
  );
  return (
    <div className="grid">
      {field("product", "Implant", { placeholder: "Knee joint, stent, lens" })}
      {field("maker", "Maker")}
      {field("model", "Model · optional", { maxLength: 80, optional: true })}
      {field("lot", "Lot number", { maxLength: 60, optional: true })}
      {field("serial", "Serial number", { maxLength: 60, optional: true })}
      {field("expiry", "Expiry date · optional", {
        type: "date",
        optional: true,
      })}
      {field("body", "Where in the body")}
      {field("side", "Side", { options: choices.sides || SIDES })}
      {field("date", "Put in on", {
        type: "date",
        max: day(),
        defaultValue: c.date || day(),
      })}
      {field("surgeon", "Surgeon")}
      {field("mri", "MRI safety, from the packet", {
        options: choices.mri || MRI,
      })}
      {field("note", "Note · optional", { maxLength: 500, optional: true })}
    </div>
  );
}

/** The implants on an open chart, with a way to add one. */
export function Carried({ p, source, reload, canAdd, facility }) {
  const [form, open] = useState(""),
    { post } = useCommands(facility, "v2/implants");
  const items = p.implants || [];
  if (!items.length && !canAdd) return null;
  return (
    <div className="stack carried">
      {items.length > 0 && (
        <div className="notice">
          <b>Implants</b>
          <ul>
            {items.map((x) => (
              <li key={x.id}>
                {[
                  x.product,
                  x.body,
                  x.side !== "Not applicable" && x.side,
                  dateText(x.date),
                  x.status === "Removed" ? "Removed" : x.mri,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="row">
        {items.length > 0 && (
          <Button onClick={() => open("card")}>Implant card</Button>
        )}
        {canAdd && (
          <Button icon="plus" onClick={() => open("add")}>
            Add an implant
          </Button>
        )}
      </div>
      {form === "card" && (
        <ImplantSheet person={p.name} items={items} close={() => open("")} />
      )}
      {form === "add" && (
        <Modal
          title={"Add an implant · " + p.name}
          close={() => open("")}
          className="letterDialog"
        >
          <Form
            label="Save implant"
            submit={async (d) => {
              await post("add", { ...d, ...source });
              open("");
              await reload();
            }}
          >
            <ImplantFields />
            <small>Enter the lot, the serial number or both.</small>
          </Form>
        </Modal>
      )}
    </div>
  );
}

function Detail({ id, facility, choices, close, changed }) {
  const [c, set] = useState(),
    [action, choose] = useState(""),
    [card, show] = useState(false),
    [error, fail] = useState("");
  const { post } = useCommands(facility, "v2/implants");
  const load = () =>
    read("detail", { facility, id })
      .then(set)
      .catch((e) => fail(e.message));
  useEffect(() => {
    load();
  }, []);
  if (card)
    return (
      <ImplantSheet person={c.label} items={[c]} close={() => show(false)} />
    );
  return (
    <Modal
      title={c ? c.number : "Implant"}
      close={close}
      className="letterDialog"
    >
      {errorBox(error)}
      {!c && !error && <p role="status">Loading…</p>}
      {c && (
        <div className="stack">
          <strong>
            {c.product} · {c.status}
          </strong>
          <p>
            {c.label} · Chart {c.suffix}
          </p>
          <dl className="caseFacts">
            {[
              ["Maker", c.maker],
              ["Model", c.model],
              ["Lot", c.lot],
              ["Serial number", c.serial],
              ["Expiry date", c.expiry && dateText(c.expiry)],
              [
                "Where",
                [c.body, c.side !== "Not applicable" && c.side]
                  .filter(Boolean)
                  .join(", "),
              ],
              ["Put in on", dateText(c.date)],
              ["Surgeon", c.surgeon],
              ["MRI safety", c.mri],
              ["Removed on", c.removed && dateText(c.removed)],
              ["Note", c.note],
            ]
              .filter(([, v]) => v)
              .map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
          </dl>
          {!action && (
            <div className="row">
              {c.status !== "Entered by mistake" && (
                <Button onClick={() => show(true)}>Implant card</Button>
              )}
              {c.actions.map((x) => (
                <Button key={x} onClick={() => choose(x)}>
                  {steps[x]}
                </Button>
              ))}
            </div>
          )}
          {action && (
            <Form
              key={action}
              label={steps[action]}
              submit={async (d) => {
                await post(action, { ...d, id, revision: c.revision });
                choose("");
                changed();
                await load();
              }}
            >
              {action === "correct" && <ImplantFields {...{ c, choices }} />}
              {action === "removed" && (
                <Field
                  name="on"
                  label="Removed on"
                  type="date"
                  min={c.date}
                  max={day()}
                  defaultValue={day()}
                />
              )}
              <Field
                name="reason"
                label={
                  action === "told"
                    ? "What you told them"
                    : action === "correct"
                      ? "Why it is being corrected"
                      : "Reason"
                }
                maxLength={300}
              />
              <Button onClick={() => choose("")}>Back</Button>
            </Form>
          )}
          <details>
            <summary>History</summary>
            {c.events.map((x) => (
              <p key={x.at + x.action}>
                {past[x.action]} · {x.by} · {dateText(x.at)}, {clock(x.at)}
                {x.note && <small>{x.note}</small>}
              </p>
            ))}
          </details>
        </div>
      )}
    </Modal>
  );
}

const Row = ({ x, open }) => (
  <article className="line">
    <div className="grow">
      <strong>
        {x.label} · {x.suffix}
      </strong>
      <p>
        {[x.product, x.maker, x.lot && "Lot " + x.lot, x.serial]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <small>
        {[
          x.number,
          dateText(x.date),
          x.status,
          x.phone && "Phone " + x.phone,
          x.told && "Told on " + dateText(x.told),
        ]
          .filter(Boolean)
          .join(" · ")}
      </small>
    </div>
    <Button aria-label={"Open " + x.number} onClick={() => open(x.id)}>
      Open
    </Button>
  </article>
);

export function ImplantRegister({ facility, home }) {
  const [list, set] = useState(),
    [found, show] = useState(),
    [selected, select] = useState(""),
    [adding, add] = useState(false),
    [error, fail] = useState("");
  const query = useRef();
  const { post } = useCommands(facility, "v2/implants");
  const load = (page = -1) =>
    read("list", { facility, page })
      .then(set)
      .catch((e) => fail(e.message));
  const search = async (page = -1) =>
    show(await read("recall", { facility, page, ...query.current }));
  useEffect(() => {
    load();
  }, []);
  const items = list?.items.filter((x) => x.status !== "Entered by mistake");
  return (
    <>
      <section className="card stack">
        <h2>Find patients after a recall</h2>
        <Form
          label="Find patients"
          submit={async (d) => {
            query.current = d;
            await search();
          }}
        >
          <div className="grid">
            <Field name="maker" label="Maker" maxLength={120} />
            <Field
              name="by"
              label="The recall names"
              options={[
                { value: "lot", label: "A lot number" },
                { value: "serial", label: "A serial number" },
                { value: "model", label: "A model" },
                { value: "product", label: "A product name" },
              ]}
            />
            <Field name="value" label="Number or name" maxLength={120} />
          </div>
        </Form>
        {found && (
          <div className="stack" role="status">
            <strong>
              {found.items.length
                ? "Patients with this implant"
                : "No patient has this implant."}
            </strong>
            {found.items.map((x) => (
              <Row key={x.id} x={x} open={select} />
            ))}
            {!found.items.length && (
              <small>
                Check the spelling of the maker as well. Spaces, hyphens and
                capital letters do not matter.
              </small>
            )}
            <Pages list={found} load={search} />
          </div>
        )}
      </section>
      <section className="card stack">
        <header>
          <h2>Implants</h2>
          {home.staff.role !== "Facility admin" && (
            <Button icon="plus" onClick={() => add(true)}>
              Add an implant
            </Button>
          )}
        </header>
        {errorBox(error)}
        {!list && !error && <p role="status">Loading…</p>}
        {items?.length === 0 && <Empty>No implants recorded yet.</Empty>}
        {items?.map((x) => (
          <Row key={x.id} x={x} open={select} />
        ))}
        {list && <Pages list={list} load={load} />}
      </section>
      {adding && (
        <Modal
          title="Add an implant"
          close={() => add(false)}
          className="letterDialog"
        >
          <Form
            label="Save implant"
            submit={async (d) => {
              await post("add", d);
              add(false);
              await load();
            }}
          >
            <PatientFields {...{ home, facility }} />
            <ImplantFields choices={home.choices} />
            <small>Enter the lot, the serial number or both.</small>
          </Form>
        </Modal>
      )}
      {selected && (
        <Detail
          key={selected}
          id={selected}
          {...{ facility }}
          choices={home.choices}
          close={() => select("")}
          changed={() => {
            load();
            if (query.current) search().catch(() => {});
          }}
        />
      )}
    </>
  );
}
