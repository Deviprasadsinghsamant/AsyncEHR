import QueueBudget from "./QueueBudget";
import { useState, useEffect } from "react";
import { api } from "../shared/api";
import { site } from "../shared/paths";
import { Form, Field, Button, Check } from "../shared/UI";
import "../scheduling/queueStatus.css";

export function Screens({ data, facility, index, refresh }) {
  const [open, toggle] = useState(false),
    [devices, set] = useState([]),
    [error, fail] = useState(""),
    [busy, lock] = useState(false),
    [message, note] = useState("");
  const [selected, pick] = useState([]);
  const enabled = data.queueVisibility;
  const duties = index.group("assignment").filter((r) => r.active);
  const url = location.origin + site("/display");
  async function load() {
    fail("");
    try {
      set((await api("v2/display-devices?facility=" + facility)).devices);
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    if (open && enabled) load();
  }, [open, enabled, facility]);
  async function run(task) {
    lock(true);
    fail("");
    note("");
    try {
      await task();
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  async function pair(fields, form, element) {
    if (!selected.length) throw Error("Choose at least one queue.");
    const rooms = Object.fromEntries(
      selected.map((id) => [id, fields["room-" + id].trim().toUpperCase()]),
    );
    await api("v2/display-pairings", {
      code: fields.code.replace(/\s/g, ""),
      name: fields.name,
      facility,
      rooms,
      preview: !form.has("rotate"),
      revision: data.revision,
    });
    note("Approved. Keep the TV open while it connects.");
    element.reset();
    pick([]);
    await load();
  }
  const label = (r) =>
    index.name(r.room) +
    " · " +
    index.name(r.practitioner) +
    " · " +
    index.name(r.service);
  return (
    <section className="card stack screenSettings">
      <header>
        <h2>Waiting-room screens</h2>
        <Button aria-expanded={open} onClick={() => toggle(!open)}>
          {open ? "Close" : "Manage screens"}
        </Button>
      </header>
      <small>
        {enabled
          ? "Patients can check their own queue. Screens show only approved room aliases and tokens."
          : "Patient queue status and TV pairing are off."}
      </small>
      {open && (
        <>
          {data.allSites && (
            <Button
              disabled={busy}
              onClick={() => {
                if (
                  enabled &&
                  !confirm(
                    "Disable patient queue status and revoke all screens across this clinic?",
                  )
                )
                  return;
                run(async () => {
                  await api("v2/display-settings", {
                    enabled: !enabled,
                    revision: data.revision,
                  });
                  await refresh();
                });
              }}
            >
              {enabled
                ? "Disable queue status & revoke all screens"
                : "Enable clinic queue status"}
            </Button>
          )}
          {enabled && data.allSites && (
            <QueueBudget
              current={data.economicalQueue}
              busy={busy}
              save={(economical) =>
                run(async () => {
                  await api("v2/display-settings", {
                    enabled: true,
                    revision: data.revision,
                    economical,
                  });
                  await refresh();
                })
              }
            />
          )}
          {enabled && (
            <>
              <div className="line">
                <strong className="grow">
                  {index.name(facility)} · Approved screens
                </strong>
                <Button disabled={busy} onClick={load}>
                  Refresh
                </Button>
              </div>
              {!devices.length && (
                <small>No screens paired at this site.</small>
              )}
              {devices.map((x) => (
                <div className="line" key={x.id}>
                  <div className="grow">
                    <strong>{x.name}</strong>
                    <small>
                      Rooms {Object.values(x.rooms).join(", ")} ·{" "}
                      {x.preview ? "First five" : "Rotating"} · Expires{" "}
                      {new Date(x.until * 1000).toLocaleDateString("en-IN")}
                    </small>
                  </div>
                  <Button
                    disabled={busy}
                    onClick={() => {
                      if (confirm("Remove access for " + x.name + "?"))
                        run(async () => {
                          await api(
                            "v2/display-devices/" + x.id + "/revoke",
                            {},
                          );
                          await load();
                        });
                    }}
                  >
                    Revoke
                  </Button>
                </div>
              ))}
              <h3>Pair a screen at {index.name(facility)}</h3>
              <small>
                Open this address on the waiting-room TV in a separate browser
                profile. Keep staff and patient accounts signed out there.
              </small>
              <a href={site("/display")} target="_blank" rel="noreferrer">
                {url}
              </a>
              <Form label="Approve this screen" submit={pair}>
                <div className="grid">
                  <Field
                    name="code"
                    label="Eight-digit TV code"
                    inputMode="numeric"
                    autoComplete="off"
                    maxLength={9}
                    placeholder="0000 0000"
                  />
                  <Field
                    name="name"
                    label="Device name · staff only"
                    placeholder="Main waiting room"
                    maxLength={48}
                  />
                </div>
                <small>
                  Select up to four queues. Use neutral room numbers or letters
                  matching your signs. Leave sensitive queues unchecked.
                </small>
                {duties.map((r) => (
                  <div className="screenDuty" key={r.id}>
                    <Check
                      required={false}
                      disabled={
                        !selected.includes(r.id) && selected.length >= 4
                      }
                      checked={selected.includes(r.id)}
                      onChange={(e) =>
                        pick(
                          e.target.checked
                            ? [...selected, r.id]
                            : selected.filter((id) => id !== r.id),
                        )
                      }
                    >
                      {label(r)} · {r.opens}–{r.closes}
                    </Check>
                    {selected.includes(r.id) && (
                      <Field
                        label="TV room"
                        name={"room-" + r.id}
                        maxLength={4}
                        pattern="([A-Za-z]|[A-Za-z]?[0-9]{1,3})"
                        placeholder="02"
                      />
                    )}
                  </div>
                ))}
                {!duties.length && (
                  <small>Add a duty at this facility before pairing.</small>
                )}
                <Check required={false} name="rotate">
                  Rotate through the whole queue instead of the first five
                  tokens
                </Check>
              </Form>
              {message && (
                <div role="status" className="notice">
                  {message}
                </div>
              )}
            </>
          )}
          {error && (
            <div className="error" role="alert">
              {error}
            </div>
          )}
        </>
      )}
    </section>
  );
}
