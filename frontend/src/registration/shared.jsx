import { useState, useEffect, useRef } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api, uuid, demographics } from "../shared/api";
import { Button, Field } from "../shared/UI";
import "./registration.css";

export const reg = (action, data = {}, request_id = uuid()) =>
  api("registration", { action, data, request_id });
export function useWrite() {
  const last = useRef({});
  return async (action, data = {}) => {
    const body = JSON.stringify([action, data]);
    if (last.current.body !== body) last.current = { body, id: uuid() };
    const id = last.current.id;
    const result = await reg(action, data, id);
    if (last.current.id === id) last.current = {};
    return result;
  };
}
export function Card({ person }) {
  return (
    <div className="regBadge">
      <div>
        <strong>AsyncEHR · Patient ID</strong>
        <h3>{person.name}</h3>
        <code>{person.card}</code>
        <small>For check-in at this clinic</small>
      </div>
      <QRCodeSVG
        value={person.card}
        size={132}
        marginSize={4}
        level="M"
        title="Patient check-in code"
      />
    </div>
  );
}
export function extras(d) {
  const fields = [];
  for (let i = 0; i < 8 && "extra" + i in d; i++) fields.push(d["extra" + i]);
  return { fields, revision: Number(d.schema || 0) };
}
export function ExtraFields({ config, values = [] }) {
  const [loaded, set] = useState(null),
    [error, fail] = useState("");
  useEffect(() => {
    if (!config)
      reg("fields")
        .then(set)
        .catch((e) => fail(e.message));
  }, [config]);
  const settings = config || loaded;
  if (!settings)
    return (
      <small role="status">{error || "Loading registration fields…"}</small>
    );
  return (
    <>
      <input type="hidden" name="schema" value={settings.revision} />
      {settings.fields.map((f, i) => (
        <Field
          key={f.label}
          name={"extra" + i}
          label={f.label + (f.required ? "" : " · optional")}
          optional={!f.required}
          type={f.kind === "date" ? "date" : "text"}
          maxLength={160}
          options={
            f.kind === "choice"
              ? [{ value: "", label: "Select…" }, ...f.choices]
              : undefined
          }
          defaultValue={values.find((v) => v.label === f.label)?.value || ""}
        />
      ))}
    </>
  );
}
export function SlipFields({ row }) {
  return (
    <div className="regGrid">
      <Field
        name="reference"
        label="Paper reference"
        maxLength={48}
        defaultValue={row?.reference}
        readOnly={!!row}
      />
      <Field
        name="timeOriginal"
        label="Original arrival · IST"
        type="datetime-local"
        readOnly={!!row?.ticket}
        defaultValue={row?.time.slice(0, 16)}
      />
    </div>
  );
}
export function description(p) {
  return (
    p.name + " · " + demographics(p) + " · " + p.id.slice(-6).toUpperCase()
  );
}
export function Finder({ select, create, exclude, auto = false }) {
  const [value, change] = useState(""),
    [result, set] = useState(),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const serial = useRef(0);
  async function search(raw) {
    const id = ++serial.current;
    fail("");
    lock(true);
    set(null);
    try {
      const code =
        typeof raw === "string"
          ? raw.trim()
          : await (await import("/static/registration-tools.js")).scan(raw);
      if (id !== serial.current) return;
      change(code);
      const params = /^ae/i.test(code) ? { card: code } : { phone: code };
      const { people } = await reg("lookup", params);
      if (id !== serial.current) return;
      if (params.card && people[0]?.id !== exclude && auto)
        select(people[0], params.card);
      else if (auto && !people.length) create(code, false);
      else set({ people, ...params });
    } catch (e) {
      if (id === serial.current) fail(e.message);
    } finally {
      if (id === serial.current) lock(false);
    }
  }
  return (
    <div className="stack">
      <div className="regSearch">
        <Field
          label="Mobile or patient card"
          name="lookup"
          type="text"
          inputMode="text"
          value={value}
          autoComplete="off"
          optional
          placeholder="+91 mobile or AE-…"
          maxLength={48}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              if (value && !busy) search(value);
            }
          }}
          onChange={(e) => {
            serial.current++;
            lock(false);
            set(null);
            fail("");
            const v = e.target.value;
            change(v);
            if (auto && /^(?:\+?91)?[6-9]\d{9}$/.test(v.replace(/[ -]/g, "")))
              search(v);
          }}
        />
        <Button disabled={!value || busy} onClick={() => search(value)}>
          {busy ? "Searching…" : "Find"}
        </Button>
        <label className="btn regScan">
          Scan QR
          <input
            aria-label="Scan QR photo"
            type="file"
            accept="image/*"
            capture="environment"
            onChange={(e) => {
              const f = e.target.files[0];
              e.target.value = "";
              if (f) search(f);
            }}
          />
        </label>
      </div>
      {error && <small role="alert">{error}</small>}
      {result && (
        <>
          <small>
            {result.people.length
              ? "Confirm the patient using a second identifier."
              : "No matching patients."}
          </small>
          {result.people
            .filter((p) => p.id !== exclude)
            .map((p) => (
              <Button
                key={p.id}
                disabled={auto && !!p.duplicateOf}
                onClick={() => select(p, result.card)}
              >
                {p.preferred ? "Preferred · " + p.phone + " · " : ""}
                {description(p)}
                {p.duplicateOf
                  ? " · duplicate of " + p.duplicateOf.slice(-6)
                  : ""}
              </Button>
            ))}
          {create && result.phone && (
            <Button
              onClick={() => create(result.phone, !!result.people.length)}
            >
              {result.people.length
                ? "Register a different person"
                : "New patient"}
            </Button>
          )}
        </>
      )}
    </div>
  );
}
