import { useEffect, useState } from "react";
import { errorBox, Pages } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { ask } from "./client";
import { pieces } from "./model";
import { Note, Table } from "./Parts";

/** One number for each linen type. `have` shows what is there now. */
function Counts({ group, legend, items, have, max, fill }) {
  const shown = items.filter((x) => !max || max[x.id]);
  if (!shown.length) return <p>{legend}: nothing here.</p>;
  return (
    <fieldset className="pieceGrid">
      <legend>{legend}</legend>
      {shown.map((x) => (
        <Field
          key={x.id}
          name={`${group}:${x.id}`}
          type="number"
          inputMode="numeric"
          min={0}
          max={max ? max[x.id] : 5000}
          optional
          label={have ? `${x.name} · ${have[x.id] || 0} now` : x.name}
          defaultValue={fill ? fill[x.id] || "" : ""}
        />
      ))}
    </fieldset>
  );
}

const shelf = (items, key) =>
  Object.fromEntries(items.map((x) => [x.id, x[key]]).filter(([, n]) => n));

function Round({ data, save, close }) {
  const places = data.places.filter((p) => p.active);
  const [key, choose] = useState(places[0]?.id);
  const place = places.find((p) => p.id === key);
  return (
    <Modal title="Linen round" close={close} className="wideDialog">
      <Form
        key={key}
        label="Save linen round"
        submit={async (d, form) => {
          await save("linen-round", {
            place: key,
            clean: pieces(form, "clean"),
            used: pieces(form, "used"),
            soiled: pieces(form, "soiled"),
            note: d.note,
          });
          close();
        }}
      >
        <Field
          name="place"
          label="Place"
          value={key}
          onChange={(e) => choose(e.target.value)}
          options={places.map((p) => ({ value: p.id, label: p.name }))}
        />
        <p>
          Usual amount:{" "}
          {data.items
            .filter((x) => place.par[x.id])
            .map((x) => `${place.par[x.id]} × ${x.name}`)
            .join(", ") || "not set"}
          .
        </p>
        <Counts
          group="used"
          legend="Used linen collected"
          items={data.items}
          have={place.held}
          max={place.held}
        />
        <Counts
          group="soiled"
          legend="Soiled linen collected, in its own bag"
          items={data.items}
          have={place.held}
          max={place.held}
        />
        <Counts
          group="clean"
          legend="Clean linen given, from the store"
          items={data.items}
          have={shelf(data.items, "store")}
          max={shelf(data.items, "store")}
        />
        <small>
          Soiled means blood, body fluids or linen from an infected patient. Do
          not count or rinse it near patients.
        </small>
        <Note />
      </Form>
    </Modal>
  );
}

function Send({ data, save, close }) {
  const [bag, choose] = useState("Used"),
    [key, pick] = useState(data.laundries[0].id);
  const where = data.laundries.find((x) => x.id === key);
  const inBag = shelf(data.items, bag.toLowerCase());
  return (
    <Modal title="Send to the laundry" close={close} className="wideDialog">
      <Form
        label="Send"
        submit={async (d, form) => {
          await save("linen-send", {
            bag,
            laundry: key,
            due: d.due,
            treated: d.treated === "on",
            pieces: pieces(form, "send"),
          });
          close();
        }}
      >
        <div className="grid">
          <Field
            name="bag"
            label="Linen"
            options={["Used", "Soiled"]}
            value={bag}
            onChange={(e) => choose(e.target.value)}
          />
          <Field
            name="laundry"
            label="Laundry"
            value={key}
            onChange={(e) => pick(e.target.value)}
            options={data.laundries.map((x) => ({
              value: x.id,
              label: x.name,
            }))}
          />
          <Field
            name="due"
            type="date"
            label="Expected back"
            defaultValue={data.suggested}
          />
        </div>
        <Counts
          key={bag}
          group="send"
          legend="Pieces to send"
          items={data.items}
          max={inBag}
          fill={inBag}
        />
        {bag === "Soiled" && where.outside && (
          <Check name="treated">
            This linen was disinfected here before it leaves
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function Receive({ batch, data, save, close }) {
  return (
    <Modal title={`Load ${batch.number}`} close={close} className="wideDialog">
      <Form
        label="Save what came back"
        submit={async (_, form) => {
          await save("linen-receive", {
            id: batch.id,
            good: pieces(form, "good"),
            torn: pieces(form, "torn"),
          });
          close();
        }}
      >
        <Counts
          group="good"
          legend="Clean and whole"
          items={data.items}
          have={batch.left}
          max={batch.left}
        />
        <Counts
          group="torn"
          legend="Torn or stained"
          items={data.items}
          max={batch.left}
        />
        <small>
          If pieces are missing, save what came. The rest stays open.
        </small>
      </Form>
    </Modal>
  );
}

function Lost({ batch, save, close }) {
  return (
    <Modal title={`Close load ${batch.number}`} close={close}>
      <Form
        label="Record as not returned"
        submit={async (d) => {
          await save("linen-lost", { id: batch.id, note: d.note });
          close();
        }}
      >
        <p>
          The missing pieces are taken off your linen total and shown in the
          monthly report.
        </p>
        <Note label="What the laundry said" optional={false} />
      </Form>
    </Modal>
  );
}

const moves = {
  "linen-buy": { title: "Add new linen", note: "Bill number or source" },
  "linen-mend": { title: "Repaired linen", group: "torn" },
  "linen-discard": { title: "Discard linen", note: "Why" },
  "linen-count": { title: "Count linen" },
};

function Move({ action, data, save, close }) {
  const m = moves[action];
  const spots = [
    { value: "store", label: "Store" },
    ...(action === "linen-discard"
      ? [{ value: "torn", label: "Torn pile" }]
      : [
          { value: "Used", label: "Used linen bag" },
          { value: "Soiled", label: "Soiled linen bag" },
          ...data.places
            .filter((p) => p.active)
            .map((p) => ({ value: p.id, label: p.name })),
        ]),
  ];
  const pick = action === "linen-count" || action === "linen-discard";
  const [where, choose] = useState("store");
  const place = data.places.find((p) => p.id === where);
  const have = place?.held || shelf(data.items, m.group || where.toLowerCase());
  const counting = action === "linen-count";
  return (
    <Modal title={m.title} close={close} className="wideDialog">
      <Form
        submit={async (d, form) => {
          await save(action, {
            where,
            pieces: pieces(form, "move", counting),
            note: d.note,
          });
          close();
        }}
      >
        {pick && (
          <Field
            name="where"
            label="Where"
            options={spots}
            value={where}
            onChange={(e) => choose(e.target.value)}
          />
        )}
        <Counts
          key={where}
          group="move"
          legend={counting ? "Pieces you counted" : "Pieces"}
          items={data.items.filter((x) => x.active)}
          have={action === "linen-buy" ? undefined : have}
          max={counting || action === "linen-buy" ? undefined : have}
        />
        {counting && (
          <small>Leave a box empty if you did not count that type.</small>
        )}
        <Note
          label={m.note || (counting ? "Reason for a difference" : undefined)}
          optional={!m.note}
        />
      </Form>
    </Modal>
  );
}

function Setup({ open, data, save, close }) {
  const { kind, row } = open;
  const place = kind === "place";
  return (
    <Modal
      title={
        (row ? "Change " : "Add ") + (place ? "linen place" : "linen type")
      }
      close={close}
      className="wideDialog"
    >
      <Form
        submit={async (d, form) => {
          await save(place ? "linen-place" : "linen-item", {
            id: row?.id,
            name: d.name,
            par: place ? pieces(form, "par") : undefined,
            retire: d.retire === "on",
          });
          close();
        }}
      >
        <Field
          name="name"
          label="Name"
          maxLength={60}
          defaultValue={row?.name}
          placeholder={place ? "East ward" : "Bed sheet"}
        />
        {place && (
          <Counts
            group="par"
            legend="Usual amount in use here"
            items={data.items.filter((x) => x.active)}
            fill={row?.par}
          />
        )}
        {row && (
          <Check name="retire" required={false} defaultChecked={!row.active}>
            No longer used
          </Check>
        )}
      </Form>
    </Modal>
  );
}

function Register({ facility, version }) {
  const [list, set] = useState(),
    [error, fail] = useState("");
  async function load(page = -1) {
    fail("");
    try {
      set(await ask("linen-history", { facility, page }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    if (list) load();
  }, [version]);
  return (
    <section className="card stack">
      <h2>Linen register</h2>
      {errorBox(error)}
      {!list && <Button onClick={() => load()}>Show the register</Button>}
      {list?.items.length === 0 && <Empty>Nothing recorded yet.</Empty>}
      {list?.items.map((x) => (
        <article className="task" key={x.id}>
          <div>
            <b>
              {x.what} · {x.where}
            </b>
            {x.parts.map((p) => (
              <small key={p.title}>
                {p.title}:{" "}
                {p.pieces.map((n) => `${n.count} × ${n.name}`).join(", ")}
              </small>
            ))}
            <small>
              {[dateText(x.at), clock(x.at), x.by, x.note]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </div>
        </article>
      ))}
      <Pages list={list} load={load} />
    </section>
  );
}

export function Linen({ desk, post }) {
  const { facility } = desk;
  const [data, set] = useState(),
    [open, show] = useState(),
    [version, bump] = useState(0),
    [error, fail] = useState("");
  const lead = desk.rights.includes("lead"),
    manage = desk.rights.includes("manage");
  const load = async () => set(await ask("linen", { facility }));
  useEffect(() => {
    load().catch((e) => fail(e.message));
  }, []);
  if (!data) return errorBox(error) || <p role="status">Loading…</p>;
  const save = async (...change) => {
    await post(...change);
    await load();
    bump(version + 1);
  };
  const close = () => show();
  const shared = { data, save, close };
  const active = data.items.filter((x) => x.active);
  const bags = data.items.reduce((n, x) => n + x.used + x.soiled, 0);
  const torn = data.items.reduce((n, x) => n + x.torn, 0);
  const low = active.filter((x) => x.sets !== null && x.sets < data.enough);
  const act = (kind, text, allowed = true) =>
    allowed && <Button onClick={() => show({ kind })}>{text}</Button>;
  return (
    <>
      {errorBox(error)}
      {!active.length && (
        <Empty>
          {lead
            ? "Add your linen types, the places that use them, and your first stock."
            : "A supervisor must add the linen types first."}
        </Empty>
      )}
      {active.length > 0 && (
        <section className="card stack">
          <header>
            <h2>Linen now</h2>
            <span className="chips">
              {data.places.some((p) => p.active) && (
                <Button primary onClick={() => show({ kind: "round" })}>
                  Linen round
                </Button>
              )}
              {act(
                "send",
                "Send to the laundry",
                bags > 0 && data.laundries.length > 0,
              )}
            </span>
          </header>
          {bags > 0 && !data.laundries.length && (
            <p>
              {manage
                ? "Add a laundry in Settings before you send linen."
                : "A facility manager must add a laundry in Settings."}
            </p>
          )}
          <Table
            caption="Pieces of each type"
            head={[
              "Type",
              "Store",
              "In use",
              "Used",
              "Soiled",
              "Laundry",
              "Torn",
              "Total",
              "Sets",
            ]}
            rows={active.map((x) => [
              x.name,
              x.store,
              x.places,
              x.used,
              x.soiled,
              x.laundry,
              x.torn,
              <b>{x.total}</b>,
              x.sets ?? "–",
            ])}
          />
          <small>
            Sets is the total divided by the usual amount in use. The health
            ministry’s Kayakalp guidelines ask for at least {data.enough}.
          </small>
          {low.length > 0 && (
            <p className="notice">
              Fewer than {data.enough} sets: {low.map((x) => x.name).join(", ")}
            </p>
          )}
          <div className="chips">
            {act("linen-buy", "Add new linen", lead)}
            {act("linen-count", "Count linen", lead)}
            {act("linen-mend", "Repaired linen", torn > 0)}
            {act("linen-discard", "Discard linen", lead)}
          </div>
        </section>
      )}
      {data.batches.length > 0 && (
        <section className="card stack">
          <h2>At the laundry</h2>
          {data.batches.map((b) => (
            <article className="task" key={b.id}>
              <div>
                <b>
                  {b.number} · {b.laundry}
                </b>
                <small className={b.overdue ? "danger" : "status"}>
                  {b.bag} linen · {b.overdue ? "was due " : "due "}
                  {dateText(b.due)}
                </small>
                <small>
                  Still there:{" "}
                  {data.items
                    .filter((x) => b.left[x.id])
                    .map((x) => `${b.left[x.id]} × ${x.name}`)
                    .join(", ")}
                </small>
              </div>
              <span className="chips">
                <Button
                  aria-label={`Receive load ${b.number}`}
                  onClick={() => show({ kind: "receive", batch: b })}
                >
                  Receive
                </Button>
                {lead && (
                  <Button
                    aria-label={`Load ${b.number} was not returned in full`}
                    onClick={() => show({ kind: "lost", batch: b })}
                  >
                    Not returned
                  </Button>
                )}
              </span>
            </article>
          ))}
        </section>
      )}
      {lead && (
        <section className="card stack">
          <header>
            <h2>Types and places</h2>
            <span className="chips">
              {act("item", "Add a type")}
              {act("place", "Add a place", active.length > 0)}
            </span>
          </header>
          {[
            ["item", data.items],
            ["place", data.places],
          ].map(([kind, rows]) => (
            <div className="chips" key={kind}>
              {rows.map((x) => (
                <Button
                  key={x.id}
                  aria-label={`Change ${x.name}`}
                  onClick={() => show({ kind, row: x })}
                >
                  {x.name}
                  {!x.active && " · not used"}
                </Button>
              ))}
            </div>
          ))}
        </section>
      )}
      <Register {...{ facility, version }} />
      {open?.kind === "round" && <Round {...shared} />}
      {open?.kind === "send" && <Send {...shared} />}
      {open?.kind === "receive" && <Receive batch={open.batch} {...shared} />}
      {open?.kind === "lost" && <Lost batch={open.batch} {...shared} />}
      {moves[open?.kind] && <Move action={open.kind} {...shared} />}
      {["item", "place"].includes(open?.kind) && (
        <Setup open={open} {...shared} />
      )}
    </>
  );
}
