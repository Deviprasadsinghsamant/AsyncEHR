import { useEffect, useRef, useState } from "react";
import { RecordingMeter, openMeter } from "./RecordingMeter";
import "./assistant.css";
import { api } from "../shared/api";
import { Button, Field } from "../shared/UI";

export function VoiceNote({ enabled, demo, patient, onDraft, onBusy }) {
  const [text, setText] = useState("");
  const [stage, setStage] = useState("idle"),
    [error, fail] = useState("");
  const recording = useRef(),
    timer = useRef(),
    meter = useRef(),
    started = useRef(),
    mounted = useRef(true);
  function release() {
    clearTimeout(timer.current);
    meter.current?.close().catch(() => {});
    meter.current = null;
    recording.current?.stream.getTracks().forEach((t) => t.stop());
  }
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (recording.current) recording.current.onstop = null;
      release();
    };
  }, []);
  function finish() {
    if (recording.current?.state === "recording") recording.current.stop();
  }
  function cancel() {
    if (recording.current) recording.current.onstop = null;
    finish();
    release();
    setStage("idle");
    onBusy(false);
  }
  async function analyse(file) {
    setStage("transcribing");
    onBusy(true);
    fail("");
    try {
      if (file.size > 4194304 || !file.size)
        throw Error("Use a shorter, clear dictation.");
      const note = await api("dictation", file, {
        "X-Chart": patient,
      });
      if (mounted.current) onDraft(note);
    } catch (e) {
      if (mounted.current) fail(e.message);
    } finally {
      if (mounted.current) {
        setStage("idle");
        onBusy(false);
      }
    }
  }
  async function start() {
    fail("");
    setStage("starting");
    onBusy(true);
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
        throw Error("Use an HTTPS browser with microphone support.");
      meter.current = openMeter();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mounted.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const type = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ].find((m) => MediaRecorder.isTypeSupported(m));
      if (!type) {
        stream.getTracks().forEach((t) => t.stop());
        throw Error("Recording is unavailable in this browser.");
      }
      let rec;
      try {
        rec = new MediaRecorder(stream, {
          mimeType: type,
          audioBitsPerSecond: 64000,
        });
      } catch (e) {
        stream.getTracks().forEach((t) => t.stop());
        throw e;
      }
      recording.current = rec;
      const parts = [];
      rec.ondataavailable = (e) => parts.push(e.data);
      rec.onerror = () => {
        fail("Could not record audio.");
        cancel();
      };
      rec.onstop = async () => {
        release();
        if (!mounted.current) return;
        await analyse(
          new File(parts, "dictation", { type: rec.mimeType.split(";")[0] }),
        );
      };
      rec.start();
      started.current = performance.now();
      timer.current = setTimeout(finish, 90000);
      setStage("recording");
    } catch (e) {
      release();
      fail(e.message);
      setStage("idle");
      onBusy(false);
    }
  }
  return (
    <section className="card stack dictation">
      <header>
        <h2>Dictate or type a note</h2>
        <small>Groq · 90 seconds per note</small>
      </header>
      {enabled ? (
        <>
          <p>
            Dictate or type a de-identified note. Audio and transcript or typed
            text go to Groq for processing. Only blank fields are filled. Review
            every detail before saving.
          </p>
          {demo && (
            <p className="notice">
              Fictional notes only. Try saying "Chief complaint, example
              discomfort. Assessment, demo review." to see clinic suggestions.
            </p>
          )}
          {stage === "recording" && (
            <RecordingMeter
              stream={recording.current.stream}
              started={started.current}
              context={meter.current}
            />
          )}
          <div className="row">
            {stage === "recording" ? (
              <>
                <Button primary onClick={finish}>
                  Stop & analyse
                </Button>
                <Button onClick={cancel}>Discard recording</Button>
              </>
            ) : (
              <Button icon="pulse" disabled={stage !== "idle"} onClick={start}>
                {stage === "starting"
                  ? "Opening microphone…"
                  : stage === "transcribing"
                    ? "Analysing…"
                    : "Start dictation"}
              </Button>
            )}
          </div>
          <details>
            <summary>Type or paste a note instead</summary>
            <div className="stack">
              <Field
                multi
                label="De-identified note"
                optional
                maxLength={8000}
                value={text}
                onChange={(e) => setText(e.target.value)}
                disabled={stage !== "idle"}
              />
              <Button
                disabled={stage !== "idle" || !text.trim()}
                onClick={() =>
                  analyse(
                    new File([text.trim()], "note", { type: "text/plain" }),
                  )
                }
              >
                Analyse text
              </Button>
            </div>
          </details>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
        </>
      ) : (
        <p>
          Voice notes are off. A clinic administrator can enable Groq after
          reviewing data handling and installing a new key.
        </p>
      )}
    </section>
  );
}

export function Suggestions({ note, reviewed, accept, discard, children }) {
  if (!note) return null;
  return (
    <section className="card stack">
      <header>
        <h2>Review your note</h2>
        <b>AI draft</b>
      </header>
      <p>{note.transcript}</p>
      <details>
        <summary>Compare extracted fields</summary>
        {Object.entries(note.fields).map(([k, v]) => (
          <p key={k}>
            <strong>{k}</strong> · {v}
          </p>
        ))}
      </details>
      <p>
        Verify against the clinical findings. Suggestions may be wrong or
        incomplete. Check allergies, contraindications and interactions
        independently. No order is placed here.
      </p>
      {children}
      {!reviewed && (
        <div className="row">
          <Button onClick={discard}>Undo analysis</Button>
          <Button primary onClick={accept}>
            I checked the draft · Enable saving
          </Button>
        </div>
      )}
    </section>
  );
}
