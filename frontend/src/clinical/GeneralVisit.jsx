import { useEffect, useRef, useState } from "react";
import { Visit } from "./Visit";
import { Document } from "./Document";
import { suppliedNotice } from "./PrescriptionSheet";
import { api, uuid } from "../shared/api";
import { Button, Field, Form } from "../shared/UI";
import { RecordHistory } from "./RecordHistory";
import { KIND } from "./PrivateNotes";
import { Access } from "../portal/Patient";

export function GeneralVisit({ note, close, cache, dirty }) {
  useEffect(() => {
    const guard = (e) => {
      if (dirty.current) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, []);
  const [p, set] = useState(note.chart),
    [catalog, reference] = useState(null),
    [doc, show] = useState(null),
    [error, fail] = useState(""),
    [correct, amend] = useState(false);
  const pending = useRef(null);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [note.id, p.signed]);
  const endpoint = "v2/encounters/" + note.id + "/actions";
  async function read(action, data = {}, version = p.version) {
    const body = { action, data, version, patient: p.id };
    if (["catalogue", "view", "document"].includes(action))
      return api(endpoint, { ...body, request_id: uuid() });
    const sig = JSON.stringify(body);
    if (pending.current?.sig !== sig) pending.current = { sig, id: uuid() };
    const reply = await api(endpoint, {
      ...body,
      request_id: pending.current.id,
    });
    pending.current = null;
    return reply;
  }
  async function refresh() {
    const r = await read("view");
    set(r.chart);
    return r.chart;
  }
  function safe(fn) {
    return (...args) => {
      fail("");
      return Promise.resolve()
        .then(() => fn(...args))
        .catch((e) => fail(e.message));
    };
  }
  async function loadCatalogue() {
    const stored = cache.current;
    const result = await read("catalogue", {}, stored?.version ?? -1);
    const current = result.unchanged ? stored : result;
    if (!cache.current || cache.current.version <= current.version)
      cache.current = current;
    reference(cache.current);
  }
  useEffect(() => {
    if (!note.chart.signed) safe(loadCatalogue)();
  }, [note.id]);
  async function write(action, data = {}) {
    const result = await read(action, {
      ...data,
      previousDraft: p.draft?.id || "",
    });
    if (action === "save") {
      set((old) => ({
        ...old,
        draft: { ...data, id: result.draft, at: result.saved },
        profileChanged: data.profileResolution ? false : old.profileChanged,
      }));
    } else if (action === "catalogue-change") await loadCatalogue();
    else {
      if (action === "sign") {
        dirty.current = false;
        try {
          await refresh();
          show(await read("document", { id: result.documentId }));
        } catch {
          fail("Visit signed. Reopen the visit to view its documents.");
        }
      } else await refresh();
    }
    return result;
  }
  const leave = () => {
    if (!dirty.current || confirm("Discard unsaved changes?")) close();
  };
  return (
    <section className="stack generalVisit">
      <header className="pageHeading">
        <div>
          <small>
            {note.token} · {p.location}
          </small>
          <h1>{p.duty}</h1>
        </div>
        <Button icon="back" onClick={leave}>
          Queue
        </Button>
      </header>
      {error && (
        <div role="alert" className="error">
          {error}
        </div>
      )}
      {!p.signed ? (
        <Visit
          key={note.id}
          {...{ p, write, read, catalog, dirty, safe }}
          entry={note}
          staff={note.staff}
          today={note.today}
          demo={note.demo}
          voice={note.voice}
          clinicLayout={note.layout}
          change={leave}
          reload={refresh}
        />
      ) : (
        <>
          <section className="card stack">
            <header>
              <h2>{p.name} · Signed</h2>
              <Button onClick={close}>Return to queue</Button>
            </header>
            <small>
              Review each issued document before releasing it to the patient.
            </small>
            <Button href={"/transfers#work-letter." + note.id + "."}>
              Refer or transfer to another hospital
            </Button>
            {p.timeline
              .filter((m) => p.documents.includes(m.id))
              .map((m) => (
                <article className="line" key={m.id}>
                  <div className="grow">
                    <strong>{m.kind}</strong>
                    <small>
                      {m.status} ·{" "}
                      {m.released
                        ? "Shared"
                        : m.kind === KIND
                          ? "Only you"
                          : "Internal"}
                    </small>
                  </div>
                  <Button
                    onClick={safe(async () =>
                      show(await read("document", { id: m.id })),
                    )}
                  >
                    View
                  </Button>
                  {!["Visit", KIND].includes(m.kind) && (
                    <Button
                      onClick={safe(() =>
                        write("release", { id: m.id, release: !m.released }),
                      )}
                    >
                      {m.released ? "Withdraw" : "Release"}
                    </Button>
                  )}
                </article>
              ))}
          </section>
          <RecordHistory doctor p={p} read={read} write={write} />
        </>
      )}
      <details>
        <summary>Patient portal access</summary>
        <Access
          {...{ p, write, read, safe }}
          today={note.today}
          change={false}
        />
      </details>
      {doc && (
        <Document
          doc={doc}
          close={() => {
            show(null);
            amend(false);
          }}
        >
          {p.documents.includes(doc.id) &&
            doc.kind !== "Addendum" &&
            doc.status === "Issued" &&
            (correct ? (
              <Form
                label="Sign correction"
                submit={async (d) => {
                  const r = await write("correct", { id: doc.id, ...d });
                  show(null);
                  if (r.supplied) fail(suppliedNotice);
                  amend(false);
                }}
              >
                <Field
                  name="reason"
                  label="Correction and reason"
                  multi
                  maxLength={1000}
                />
              </Form>
            ) : (
              <Button onClick={() => amend(true)}>Amend document</Button>
            ))}
        </Document>
      )}
    </section>
  );
}
