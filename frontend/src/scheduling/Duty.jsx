import { useEffect, useState } from "react";
import { api } from "../shared/api";
import "./outpatient.css";

export function Duty({ lanes, preferred, revision, walk = false, chooseTime }) {
  const [choice, pick] = useState(preferred);
  const selected = lanes.find((x) => x.id === choice) || lanes[0];
  const earliest = lanes
    .filter((x) => x.service === selected?.service && x.nextTime)
    .sort((a, b) => a.nextTime.localeCompare(b.nextTime))[0];
  return (
    <div className="dutyField">
      <label>
        Doctor, service & room
        <select
          name="assignment"
          required
          value={selected?.id || ""}
          onChange={(e) => pick(e.target.value)}
        >
          {!selected && (
            <option value="">No staffed sessions for this date</option>
          )}
          {lanes.map((x) => (
            <option key={x.id} value={x.id}>
              {x.prefix} · {x.label} · {x.opens}–{x.closes}
            </option>
          ))}
        </select>
      </label>
      {selected && (
        <small>
          {selected.facilityName} · {selected.roomName} · {selected.opens}–
          {selected.closes} IST · {selected.duration} min{" "}
          {selected.setup + selected.cleanup > 0 &&
            ` · +${selected.setup} min setup, +${selected.cleanup} min cleanup`}
        </small>
      )}
      {chooseTime &&
        selected &&
        (earliest ? (
          <button
            className="textAction"
            type="button"
            onClick={() => {
              pick(earliest.id);
              chooseTime(earliest.nextTime);
            }}
          >
            Use next opening · {earliest.nextTime} · {earliest.dentist} ·{" "}
            {earliest.roomName}
          </button>
        ) : (
          <small>No later openings today for this service.</small>
        ))}
      {!walk && (
        <input type="hidden" name="duration" value={selected?.duration || ""} />
      )}
      <input type="hidden" name="directoryRevision" value={revision} />
    </div>
  );
}

export function DutyForDate({ day, preferred, walk, chooseTime }) {
  const [result, set] = useState(null);
  useEffect(() => {
    let live = true;
    if (day)
      api(
        "v2/duties?day=" +
          encodeURIComponent(day) +
          (walk ? "" : "&times=true"),
      )
        .then((data) => {
          if (live) set({ ...data, day });
        })
        .catch((e) => {
          if (live) set({ error: e.message, day });
        });
    return () => {
      live = false;
    };
  }, [day, walk]);
  if (!day || result?.day !== day || !result.lanes)
    return (
      <label className="dutyField">
        Doctor & service
        <select required value="" onChange={() => {}}>
          <option value="">
            {result?.error || (day ? "Loading sessions…" : "Choose a date")}
          </option>
        </select>
      </label>
    );
  return (
    <Duty
      chooseTime={chooseTime}
      lanes={result.lanes}
      revision={result.directoryRevision}
      preferred={preferred}
      walk={walk}
    />
  );
}

export function LanePicker({ data, select, busy }) {
  const lane = data.lanes.find((l) => l.id === data.lane);
  return (
    <section className="lanePicker card">
      <span className="laneCode">{lane?.prefix || "–"}</span>
      <label>
        Outpatient queue
        <select
          aria-label="Doctor and room"
          value={data.lane}
          disabled={busy}
          onChange={(e) => select(e.target.value)}
        >
          {!lane && <option value="">No assigned sessions</option>}
          {data.lanes.map((l) => (
            <option value={l.id} key={l.id}>
              {l.prefix} · {l.label}{" "}
              {l.state !== "Active" ? " · " + l.state : ""}
            </option>
          ))}
        </select>
      </label>
      {lane && (
        <div className="laneDetails">
          <strong>
            {lane.roomName} · {lane.serviceName}
          </strong>
          <small>
            {lane.facilityName} ·{" "}
            {lane.state === "Active"
              ? lane.opens + "–" + lane.closes + " IST"
              : lane.state}
          </small>
        </div>
      )}
      {data.paused && <span role="alert">Changes paused by administrator</span>}
      {data.active.length >= 100 && (
        <span role="alert">Queue approaching its 120 ticket limit</span>
      )}
    </section>
  );
}

export function SlotFilters({ slots, filters, change }) {
  return (
    <div className="slotFilters">
      {Object.entries({
        facilityName: "Facility",
        specialtyName: "Specialty",
        dentist: "Clinician",
        serviceName: "Service",
      }).map(([key, label]) => (
        <label key={key}>
          {label}
          <select
            value={filters[key] || ""}
            onChange={(e) => change({ ...filters, [key]: e.target.value })}
          >
            <option value="">All</option>
            {[...new Set(slots.map((s) => s[key]))].sort().map((text) => (
              <option key={text}>{text}</option>
            ))}
          </select>
        </label>
      ))}
    </div>
  );
}
