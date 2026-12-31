import { useEffect, useRef, useState } from "react";
import { RecordingMeter, openMeter } from "./RecordingMeter";
import { capture } from "./capture";
import { whenFree } from "./retry";
import { api } from "../shared/api";
import { Button, Field, Modal } from "../shared/UI";
import { Icon } from "../shared/Icon";
import "./assistant.css";

function Recorder({ onFile, onError, onCancel }) {
  const [input, listen] = useState();
  const session = useRef();
  // Mount only on an explicit recording request, after chart permission.
  useEffect(() => {
    const context = openMeter();
    const current = capture({
      ready: (stream) =>
        listen({ stream, context, started: performance.now() }),
      submit: onFile,
      fail: onError,
    });
    session.current = current;
    return () => {
      current.discard();
      context?.close().catch(() => {});
    };
  }, []);
  return (
    <div className="recordingArea">
      {input ? (
        <RecordingMeter {...input} />
      ) : (
        <ProgressMessage>Opening microphone…</ProgressMessage>
      )}
      <div className="recordActions">
        <Button onClick={onCancel}>Cancel</Button>
        <Button
          primary
          disabled={!input}
          onClick={() => session.current.stop()}
        >
          <span className="stopMark" aria-hidden="true" />
          Stop
        </Button>
      </div>
    </div>
  );
}

function ProgressMessage({ children }) {
  return (
    <div className="voiceWait" role="status">
      <span aria-hidden="true">
        <Icon name="pulse" />
      </span>
      {children}
    </div>
  );
}

export function VoiceNote({ mode, demo, p, assistant, onDraft, close }) {
  const [stage, setStage] = useState(mode === "voice" ? "record" : "text");
  const [text, setText] = useState("");
  const [error, fail] = useState("");
  const [held, hold] = useState(null);
  const pending = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const locked = stage === "processing" || assistant.working;
  function fallback(message) {
    fail(message);
    setStage("text");
  }
  async function analyse(file) {
    if (pending.current) return;
    pending.current = true;
    setStage("processing");
    fail("");
    try {
      if (file.size > 4194304 || !file.size)
        throw Error("Use a shorter, clear dictation.");
      const headers = { "X-Chart": p.id, ...assistant.headers };
      const note = await whenFree(
        () => api("dictation", file, headers),
        () => mounted.current,
      );
      if (mounted.current) onDraft(note, file.type !== "text/plain");
    } catch (e) {
      if (mounted.current) {
        hold(e.busy && file.type !== "text/plain" ? file : null);
        fallback(e.message);
      }
    } finally {
      pending.current = false;
    }
  }
  return (
    <Modal
      title="Voice & AI"
      className="voiceDialog"
      close={locked ? undefined : close}
    >
      {!assistant.allowed ? (
        <div className="stack">
          <p>
            Confirm this patient has authorised external AI processing of audio,
            transcripts and typed notes.
            {p.aiScope === "chart-v1" &&
              " Suggestions also use this consultation and previous clinical records."}
          </p>
          <small>
            Confirm the clinic permits this external processing. Audio goes to
            an external AI service through the clinic server. Leave out names
            and identifying details. Permission applies to this patient until
            withdrawn.
          </small>
          <Button
            primary
            disabled={locked}
            onClick={() => assistant.change(true)}
          >
            {locked
              ? "Saving…"
              : stage === "record"
                ? "Record permission & start"
                : "Record permission"}
          </Button>
          {assistant.error && (
            <p role="alert" className="error">
              {assistant.error}
            </p>
          )}
        </div>
      ) : stage === "processing" ? (
        <ProgressMessage>Preparing your draft…</ProgressMessage>
      ) : (
        <div className="voiceBody">
          {stage === "record" ? (
            <>
              <Recorder onFile={analyse} onError={fallback} onCancel={close} />
              <small>
                {demo ? "Fictional notes only. " : ""}Stop or 90 seconds sends
                audio to the AI service
                {assistant.chart ? " for notes and suggestions" : " for notes"}.
                Cancel discards it.
              </small>
            </>
          ) : (
            <>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
              {held && (
                <Button disabled={locked} onClick={() => analyse(held)}>
                  Send recording again
                </Button>
              )}
              <Field
                multi
                optional
                label="Type or paste a de-identified note"
                maxLength={8000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                disabled={locked}
              />
              <div className="recordActions">
                <Button
                  icon="mic"
                  disabled={locked}
                  onClick={() => {
                    fail("");
                    hold(null);
                    setStage("record");
                  }}
                >
                  Record
                </Button>
                <Button
                  primary
                  disabled={locked || !text.trim()}
                  onClick={() =>
                    analyse(
                      new File([text.trim()], "note", { type: "text/plain" }),
                    )
                  }
                >
                  Analyse text
                </Button>
              </div>
              <small>
                {demo ? "Fictional notes only. " : ""}AI processes notes
                {assistant.chart
                  ? " and reviews the chart for suggestions."
                  : " only. Chart sharing is off."}
              </small>
              <button
                type="button"
                className="voicePermission"
                disabled={locked}
                onClick={async () => {
                  if (await assistant.change(false)) close();
                }}
              >
                Withdraw permission
              </button>
              {assistant.error && (
                <p role="alert" className="error">
                  {assistant.error}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </Modal>
  );
}

export function NoteReview({
  note,
  assistant,
  accept,
  discard,
  close,
  fields,
  previous,
}) {
  const { data, working, error, stale } = assistant;
  return (
    <Modal title="Review AI draft" className="noteReview" close={close}>
      <div className="stack">
        <div className="noteContent">
          <p>{note.transcript}</p>
          {note.omitted?.length > 0 && (
            <small className="notice" role="status">
              Check the transcript for{" "}
              {note.omitted.map((key) => fields[key] || key).join(", ")}.
              Unmatched or repeated text was left out.
            </small>
          )}
          {Object.entries(note.fields)
            .filter(([, value]) => value)
            .map(([key, value]) => (
              <div key={key}>
                <strong>{fields[key] || key}</strong>
                {previous[key]?.trim() && <small>Existing entry kept</small>}
                <p>{value}</p>
              </div>
            ))}
        </div>
        {working ? (
          <ProgressMessage>Checking the chart for suggestions…</ProgressMessage>
        ) : error ? (
          <p role="alert" className="error">
            Chart review unavailable. {error}
          </p>
        ) : stale ? (
          <small>
            Draft changed since analysis. Verify against the current chart.
          </small>
        ) : (
          data && (
            <div className="notice" role="status">
              AI suggestions · {data.medicines.length} medicine ·{" "}
              {data.laboratory.length} lab · {data.imaging.length} imaging
              <br />
              Based on the current draft, profile and selected chart history
              {Number.isInteger(data.visits)
                ? " (" + data.visits + " past visits)"
                : ""}
              . Check reports, attachments and discharge records separately.
              {data.sources?.length > 0 && (
                <details>
                  <summary>Records included · {data.sources.length}</summary>
                  <ul>
                    {data.sources.map((r, i) => (
                      <li key={i}>
                        {r.kind} · {r.status} ·{" "}
                        {r.daysAgo === 0 ? "Today" : r.daysAgo + "d ago"}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )
        )}
        <small>
          Check every field. Medicines and tests need a separate Add action.
        </small>
        <div className="recordActions">
          <Button disabled={working} onClick={discard}>
            Undo analysis
          </Button>
          <Button disabled={working} primary onClick={accept}>
            I checked the draft
          </Button>
        </div>
      </div>
    </Modal>
  );
}
