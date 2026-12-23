// Loopback-only UI fixture. No real microphone, chart storage or provider.
import { useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Visit } from "../src/clinical/Visit";
import "../src/shared/theme.css";
import "../src/shared/shell.css";
import "../src/clinical/clinical.css";
import "../src/clinical/records.css";

window.simulatedDevices = {
  async getUserMedia() {
    const context = new AudioContext();
    const output = context.createMediaStreamDestination();
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    gain.gain.value = 0.12;
    oscillator.connect(gain).connect(output);
    oscillator.start();
    const stream = output.stream;
    stream.oninactive = () => context.close();
    return stream;
  },
};
function Fixture() {
  const dirty = useRef(false);
  const [allowed, allow] = useState(true);
  const [events, setEvents] = useState([]);
  const [failure, fail] = useState(false);
  const log = (message) => setEvents((previous) => [...previous, message]);
  window.fetch = async (url, { body }) => {
    if (url === "/api/dictation") {
      if (!(body instanceof File) || !body.size) throw Error("Empty file");
      log("Draft " + body.type);
      return Response.json({
        transcript: "Example note",
        fields: { complaint: "Mock complaint", history: "Example history" },
      });
    }
    if (url === "/api/clinical-options") {
      const { draft } = JSON.parse(body);
      log("Review " + draft.complaint);
      if (failure)
        return Response.json(
          { detail: "Simulated provider failure" },
          { status: 502 },
        );
      const item = (name) => ({ name, reason: "Fixture only" });
      return Response.json({
        medicines: [item("Example medicine")],
        laboratory: [item("Example lab")],
        imaging: [item("Example image")],
        visits: 0,
      });
    }
    throw Error("Unexpected request");
  };
  return (
    <main className="records stack">
      <h2>Simulated microphone &amp; chart</h2>
      <label>
        <input
          type="checkbox"
          checked={failure}
          onChange={(e) => fail(e.target.checked)}
        />
        Simulate failed review
      </label>
      <output>{events.join(" / ") || "No requests"}</output>
      <Visit
        dirty={dirty}
        p={{
          name: "Demo patient",
          id: "example",
          version: 1,
          groqScope: "chart-v1",
          groqAllowed: allowed,
          findings: [],
          timeline: [],
          profile: {},
        }}
        catalog={{ medicines: [], procedures: [] }}
        safe={(fn) => fn}
        write={async (action, data) => {
          if (action === "groq-permission") allow(data.enabled);
          return { saved: new Date().toISOString() };
        }}
        today="2026-01-01"
        clinicLayout="steps"
        voice
        demo
      />
    </main>
  );
}
createRoot(document.getElementById("root")).render(<Fixture />);
