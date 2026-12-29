import { GeneralVisit } from "../clinical/GeneralVisit";
import { useEffect, useState } from "react";
import { api, uuid, clock } from "../shared/api";
import { Form, Field, Modal } from "../shared/UI";

export function EncounterNote({ uid, close, cache, unsaved }) {
  const [note, set] = useState(null),
    [error, fail] = useState(""),
    [dirty, mark] = useState(false),
    [busy, lock] = useState(false);
  const path = "v2/encounters/" + uid;
  useEffect(() => {
    let live = true;
    api(path)
      .then((row) => {
        if (live) set(row);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [path]);
  async function save(data) {
    lock(true);
    try {
      const response = await api(path, {
        revision: note.revision,
        request_id: uuid(),
        data,
      });
      set((old) => ({ ...old, ...response }));
      mark(false);
    } finally {
      lock(false);
    }
  }
  if (
    ["general", "generic"].includes(note?.chart?.form?.kind) &&
    note.staff.role === "Doctor"
  )
    return (
      <main className="nursePage stack">
        <GeneralVisit dirty={unsaved} note={note} cache={cache} close={close} />
      </main>
    );
  return (
    <Modal
      title={note ? note.token + " · " + note.name : "Visit note"}
      close={() => {
        if (!busy && (!dirty || confirm("Discard unsaved edits?"))) close();
      }}
    >
      {error ? (
        <div role="alert" className="error">
          {error}
        </div>
      ) : !note ? (
        <p>Opening encounter…</p>
      ) : (
        <Form
          submit={save}
          onChange={() => mark(true)}
          label="Save private draft"
        >
          <div>
            <strong>
              {note.serviceName} · {note.roomName}
            </strong>
            <small>
              {note.day} · {note.status}
            </small>
          </div>
          <small>
            Private draft only. Signing, orders and patient release are
            unavailable for this service.
          </small>
          {Object.entries({
            complaint: "Chief complaint",
            history: "History",
            exam: "Examination",
            assessment: "Assessment",
            plan: "Plan & follow-up",
          }).map(([name, label]) => (
            <Field
              key={name}
              name={name}
              label={label}
              multi
              rows={2}
              optional={name !== "complaint"}
              readOnly={busy}
              defaultValue={note.draft?.[name] || ""}
              maxLength={3000}
            />
          ))}
          <small role="status">
            {dirty
              ? "Unsaved edits"
              : note.revision
                ? "Saved at " + clock(note.updated)
                : "New draft"}
          </small>
        </Form>
      )}
    </Modal>
  );
}
