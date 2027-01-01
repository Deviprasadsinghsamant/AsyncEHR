import { HospitalHistory } from "../clinical/HospitalHistory";
import { takeTarget } from "../actions/target";
import { StaffShell, SidebarItems } from "../shared/ClinicShell";
import { useEffect, useRef, useState } from "react";
import { Button, Modal, Field, Form } from "../shared/UI";
import { clock, money } from "../shared/api";
import { useCommands } from "../operations/client";
import { Request, Setup, query } from "./Forms";
import { Pages, stamp } from "./Ledger";
import { dayNumber, InfectionRates } from "./Infection";
import { Meals } from "./Meals";
import Stay from "./Stay";
import "./wards.css";

const states = ["Available", "Held", "Occupied", "Cleaning", "Blocked"];
function Board({ home, census, open }) {
  const [filter, set] = useState(""),
    [scope, choose] = useState("All");
  const { beds, queue, ward } = census;
  const count = (x) => beds.filter((b) => b.state === x).length;
  const byId = Object.fromEntries(queue.map((q) => [q.id, q]));
  const staff = (id) => home.teams[ward]?.[id]?.name || "Check coverage";
  const filtered = queue
    .filter(
      (q) =>
        scope === "All" ||
        (scope === "Transfers"
          ? q.transfer
          : scope === "Handovers"
            ? q.handover
            : scope === "Waiting"
              ? q.status !== "Admitted"
              : [q.doctor, q.nurse, q.handover].includes(home.staff.id)),
    )
    .sort((a, b) => a.requested.localeCompare(b.requested));
  return (
    <>
      <section className="wardBox stack">
        <small>Last ward change · {stamp(census.updated)} IST</small>
        <div className="wardLine">
          <h2>Bed availability</h2>
          <small>
            {money(census.rate.price)}/hour · {beds.length} beds
          </small>
        </div>
        <div className="wardStats">
          {states.map((x) => (
            <button
              type="button"
              key={x}
              data-bed={x}
              aria-pressed={filter === x}
              onClick={() => set(filter === x ? "" : x)}
            >
              <b>{count(x)}</b>
              {x}
            </button>
          ))}
        </div>
        <div className="wardBeds">
          {beds
            .filter((b) => !filter || b.state === filter)
            .map((b) => {
              const person = byId[b.admission];
              return (
                <button
                  className="bedTile"
                  data-bed={b.state}
                  key={b.id}
                  disabled={!person && home.staff.role === "Reception"}
                  onClick={() =>
                    person ? open("detail", person) : open("bed", b)
                  }
                >
                  <b>Bed {b.name}</b>
                  <span>{b.state}</span>
                  <small>
                    {b.issue ||
                      person?.label ||
                      b.reason ||
                      (b.cleaned && "Cleaned, confirm it") ||
                      b.kind}
                  </small>
                  {b.expires && <small>Until {clock(b.expires)}</small>}
                  {person?.isolation && (
                    <small className="isolationTag">
                      {person.isolation} isolation
                    </small>
                  )}
                  {person?.devices?.map((x) => (
                    <small key={x.kind + x.start}>
                      {x.kind} · day {dayNumber(x.start, census.asOf)}
                    </small>
                  ))}
                </button>
              );
            })}
          {filter && !count(filter) && (
            <Button onClick={() => set("")}>No matches · show all</Button>
          )}
        </div>
        <small>
          Since setup · {census.occupancy ?? "—"}% occupancy ·{" "}
          {census.occupiedMinutes} of {census.capacityMinutes} staffed bed
          minutes
        </small>
      </section>
      <section className="wardBox stack">
        <div className="wardLine">
          <h2>Admissions · {filtered.length}</h2>
          <Field
            name="filter"
            label="Show"
            options={[
              "All",
              "Waiting",
              "Transfers",
              "Handovers",
              "My patients",
            ]}
            value={scope}
            onChange={(e) => choose(e.target.value)}
          />
        </div>
        {!filtered.length && <p>No matching requests or stays.</p>}
        {filtered.map((q) => (
          <button
            key={q.id}
            className="wardEntry"
            onClick={() => open("detail", q)}
          >
            <span>
              <b>{q.label}</b> · {q.suffix}
              <small>
                {q.source} · {stamp(q.requested)}
              </small>
            </span>
            <span>
              {q.stage || q.status}
              {q.due && (
                <small>
                  {q.due < census.asOf ? "Overdue" : "Due"} · {stamp(q.due)}
                </small>
              )}
              {q.bed && " · Bed " + beds.find((x) => x.id === q.bed)?.name}
              <small>
                {staff(q.doctor)} · {staff(q.nurse)}
              </small>
            </span>
            <strong>
              {[
                q.transfer &&
                  q.transfer !== ward &&
                  "To " + home.wards[q.transfer],
                q.hold && "Held to " + clock(q.hold.expires),
                q.handover &&
                  (q.escalated ? "Escalated to " : "Handover to ") +
                    staff(q.handover),
                q.review && "Correction pending",
              ]
                .filter(Boolean)
                .join(" · ") || "View"}{" "}
              →
            </strong>
          </button>
        ))}
      </section>
    </>
  );
}

function Bed({ bed, save }) {
  const action = { Cleaning: "clean", Blocked: "unblock", Available: "block" }[
    bed.state
  ];
  return (
    <div className="stack">
      <b>
        {bed.kind} · {bed.state}
      </b>
      <p>
        {[bed.reason, "Since " + stamp(bed.since)].filter(Boolean).join(" · ")}
      </p>
      {bed.cleaned && (
        <p className="notice">
          Housekeeping cleaned this bed: {bed.cleaned.by},{" "}
          {stamp(bed.cleaned.at)}
          {bed.cleaned.note && ". " + bed.cleaned.note}. Look at it before you
          confirm.
        </p>
      )}
      {action ? (
        <Form
          label={
            {
              clean: "Confirm cleaning complete",
              unblock: "Return to service",
              block: "Block bed",
            }[action]
          }
          submit={(d) =>
            save(action, { ...d, bed: bed.id, bedVersion: bed.version })
          }
        >
          {action !== "clean" && (
            <Field name="reason" label="Reason" maxLength={500} />
          )}
        </Form>
      ) : (
        <p role="alert">Check the admission record before changing this bed.</p>
      )}
      {bed.cleaned && (
        <details>
          <summary>Not clean?</summary>
          <Form
            label="Send back to housekeeping"
            submit={(d) =>
              save("reclean", { ...d, bed: bed.id, bedVersion: bed.version })
            }
          >
            <Field name="reason" label="What is not clean" maxLength={500} />
          </Form>
        </details>
      )}
    </div>
  );
}
export default function Wards() {
  const [home, setHome] = useState(),
    [census, set] = useState(),
    [panel, show] = useState(),
    [error, fail] = useState(""),
    [loading, wait] = useState(true);
  const { post, busy } = useCommands(undefined, "v2/wards");
  const sequence = useRef(0);
  const [tab, select] = useState("Chart");
  async function load(task) {
    const id = ++sequence.current;
    wait(true);
    fail("");
    try {
      await task(() => id === sequence.current);
    } catch (e) {
      if (id === sequence.current) {
        show(null);
        fail(e.message);
        if (!home || !census || [403, 404].includes(e.status)) {
          set(null);
          setHome(null);
        }
      }
    } finally {
      if (id === sequence.current) wait(false);
    }
  }
  const ward = census?.ward;
  // A local timer warns about stale holds without polling or freeing a bed.
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    setExpired(false);
    if (!census) return;
    const expiry = Math.min(
      ...census.beds.filter((b) => b.expires).map((b) => Date.parse(b.expires)),
    );
    if (!Number.isFinite(expiry)) return;
    const timer = setTimeout(
      () => setExpired(true),
      Math.max(0, expiry - Date.parse(census.asOf)),
    );
    return () => clearTimeout(timer);
  }, [census]);
  async function refresh(
    preferred = ward,
    detail,
    visit,
    reuseHome = false,
    showArchive = false,
  ) {
    show(null);
    return load(async (valid) => {
      const h = reuseHome && home ? home : await query("home"),
        w = h.visible.includes(preferred) ? preferred : h.visible[0];
      const c = w && (await query("census", { ward: w }));
      if (!valid()) return;
      setHome(h);
      set(c);
      if (detail && (showArchive || c?.queue.some((x) => x.id === detail)))
        await open("detail", { id: detail }, w);
      if (visit && w && h?.capabilities?.["ward.admit"] !== false)
        await open("request", { encounter: visit }, w);
    });
  }
  useEffect(() => {
    const target = takeTarget();
    refresh(
      target.context,
      ["ward", "wardFollow"].includes(target.kind) ? target.id : undefined,
      location.hash.match(/^#visit-([a-f0-9]{32})$/)?.[1],
      false,
      target.kind === "wardFollow",
    );
    return () => {
      sequence.current++;
    };
  }, []);
  async function open(type, item = {}, w = ward) {
    return load(async (valid) => {
      let data = item;
      if (type === "detail") data = await query(type, { ward: w, id: item.id });
      if (type === "follow") data = await query("follow", { ward: w });
      if (type === "archive")
        data = await query(type, { ward: w, page: item.page ?? -1 });
      if (type === "request" && item.encounter)
        data = {
          ...item,
          ...(await query("outpatient", {
            ward: w,
            encounter: item.encounter,
          })),
        };
      if (valid()) show({ type, data });
    });
  }
  function close() {
    if (busy) return;
    select("Chart");
    if (location.hash) history.replaceState(null, "", location.pathname);
    show(null);
  }
  async function save(action, data) {
    const stay =
      panel.type === "detail"
        ? { id: panel.data.id, version: panel.data.revision }
        : {};
    const result = await post(action, { ward, ...stay, ...data });
    if (location.hash) history.replaceState(null, "", location.pathname);
    await refresh(
      action === "request" ? data.ward : ward,
      ["detail", "request"].includes(panel.type) ? result.id : null,
      undefined,
      panel.type !== "setup",
      action === "depart" || panel.data.status === "Departed",
    );
  }
  const type = panel?.type,
    item = panel?.data;
  return (
    <StaffShell workspace="Ward census" data={home}>
      <main className="nursePage wardPage stack">
        <SidebarItems
          title="Inpatient"
          items={[
            census &&
              home?.staff.role !== "Reception" && [
                "Archive",
                "history",
                () => open("archive"),
              ],
            census &&
              ["Doctor", "Dentist"].includes(home?.staff.role) && [
                "Follow-ups",
                "calendar",
                () => open("follow"),
              ],
            census &&
              home?.staff.role !== "Reception" && [
                "Meals",
                "clock",
                () => open("meals"),
              ],
            census &&
              home?.staff.role !== "Reception" && [
                "Infection rates",
                "bars",
                () => open("rates"),
              ],
            home?.manager && ["Ward settings", "settings", () => open("setup")],
          ]}
        />
        <div className="wardLine wardHeading">
          <div>
            <h1>Ward census</h1>
            <small>{census && "Checked " + stamp(census.asOf) + " IST"}</small>
          </div>
          <div className="row">
            <Button
              icon="refresh"
              disabled={loading || busy}
              onClick={() => refresh()}
            >
              Refresh
            </Button>
          </div>
        </div>
        {loading && <p role="status">Updating…</p>}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {expired && (
          <div className="wardLine wardBox" role="status">
            <span>
              A hold has reached its expiry. Refresh to check availability.
            </span>
            <Button onClick={() => refresh()}>Refresh beds</Button>
          </div>
        )}
        {(home?.paused || home?.capabilities?.["ward.admit"] === false) && (
          <p className="notice">
            New admission requests are paused. Continue existing care in the
            census.
          </p>
        )}
        {home && !census && (
          <p>No ward coverage today. Check staff assignments.</p>
        )}
        {census && (
          <>
            <div className="wardLine wardControls">
              <Field
                name="ward"
                label="Current ward"
                disabled={loading || busy}
                options={home.visible.map((value) => ({
                  value,
                  label: home.wards[value],
                }))}
                value={ward}
                onChange={(e) => refresh(e.target.value)}
              />
              {!home.paused &&
                home.capabilities?.["ward.admit"] !== false &&
                home.staff.role !== "Nurse" && (
                  <Button icon="plus" primary onClick={() => open("request")}>
                    Request admission
                  </Button>
                )}
            </div>
            <Board key={ward} home={home} census={census} open={open} />
          </>
        )}
        {panel && (
          <Modal
            key={type + (item.revision || 0)}
            close={busy ? null : close}
            className="wardModal"
            title={
              {
                request: "Request admission",
                setup: "Ward settings",
                bed: "Bed " + item.name,
                detail: "Admission record",
                archive: "Closed requests & stays",
                follow: "Follow-up & pending results",
                meals: "Meals",
                rates: "Infection rates · " + home?.wards[ward],
              }[type]
            }
          >
            {expired && type === "detail" && (
              <p role="alert">
                A bed hold may have expired. Close and refresh before
                allocation.
              </p>
            )}
            {type === "setup" && (
              <Setup home={home} current={ward} save={save} />
            )}
            {type === "request" && (
              <Request
                home={home}
                census={census}
                save={save}
                visit={item.encounter ? item : null}
              />
            )}
            {type === "bed" && <Bed bed={item} save={save} />}
            {type === "meals" && <Meals {...{ ward, home, post }} />}
            {type === "rates" && <InfectionRates ward={ward} />}
            {type === "detail" &&
              ["Doctor", "Dentist"].includes(home.staff.role) && (
                <HospitalHistory
                  context={{ source: "ward", id: item.id, ward }}
                />
              )}
            {type === "detail" && (
              <Stay
                tab={tab}
                select={select}
                home={home}
                census={census}
                r={item}
                save={save}
                reload={() => open("detail", { id: item.id })}
              />
            )}
            {type === "follow" && (
              <div className="stack">
                {!item.items.length && <p>No outstanding follow-ups.</p>}
                {item.items.map((row) => (
                  <Button
                    key={row.id}
                    onClick={() => {
                      select("Discharge");
                      open("detail", row);
                    }}
                  >
                    {row.label} · {stamp(row.due)} ·{" "}
                    {home.teams[ward][row.owner]?.name || "Review coverage"} ·{" "}
                    {row.pending} results
                  </Button>
                ))}
              </div>
            )}
            {type === "archive" && (
              <div className="stack">
                <Pages {...item} load={(page) => open("archive", { page })} />
                {item.items.length === 0 && <p>No closed requests or stays.</p>}
                {item.items.map((row) => (
                  <Button key={row.id} onClick={() => open("detail", row)}>
                    {row.label} · {row.suffix} · {row.status} ·{" "}
                    {stamp(row.requested)}
                  </Button>
                ))}
              </div>
            )}
          </Modal>
        )}
      </main>
    </StaffShell>
  );
}
