import { takeTarget } from "../actions/target";
import { StaffShell } from "../shared/ClinicShell";
import { useEffect, useRef, useState } from "react";
import { api, uuid, dateText } from "../shared/api";
import { Button, Empty, Form } from "../shared/UI";
import { Avatar } from "../shared/ClinicShell";
import { Icon } from "../shared/Icon";
import TransitionReview from "./TransitionReview";
import HospitalSetup from "../wards/HospitalSetup";
import { OperationsSettings } from "../operations/OperationsSettings";
import { ClinicalQuality } from "../quality/ClinicalQuality";
import { ClinicalSettings } from "./ClinicalSettings";
import { Screens } from "./Screens";
import { Editor } from "./Editor";
import { directoryIndex, loadDirectory, labels, tabs, days } from "./directory";
import "./facilities.css";

const icons = {
  assignment: "calendar",
  service: "file",
  room: "clinic",
  specialty: "book",
  department: "clinic",
  facility: "clinic",
};
function details(row, index, day) {
  const { name, byId } = index;
  switch (row.kind) {
    case "assignment":
      return [
        name(row.practitioner),
        name(row.service) + " · " + name(row.room),
        row.weekdays.map((i) => days[i]).join(" ") +
          " · " +
          row.opens +
          "–" +
          row.closes,
        dateText(row.start) +
          (row.end ? " – " + dateText(row.end) : " onwards"),
        row.leaveFrom
          ? "Leave · " +
            dateText(row.leaveFrom) +
            " – " +
            dateText(row.leaveThrough)
          : null,
      ];
    case "service":
      return [
        row.name,
        name(row.specialty) + " · " + name(row.department),
        row.duration +
          " min · " +
          (row.fee == null
            ? "Fee unset"
            : "₹" + (row.fee / 100).toLocaleString("en-IN")) +
          (row.intake ? " · Nursing intake" : ""),
      ];
    case "practitioner": {
      const services = index
        .group("assignment")
        .filter((r) => r.practitioner === row.id && r.state === "Active")
        .map((r) => name(byId.get(r.service)?.specialty));
      return [
        row.name,
        row.role + " · " + row.id.slice(-5),
        [...new Set(services)].join(", ") ||
          "No active assignment at this site",
        row.registration
          ? row.authority +
            " · " +
            row.registration +
            (row.validThrough && row.validThrough < day ? " · Expired" : "")
          : null,
      ];
    }
    case "facility":
      return [row.name, row.timezone + " · " + row.currency];
    case "room":
      return [row.name, row.resource];
    default:
      return [row.name];
  }
}

// The proposal follows the doctors who have accounts: a chair for a dentist, a room
// for a general doctor.
const isGeneral = (index) =>
  index.group("practitioner").some((x) => x.enabled) &&
  !index.group("practitioner").some((x) => x.enabled && x.role === "Dentist");

function Setup({ data, index, initialize }) {
  const [solo, choose] = useState(true);
  const initial = index.group("assignment")[0];
  const general = isGeneral(index);
  return (
    <section className="card stack">
      <h2>
        {data.allSites
          ? "Set up " + index.name(data.primary)
          : "Directory setup pending"}
      </h2>
      {data.allSites ? (
        <Form submit={() => initialize(solo, general)} label="Create directory">
          <p>
            Choose a starting point. You can edit these settings at any time.
          </p>
          <div className="directoryOptions">
            {[true, false].map((value) => (
              <button
                type="button"
                key={String(value)}
                aria-pressed={solo === value}
                onClick={() => choose(value)}
              >
                <Icon name={value ? "calendar" : "clinic"} />
                <strong>
                  {!value
                    ? "Custom setup"
                    : general
                      ? "One-doctor clinic"
                      : "Solo dental practice"}
                </strong>
                <small>
                  {value
                    ? general
                      ? "Start with Outpatient care, Room 1 and a 15-minute consultation."
                      : "Start with Dental care, Chair 1 and a 30-minute consultation."
                    : "Start with one facility and a list of specialties. Add your own rooms, departments and services."}
                </small>
              </button>
            ))}
          </div>
          {solo && (
            <p>
              {initial
                ? index.name(initial.practitioner) +
                  " · Mon–Sat, 09:00–17:00 IST, starting today. No fee set."
                : general
                  ? "Choose each doctor's room and hours after setup."
                  : "Choose a doctor after setup. No unique active dentist was found."}
            </p>
          )}
        </Form>
      ) : (
        <p>
          A clinic administrator needs to create this directory first. Ask the
          organisation owner to grant setup access for all facilities.
        </p>
      )}
    </section>
  );
}

function DirectoryList({ data, index, facility, select, open }) {
  const [kind, pick] = useState("assignment"),
    [query, search] = useState(""),
    [showAll, include] = useState(false),
    [limit, expand] = useState(20);
  function change(next) {
    pick(next);
    search("");
    include(false);
    expand(20);
  }
  const editable =
    data.allSites ||
    (data.manage &&
      ["service", "assignment", "room", "department"].includes(kind));
  const list = index.group(kind);
  const rows = list
    .filter((r) => showAll || (r.active && r.state !== "Expired"))
    .map((row) => ({
      row,
      lines: details(row, index, data.today).filter(Boolean),
    }))
    .filter(({ lines }) =>
      lines.join(" ").toLowerCase().includes(query.trim().toLowerCase()),
    );
  const missing =
    kind === "service"
      ? ["department", "specialty"]
      : kind === "assignment"
        ? ["practitioner", "room", "service"]
        : [];
  const need = missing.find((k) => !index.options(k).length);
  const single = !data.manage && data.staff.role !== "Reception";
  return (
    <>
      <div className="directoryStats">
        {[
          [
            "practitioner",
            "Doctors",
            index.group("practitioner").filter((x) => x.active && x.enabled)
              .length,
          ],
          [
            "assignment",
            "Active assignments",
            index.group("assignment").filter((x) => x.state === "Active")
              .length,
          ],
          ["service", "Services", index.options("service").length],
          ["room", "Rooms & resources", index.options("room").length],
        ].map(([k, t, n]) => (
          <button type="button" key={k} onClick={() => change(k)}>
            <span>{t}</span>
            <strong>{n}</strong>
          </button>
        ))}
      </div>
      {!!index.uncovered.length && data.manage && (
        <div className="coverage">
          <strong>Needs a doctor</strong>
          <span>
            {index.uncovered
              .slice(0, 3)
              .map((x) => x.name)
              .join(", ")}
            {index.uncovered.length > 3
              ? " and " + (index.uncovered.length - 3) + " more"
              : ""}
          </span>
          <button type="button" onClick={() => change("assignment")}>
            Review assignments
          </button>
        </div>
      )}
      <div className="directoryPanel card">
        <nav aria-label="Directory categories">
          {Object.entries(tabs)
            .filter(
              ([k]) =>
                !single ||
                ["assignment", "service", "practitioner", "room"].includes(k),
            )
            .map(([k, t]) => (
              <button
                type="button"
                key={k}
                aria-pressed={kind === k}
                onClick={() => change(k)}
              >
                {t}
              </button>
            ))}
        </nav>
        <div className="directoryTools">
          <input
            type="search"
            aria-label={"Search " + tabs[kind]}
            value={query}
            onChange={(e) => {
              search(e.target.value);
              expand(20);
            }}
            placeholder={"Search " + tabs[kind].toLowerCase()}
          />
          <label className="check">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(e) => include(e.target.checked)}
            />
            Include inactive
          </label>
          {editable && !need && (
            <Button
              primary
              icon="plus"
              onClick={() =>
                open({ kind: kind === "practitioner" ? "invite" : kind })
              }
            >
              {kind === "practitioner"
                ? "Invite doctor"
                : "Add " + labels[kind].toLowerCase()}
            </Button>
          )}
        </div>
        {editable && need && (
          <div className="directoryNeed">
            <p>
              {need === "practitioner"
                ? "Activate a doctor account before assigning a shift."
                : "Set up " + tabs[need].toLowerCase() + " first."}
            </p>
            <Button onClick={() => change(need)}>
              View {tabs[need].toLowerCase()}
            </Button>
          </div>
        )}
        {!rows.length && (
          <Empty>
            {query
              ? "No matches. Try another name."
              : "No " + tabs[kind].toLowerCase() + " to show."}
          </Empty>
        )}
        {rows.slice(0, limit).map(({ row, lines }) => {
          const state = !row.active
            ? "Inactive"
            : row.enabled === false
              ? "Account inactive"
              : row.state || "Active";
          return (
            <article className="directoryItem" key={row.id}>
              {kind === "practitioner" ? (
                <Avatar name={row.name} />
              ) : (
                <span className="directoryIcon">
                  <Icon name={icons[kind]} />
                </span>
              )}
              <div className="directoryCopy">
                <strong>{lines[0]}</strong>
                {lines.slice(1).map((line, i) => (
                  <small key={i}>{line}</small>
                ))}
              </div>
              <span
                className={
                  "directoryState" + (state === "Active" ? " current" : "")
                }
              >
                {state}
              </span>
              <div className="directoryButtons">
                {kind === "facility" && row.active && row.id !== facility && (
                  <Button onClick={() => select(row.id)}>Open</Button>
                )}
                {editable && (
                  <>
                    {row.active && (
                      <Button
                        onClick={() => open({ kind, row })}
                        aria-label={"Edit " + lines[0]}
                        icon="edit"
                      >
                        Edit
                      </Button>
                    )}
                    {row.id !== data.primary && (
                      <Button onClick={() => open({ kind, row, toggle: true })}>
                        {row.active ? "Deactivate" : "Reactivate"}
                      </Button>
                    )}
                  </>
                )}
              </div>
            </article>
          );
        })}
        {rows.length > limit && (
          <Button onClick={() => expand(limit + 20)}>
            Show more · {rows.length - limit}
          </Button>
        )}
      </div>
    </>
  );
}

export function DirectorySettings() {
  const [data, set] = useState(null),
    [selected, select] = useState(() => takeTarget().context || ""),
    [dialog, open] = useState(null),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  const seq = useRef(0),
    pending = useRef(null);
  async function refresh() {
    const count = ++seq.current;
    lock(true);
    fail("");
    try {
      const d = await loadDirectory();
      if (seq.current === count) set(d);
    } catch (e) {
      if (seq.current === count) {
        fail(e.message);
        set(null);
      }
    } finally {
      if (seq.current === count) lock(false);
    }
  }
  useEffect(() => {
    refresh();
    return () => {
      seq.current++;
    };
  }, []);
  const facilities =
    data?.items.filter((r) => r.kind === "facility" && r.active) || [];
  const facility =
    facilities.find((r) => r.id === selected)?.id || facilities[0]?.id;
  const index = data && directoryIndex(data, facility);
  async function write(command) {
    const payload = { ...command, revision: data.revision };
    const key = JSON.stringify(payload);
    if (pending.current?.key !== key) pending.current = { key, id: uuid() };
    const result = await api("v2/directory", {
      ...payload,
      request_id: pending.current.id,
    });
    pending.current = null;
    if (command.item?.kind === "facility" && command.item.active)
      select(result.id);
    open(null);
    await refresh();
    return result;
  }
  async function invite(fields) {
    const { invite } = await api("v2/directory/invite", fields);
    open({ kind: "code", code: invite, name: fields.name });
    await refresh();
  }
  return (
    <StaffShell workspace="Team & services" data={data}>
      <main className="directoryPage stack">
        <section className="directoryHeading">
          <div>
            <h1>Team &amp; services</h1>
          </div>
          <div className="row">
            {data?.revision > 0 && facilities.length > 0 && (
              <select
                aria-label="Current facility"
                value={facility}
                onChange={(e) => select(e.target.value)}
              >
                {facilities.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            )}
            <Button disabled={busy} onClick={refresh}>
              {busy ? "Loading…" : "Refresh"}
            </Button>
          </div>
        </section>
        {data?.siteFeatures?.[facility] && (
          <details className="card">
            <summary>Facility features &amp; setup</summary>
            <p>
              Clinic access is managed by your organisation. Staff permissions
              and clinical approvals still apply. Existing care can continue.
            </p>
            <div className="stack">
              {data.featureLabels?.map((r) => (
                <div key={r.key} className="row">
                  <div className="grow">
                    <strong>{r.title}</strong>
                    {r.setup && (
                      <small style={{ display: "block" }}>{r.setup}</small>
                    )}
                  </div>
                  <span>
                    {data.siteFeatures[facility][r.key]
                      ? "Included"
                      : "Unavailable"}
                  </span>
                </div>
              ))}
            </div>
          </details>
        )}
        {data?.revision > 0 && (
          <section className="card stack">
            <header>
              <h2>Parallel outpatient care</h2>
              <strong>
                {data.pausedCare
                  ? "Paused"
                  : data.outpatientV2
                    ? "Enabled"
                    : "Single chair"}
              </strong>
            </header>
            <small>
              {data.outpatientV2
                ? "Duty assignments control booking and queue access. Changes to booked duties require a review."
                : "Finish all active visits before switching. Assign earlier bookings using Reschedule and republish online times after switching. This upgrade is one-way."}
            </small>
            {data.allSites && (
              <TransitionReview key={data.revision} today={data.today} />
            )}
            {data.allSites &&
              (data.outpatientV2 ||
                data.capabilities?.["opd.parallel"] !== false) && (
                <Button
                  disabled={busy}
                  onClick={async () => {
                    const pause = data.outpatientV2 && !data.pausedCare;
                    if (
                      !confirm(
                        pause
                          ? "Pause all outpatient queue, draft and booking changes?"
                          : data.outpatientV2
                            ? "Resume outpatient changes?"
                            : "Switch to assigned queues permanently? Existing online slots will need to be republished.",
                      )
                    )
                      return;
                    lock(true);
                    try {
                      await api("v2/directory/outpatient", {
                        revision: data.revision,
                        pause,
                      });
                      await refresh();
                    } catch (e) {
                      fail(e.message);
                      lock(false);
                    }
                  }}
                >
                  {data.outpatientV2
                    ? data.pausedCare
                      ? "Resume changes"
                      : "Pause changes"
                    : "Enable parallel care"}
                </Button>
              )}
          </section>
        )}
        {data?.outpatientV2 &&
          facility &&
          (data.manage || ["Doctor", "Dentist"].includes(data.staff.role)) && (
            <ClinicalQuality
              key={"quality" + facility + data.revision}
              {...{ data, facility }}
            />
          )}
        {data?.manage && data.outpatientV2 && facility && (
          <>
            <OperationsSettings
              key={"ops" + facility}
              facility={facility}
              refresh={refresh}
              revision={data.revision}
            />
            {data.hospitalSetup && data.primary === facility && (
              <HospitalSetup
                key={"hospital" + facility}
                facility={facility}
                revision={data.revision}
                refresh={refresh}
              />
            )}
            <ClinicalSettings
              key={"forms" + facility}
              {...{ data, index, facility, refresh }}
            />
            <Screens key={facility} {...{ data, facility, index, refresh }} />
          </>
        )}
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {data && (
          <div className="stack" inert={busy}>
            {data.revision === 0 ? (
              <Setup
                data={data}
                index={index}
                initialize={async (solo, general) => {
                  const made = await write({
                    action: "initialize",
                    solo,
                    preview: data.preview,
                  });
                  // A general doctor works from a queue, so it is ready at once.
                  if (solo && general && index.group("assignment").length) {
                    await api("v2/directory/outpatient", {
                      revision: made.revision,
                      pause: false,
                    });
                    await refresh();
                  }
                }}
              />
            ) : !facility ? (
              <Empty>
                No facility assigned. Contact your clinic administrator.
              </Empty>
            ) : (
              <DirectoryList {...{ data, index, facility, select, open }} />
            )}
          </div>
        )}
        {dialog && (
          <Editor
            key={dialog.kind}
            {...{ index, facility, dialog, invite }}
            today={data?.today}
            close={() => open(null)}
            save={(item) => write({ action: "save", item })}
          />
        )}
      </main>
    </StaffShell>
  );
}
