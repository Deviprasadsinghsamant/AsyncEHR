import { takeTarget } from "../actions/target";
import { StaffShell } from "../shared/ClinicShell";
import { useState, useEffect } from "react";
import { api, uuid, demographics } from "../shared/api";
import { Button, Empty, Field, Check, Form } from "../shared/UI";
import { Observations } from "../clinical/Observations";

function Measurements({ item, back, refresh, clinician }) {
  const [prior, edit] = useState(null),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const [notice, notify] = useState("");
  const path = "v2/intakes/" + item.ticket;
  const [detail, change] = useState({});
  async function submit(d, form, element) {
    const action = d.action;
    const values = [];
    for (const code of Object.keys(item.units)) {
      if (prior && code !== prior.code) continue;
      const value = d[code];
      const skipped = d["skip-" + code]?.trim() || "";
      if (!value && !skipped) continue;
      values.push({
        code,
        value: value ? Number(value) : null,
        skipped,
        unit: d["unit-" + code],
        flag: form.has("flag-" + code),
        observed: d.observed ? d.observed + ":00+05:30" : undefined,
        site: d.site,
        method: d.method,
        ...(prior ? { supersedes: prior.id, correction: d.correction } : {}),
      });
    }
    if ((action === "record" || prior) && !values.length)
      throw Error("Enter a measurement or a reason for skipping it.");
    lock(true);
    try {
      await api(path + "/observations", {
        action,
        request_id: uuid(),
        data: {
          values,
          patient: item.patient,
          revision: item.revision,
          ticketRevision: item.ticketRevision,
        },
      });
      edit(null);
      change({});
      element.reset();
      if (action === "ready") {
        back();
        return;
      }
      await refresh();
      notify(
        action === "escalate" || values.some((v) => v.flag)
          ? "Escalation recorded. Alert the clinician in person now."
          : "Recorded. You can add another measurement.",
      );
    } finally {
      lock(false);
    }
  }
  async function escalate(action = "escalate") {
    lock(true);
    fail("");
    try {
      await api(path + "/observations", {
        request_id: uuid(),
        action,
        data: {
          patient: item.patient,
          revision: item.revision,
          ticketRevision: item.ticketRevision,
        },
      });
      await refresh();
      notify(
        action === "acknowledge"
          ? "Escalation acknowledged."
          : "Escalated. Alert the clinician in person now.",
      );
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  return (
    <div className="stack">
      <section className="card stack">
        <header>
          <div>
            <small>
              {item.token} · {item.status}
            </small>
            <h2>{item.header.name}</h2>
          </div>
          <Button onClick={back}>Worklist</Button>
        </header>
        <small>
          {demographics(item.header)} · Chart{" "}
          {item.patient.slice(-8).toUpperCase()} · Phone ending{" "}
          {item.header.mobileEnding}
        </small>
        <small>
          Confirm two identifiers with the patient before recording. {item.duty}
        </small>
        <Button disabled={busy} onClick={() => escalate()}>
          Escalate now
        </Button>
        {item.escalation && (
          <p className="notice">
            Escalation awaiting clinician review. Contact the clinician
            directly.
          </p>
        )}
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {notice && (
          <div className="notice" role="status">
            {notice}
          </div>
        )}
      </section>
      <Form
        key={prior?.id || "new"}
        className="card stack"
        label={prior ? "Save correction" : "Save observations"}
        submit={submit}
      >
        <h2>{prior ? "Correct " + prior.code : "Record vitals"}</h2>
        {prior && (
          <>
            <Field
              label="Reason for correction"
              name="correction"
              maxLength={300}
            />
            <Button onClick={() => edit(null)}>Cancel correction</Button>
          </>
        )}
        <div className="vitalGrid">
          {Object.entries(item.units)
            .filter(([code]) => !prior || prior.code === code)
            .map(([code, units]) => (
              <div className="vital" key={code}>
                <Field
                  label={code}
                  name={code}
                  optional
                  type="number"
                  inputMode="decimal"
                  step="any"
                  placeholder="—"
                />
                <Field
                  name={"unit-" + code}
                  label="Unit"
                  options={units}
                  defaultValue={prior?.unit || units[0]}
                />
                <Check name={"flag-" + code} required={false}>
                  Flag
                </Check>
                <button
                  className="textAction"
                  type="button"
                  onClick={() => change({ ...detail, [code]: !detail[code] })}
                >
                  {detail[code] ? "Cancel skip" : "Skip"}
                </button>
                {detail[code] && (
                  <Field
                    name={"skip-" + code}
                    label="Reason skipped"
                    maxLength={300}
                  />
                )}
              </div>
            ))}
        </div>
        <details>
          <summary>Time, site & method</summary>
          <div className="stack">
            <Field
              name="observed"
              label="Measured at · IST (defaults to now)"
              type="datetime-local"
              optional
            />
            <Field
              name="method"
              label="Method or device"
              optional
              maxLength={80}
            />
            <Field name="site" label="Site or side" optional maxLength={80} />
          </div>
        </details>
        <input type="hidden" name="action" defaultValue="record" />
        {!prior && item.status === "Intake" && (
          <Button
            primary
            disabled={busy}
            onClick={(e) => {
              const el = e.target.closest("form");
              el.elements.namedItem("action").value = "ready";
              el.requestSubmit();
              el.elements.namedItem("action").value = "record";
            }}
          >
            Save &amp; ready for doctor
          </Button>
        )}
      </Form>
      <section className="card stack">
        <h2>Observation history</h2>
        {clinician && (!!item.pending?.length || item.escalation) && (
          <Button disabled={busy} onClick={() => escalate("acknowledge")}>
            Acknowledge escalation
          </Button>
        )}
        <Observations
          values={item.values}
          pending={item.pending}
          correct={(v) => {
            edit(v);
            change({});
            window.scrollTo(0, 0);
          }}
        />
      </section>
    </div>
  );
}

export function Nursing() {
  const [board, set] = useState(),
    [item, view] = useState(),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  async function load(lane = "", id = "") {
    lock(true);
    fail("");
    try {
      if (id) view(await api("v2/intakes/" + id));
      else {
        view(null);
        set(await api("v2/intakes?lane=" + lane));
      }
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    const target = takeTarget();
    load(target.context).then(() => {
      if (target.kind === "intake") load(target.context, target.id);
    });
  }, []);
  return (
    <StaffShell workspace="Nursing intake" data={board}>
      <main className="nursePage stack">
        <div className="pageHeading">
          <div>
            <h1>Nursing intake</h1>
          </div>
          {!item && (
            <Button
              disabled={busy}
              onClick={() => load(board?.lane)}
              icon="refresh"
            >
              Refresh
            </Button>
          )}
        </div>
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {item ? (
          <Measurements
            clinician={board.staff.role !== "Nurse"}
            key={item.ticket}
            item={item}
            back={() => load(board.lane)}
            refresh={() => load("", item.ticket)}
          />
        ) : (
          board && (
            <section className="card stack">
              {!board.lanes.length ? (
                <Empty>
                  No active coverage. Contact your facility administrator.
                </Empty>
              ) : (
                <>
                  {board.lanes.length === 1 &&
                  board.lanes[0].id === board.lane ? (
                    <div className="stack assignedQueue">
                      <small>Assigned queue</small>
                      <strong>{board.lanes[0].label}</strong>
                    </div>
                  ) : (
                    <div className="stack assignedQueue">
                      <Field
                        label="Assigned queue"
                        name="lane"
                        options={board.lanes.map((x) => ({
                          value: x.id,
                          label: x.label,
                        }))}
                        value={board.lane}
                        onChange={(e) => load(e.target.value)}
                      />
                      <small className="laneContext">
                        {board.lanes
                          .find((x) => x.id === board.lane)
                          ?.label.split(" · ")
                          .slice(1)
                          .join(" · ")}
                      </small>
                    </div>
                  )}
                  {!board.tickets.length && (
                    <Empty>No current patients in this queue.</Empty>
                  )}
                  {[...board.tickets]
                    .sort(
                      (a, b) =>
                        Number(!!b.urgent) - Number(!!a.urgent) ||
                        Number(b.status === "Intake") -
                          Number(a.status === "Intake"),
                    )
                    .map((t) => (
                      <article className="line" key={t.id}>
                        <span className="token">{t.token}</span>
                        <div className="grow">
                          <strong>{t.name}</strong>
                          <small>
                            {t.status}{" "}
                            {t.urgent && !t.acknowledged ? " · Urgent" : ""}
                          </small>
                        </div>
                        <Button
                          disabled={busy}
                          primary={t.status === "Intake"}
                          onClick={() => load("", t.id)}
                        >
                          Vitals
                        </Button>
                      </article>
                    ))}
                </>
              )}
            </section>
          )
        )}
      </main>
    </StaffShell>
  );
}
