import { useEffect, useState } from "react";
import { Button, Form, Field } from "../shared/UI";
import { reg, useWrite, SlipFields, Finder, description } from "./shared";
import { uuid } from "../shared/api";

function Register({ clinic, prefix }) {
  return (
    <div className="regPaper">
      <h2>{clinic} · Registration during downtime</h2>
      <p>
        Secure this sheet. Record the original arrival in IST. Confirm the chart
        code during recovery. Have a second person check each row.
      </p>
      <table>
        <thead>
          <tr>
            {[
              "Reference",
              "Date / time",
              "Name & mobile",
              "Chart (last 6)",
              "Service / status",
              "Entered by",
              "Verified by",
            ].map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: 12 }, (_, i) => (
            <tr key={i}>
              <td>
                {prefix}-{String(i + 1).padStart(2, "0")}
              </td>
              {Array.from({ length: 6 }, (_, j) => (
                <td key={j} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Lead ____________________ Restored at ____________________ Outstanding
        slips __________
      </p>
    </div>
  );
}
export function Downtime({ home }) {
  const [prefix, number] = useState(""),
    [rows, set] = useState(),
    [error, fail] = useState(""),
    [person, pick] = useState(),
    [edit, correct] = useState(),
    [message, say] = useState("");
  const write = useWrite();
  async function reload() {
    fail("");
    try {
      set((await reg("outages")).rows);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    reload();
  }, []);
  useEffect(() => {
    if (prefix) window.print();
  }, [prefix]);
  async function record(d) {
    if (!person) throw Error("Select the chart first.");
    const done = await write("record", {
      reference: d.reference,
      time: d.timeOriginal,
      note: d.note,
      patient: person.id,
    });
    pick(null);
    correct(null);
    say(done.reference + " saved for independent verification.");
    await reload();
  }
  return (
    <div className="stack">
      <section className="card regRow">
        <div>
          <h2>Downtime register</h2>
          <small>
            Print numbered sheets in advance. Keep paper records locked away.
          </small>
        </div>
        <Button onClick={() => number(uuid().slice(0, 8).toUpperCase())}>
          Print 12 new slips
        </Button>
      </section>
      {prefix && <Register clinic={home.clinic} prefix={prefix} />}
      {message && (
        <div className="notice" role="status">
          {message}
        </div>
      )}
      <div className="regColumns">
        <section className="card stack">
          <h2>
            {edit ? "Correct " + edit.reference : "Record a past arrival"}
          </h2>
          <small>
            For someone still waiting, use Walk-in and enter their paper
            reference there. This register does not create a bill, order or
            additional visit.
          </small>
          {person ? (
            <Form
              key={edit?.reference || person.id}
              submit={record}
              label="Submit for verification"
            >
              <strong>{description(person)}</strong>
              <SlipFields row={edit} />
              <Field
                name="note"
                label="Service and outcome · no clinical details"
                maxLength={180}
                defaultValue={edit?.note}
              />
              {edit && !edit.ticket && (
                <Button onClick={() => pick(null)}>Change patient</Button>
              )}
              <Button
                onClick={() => {
                  pick(null);
                  correct(null);
                }}
              >
                Cancel
              </Button>
            </Form>
          ) : (
            <Finder
              select={(p) => {
                if (!p.duplicateOf) pick(p);
                else fail("Select the preferred chart.");
              }}
            />
          )}
        </section>
        <section className="card stack">
          <div className="regRow">
            <h2>To reconcile {rows && "· " + rows.length}</h2>
            <Button onClick={reload}>Refresh</Button>
          </div>
          {error && <div role="alert">{error}</div>}
          {rows?.length === 0 && <p>No outstanding slips.</p>}
          {rows?.map((r) => (
            <details className="regLine" key={r.reference + r.revision}>
              <summary>
                {r.reference} · {r.name} · {r.state}
              </summary>
              <div className="stack">
                <small>
                  {r.time.slice(0, 16).replace("T", " ")} IST · {r.operator} ·{" "}
                  {r.ticket ? "Walk-in" : "Past arrival"}
                </small>
                <p>{r.note}</p>
                {r.reason && <small>Returned · {r.reason}</small>}
                {r.by === home.staff.id ? (
                  <>
                    <strong>
                      Write chart code {r.patient.slice(-6).toUpperCase()} on
                      the slip
                    </strong>
                    {r.state === "Returned" ? (
                      <Button
                        onClick={() => {
                          correct(r);
                          pick({ id: r.patient, name: r.name });
                          window.scrollTo(0, 0);
                        }}
                      >
                        Correct entry
                      </Button>
                    ) : (
                      <small>Waiting for another operator.</small>
                    )}
                  </>
                ) : (
                  r.state === "Pending" && (
                    <Form
                      label="Record review"
                      submit={async (d) => {
                        await write("review-slip", {
                          reference: r.reference,
                          revision: r.revision,
                          ...d,
                        });
                        say(r.reference + " · " + d.state);
                        await reload();
                      }}
                    >
                      <Field
                        label="Chart code on paper · last 6"
                        name="identity"
                        minLength={6}
                        maxLength={6}
                      />
                      <Field
                        label="Decision"
                        name="state"
                        options={[
                          { value: "", label: "Select…" },
                          "Verified",
                          "Returned",
                        ]}
                      />
                      <Field
                        label="Check performed or reason for return"
                        name="reason"
                        maxLength={180}
                      />
                    </Form>
                  )
                )}
              </div>
            </details>
          ))}
        </section>
      </div>
    </div>
  );
}
