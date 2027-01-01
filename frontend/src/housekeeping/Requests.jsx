import { useState } from "react";
import { errorBox, Pages } from "../operations/Parts";
import { Button, Check, Empty, Field, Form, Modal } from "../shared/UI";
import { clock, dateText } from "../shared/api";
import { ask } from "./client";
import { minutes } from "./model";
import { Note, Worker } from "./Parts";

function AskForm({ desk, extra, close, save }) {
  const [area, choose] = useState(""),
    [kind, pick] = useState("");
  return (
    <Modal
      title={extra ? "Record extra cleaning" : "Ask for cleaning"}
      close={close}
    >
      <Form
        label={extra ? "Record as done" : "Send request"}
        submit={async (d) => {
          await save(extra ? "extra" : "ask", {
            ...d,
            area,
            place: d.place || "",
            urgent: d.urgent === "on",
          });
          close();
        }}
      >
        <Field
          name="kind"
          label={extra ? "What was done" : "What is needed"}
          options={[{ value: "", label: "Choose" }, ...desk.kinds]}
          value={kind}
          onChange={(e) => pick(e.target.value)}
        />
        <Field
          name="area"
          label="Where"
          optional
          value={area}
          onChange={(e) => choose(e.target.value)}
          options={[
            { value: "", label: "Somewhere else" },
            ...desk.areas.map((a) => ({ value: a.id, label: a.name })),
          ]}
        />
        {!area && (
          <Field
            name="place"
            label="Name the place"
            maxLength={80}
            autoComplete="off"
          />
        )}
        {extra && <Worker workers={desk.workers} />}
        {!extra &&
          (desk.urgent.includes(kind) ? (
            <p>This is sent as urgent, because someone could be hurt.</p>
          ) : (
            <Check name="urgent" required={false}>
              Urgent
            </Check>
          ))}
        <Note
          label={kind === "Other" ? "What is needed" : undefined}
          optional={kind !== "Other"}
        />
        <small>Do not write a patient’s name here.</small>
      </Form>
    </Modal>
  );
}

const words = {
  start: { title: "Start", label: "Start now" },
  finish: { title: "Finish", label: "Mark as done" },
  cancel: { title: "Cancel", label: "Cancel this request" },
};

function Step({ open, desk, close, save }) {
  const { job, step } = open;
  return (
    <Modal title={`${words[step].title} · ${job.place}`} close={close}>
      <Form
        label={words[step].label}
        submit={async (d) => {
          await save(step, {
            id: job.id,
            worker: d.worker || "",
            note: d.note || "",
          });
          close();
        }}
      >
        <p>
          {job.kind}
          {job.note && " · " + job.note}
        </p>
        {(step === "start" || (step === "finish" && !job.worker)) && (
          <Worker
            workers={desk.workers}
            label={step === "start" ? "Who goes" : "Cleaned by"}
          />
        )}
        {step !== "start" && (
          <Note
            label={step === "cancel" ? "Why" : undefined}
            optional={step !== "cancel"}
          />
        )}
      </Form>
    </Modal>
  );
}

export function Requests({ desk, data, save }) {
  const [open, show] = useState(),
    [past, set] = useState(),
    [error, fail] = useState("");
  const work = desk.rights.includes("work");
  const now = Date.now();
  async function history(page = -1) {
    fail("");
    try {
      set(await ask("history", { facility: desk.facility, page }));
    } catch (e) {
      fail(e.message);
    }
  }
  const saveAll = async (...change) => {
    await save(...change);
    if (past) await history(past.page);
  };
  const close = () => show();
  return (
    <>
      <section className="card stack">
        <header>
          <h2>Open requests</h2>
          <span className="chips">
            {work && (
              <Button onClick={() => show({ extra: true })}>
                Record extra cleaning
              </Button>
            )}
            <Button
              primary
              disabled={!desk.enabled}
              onClick={() => show({ ask: true })}
            >
              Ask for cleaning
            </Button>
          </span>
        </header>
        {!data.jobs.length && <Empty>Nothing is waiting.</Empty>}
        {data.jobs.map((j) => {
          const late = Date.parse(j.due) < now;
          return (
            <article
              className={"task" + (j.urgent ? " urgentJob" : "")}
              key={j.id}
            >
              <div>
                <b>
                  {j.place} · {j.kind}
                </b>
                <small className={late ? "danger" : "status"}>
                  {[
                    j.urgent && "Urgent",
                    j.status === "Started" && "Started by " + j.worker,
                    (late ? "Should have been done by " : "Do by ") +
                      clock(j.due),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
                <small>
                  {[j.note, `${j.by}, ${clock(j.at)}`, j.number]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </div>
              <span className="chips">
                {work && j.status === "Open" && (
                  <Button
                    aria-label={`Start ${j.place}`}
                    onClick={() => show({ job: j, step: "start" })}
                  >
                    Start
                  </Button>
                )}
                {work && (
                  <Button
                    primary
                    aria-label={`${j.place} is done`}
                    onClick={() => show({ job: j, step: "finish" })}
                  >
                    Done
                  </Button>
                )}
                {(work || j.mine) && (
                  <Button
                    aria-label={`Cancel ${j.place}`}
                    onClick={() => show({ job: j, step: "cancel" })}
                  >
                    Cancel
                  </Button>
                )}
              </span>
            </article>
          );
        })}
      </section>
      <section className="card stack">
        <h2>Earlier requests</h2>
        {errorBox(error)}
        {!past && <Button onClick={() => history()}>Show all requests</Button>}
        {past?.items.length === 0 && <Empty>No requests yet.</Empty>}
        {past?.items.map((j) => (
          <article className="task" key={j.id}>
            <div>
              <b>
                {j.place} · {j.kind}
              </b>
              <small className="status">
                {[
                  j.status,
                  j.extra && "Not asked for",
                  j.minutes !== undefined && "Took " + minutes(j.minutes),
                  j.worker,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
              <small>
                {[dateText(j.at), clock(j.at), j.by, j.note, j.result, j.number]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </div>
          </article>
        ))}
        <Pages list={past} load={history} />
      </section>
      {(open?.ask || open?.extra) && (
        <AskForm extra={open.extra} {...{ desk, close }} save={saveAll} />
      )}
      {open?.step && <Step {...{ open, desk, close }} save={saveAll} />}
    </>
  );
}
