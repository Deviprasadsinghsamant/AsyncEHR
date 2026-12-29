import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { money, dateText, clock } from "../shared/api";
import { query, notes } from "./Forms";
export const stamp = (t) => dateText(t) + " · " + clock(t);
export function Facts({ data, names = {} }) {
  return (
    <dl className="wardFacts">
      {Object.entries(data || {})
        .filter(([, v]) => v != null && v !== "")
        .map(([k, v]) => (
          <div key={k}>
            <dt>
              {Object.hasOwn(notes, k)
                ? notes[k]
                : k.replace(/([A-Z])/g, " $1")}
            </dt>
            <dd>
              {typeof v === "object" ? (
                <Facts data={v} names={names} />
              ) : Object.hasOwn(names, v) ? (
                names[v]
              ) : (
                String(v)
              )}
            </dd>
          </div>
        ))}
    </dl>
  );
}
export function Pages({ load, page, last }) {
  return (
    <div className="row">
      <Button disabled={!page} onClick={() => load(page - 1)}>
        Older
      </Button>
      <small>
        {page + 1} / {last + 1}
      </small>
      <Button disabled={page === last} onClick={() => load(page + 1)}>
        Newer
      </Button>
    </div>
  );
}
function Windows({ rows }) {
  return rows.map((x) => (
    <small key={x.start}>
      {stamp(x.start)} – {stamp(x.end)} · {money(x.price)}/h · {money(x.amount)}
    </small>
  ));
}
function Interval({ movement: m, r, ward }) {
  const [rows, set] = useState(null);
  return (
    <div className="stack">
      <b>
        {m.wardName} · Bed {m.bedName} {m.end && " · " + money(m.amount)}
      </b>
      <small>
        {stamp(m.start)} – {m.end ? stamp(m.end) : "Present"}
      </small>
      {!m.end ? (
        <Windows rows={r.preview.windows} />
      ) : rows ? (
        <Windows rows={rows} />
      ) : (
        <Form
          label="View rate breakdown"
          submit={async () =>
            set(
              (await query("interval", { id: r.id, ward, movement: m.id }))
                .windows,
            )
          }
        />
      )}
    </div>
  );
}
export function Ledger({ r, ward, save }) {
  const [events, set] = useState(),
    [error, fail] = useState("");
  async function load(page = -1) {
    try {
      fail("");
      set(await query("events", { ward, id: r.id, page }));
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <>
      {r.preview?.issues.map((issue) => (
        <p role="alert" className="error" key={issue}>
          {issue}
        </p>
      ))}
      {r.preview && r.stay && (
        <details className="wardBox">
          <summary>Occupancy estimate · {money(r.preview.amount)}</summary>
          <div className="stack">
            <small>Hourly estimate · sent to Billing at actual departure</small>
            {r.movements.map((m) => (
              <Interval key={m.id} movement={m} r={r} ward={ward} />
            ))}
          </div>
        </details>
      )}
      {r.lastCorrection && (
        <div className="wardBox">
          <b>Latest approved correction · event {r.lastCorrection.revision}</b>
          <p>{r.lastCorrection.correction}</p>
        </div>
      )}
      {r.correction && (
        <div className="wardBox">
          <b>Correction awaiting review</b>
          <Facts data={r.correction} names={r.teamNames} />
        </div>
      )}
      {!events ? (
        <Button onClick={() => load()}>View event history</Button>
      ) : (
        <div className="stack">
          <Pages {...events} load={load} />
          {events.items.map((x) => (
            <details className="wardBox" key={x.id}>
              <summary>
                #{x.revision} · {x.action.replaceAll("-", " ")} · {x.by}
              </summary>
              <p>{stamp(x.at)}</p>
              <Facts data={x.details} names={r.teamNames} />
              {ward === r.ward && !r.correction && (
                <details>
                  <summary>Propose correction</summary>
                  <Form
                    label="Send for review"
                    submit={(d) => save("correct", { ...d, event: x.id })}
                  >
                    <p>
                      Corrections annotate history. Use the ward controls for
                      physical bed changes.
                    </p>
                    <Field name="reason" label="Reason" maxLength={500} />
                    <Field
                      multi
                      name="correction"
                      label="Corrected information"
                      maxLength={1000}
                    />
                  </Form>
                </details>
              )}
            </details>
          ))}
        </div>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  );
}
