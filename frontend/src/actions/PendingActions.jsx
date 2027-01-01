import { useEffect, useRef, useState, useMemo } from "react";
import { Button, Modal } from "../shared/UI";
import { Icon } from "../shared/Icon";
import { api, portal } from "../shared/api";
import { Referrals } from "../desk/Referrals";
import {
  arrange,
  filterActions,
  localDay,
  ownerActions,
  patientActions,
} from "./model";
import { position } from "../shared/jobs";
import { goToWork } from "./target";
import "./actions.css";
import { RequestPanel, Shift } from "./Workflow";
import { PrivateReview } from "../clinical/PrivateNotes";

const periods = [
  ["all", "Open", "inbox"],
  ["urgent", "Urgent", "flag"],
  ["late", "Overdue", "clock"],
  ["today", "Due today", "calendar"],
];
const time = new Intl.DateTimeFormat("en-IN", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});
const day = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Asia/Kolkata",
});
function Due({ row: x }) {
  if (!x.day) return <span className="workUndated">No deadline</span>;
  return (
    <time dateTime={x.due} className={x.late ? "workLate" : ""}>
      {x.late ? "Overdue · " : ""}
      {x.today ? "Today" : day.format(x.at)}
      {x.due.length > 10 ? " · " + time.format(x.at) : ""}
    </time>
  );
}
const initial = { status: "all", text: "", group: "" };
export function PendingActions({
  staff,
  close,
  change,
  choices,
  localRead,
  chooseClinic,
  onTask,
}) {
  const owner = staff.role === "Owner";
  const [data, set] = useState(),
    [error, fail] = useState(""),
    [busy, wait] = useState(true),
    [filters, filter] = useState(initial),
    [selected, select] = useState(),
    [limit, show] = useState(20);
  const seq = useRef(0),
    dialog = useRef();
  async function load(cursor) {
    const n = ++seq.current;
    wait(true);
    fail("");
    try {
      let next;
      if (portal || owner) {
        const raw = await localRead();
        const today = localDay(Date.now());
        next = {
          items: owner
            ? ownerActions(raw, today)
            : patientActions(raw, choices, today),
          asOf: new Date().toISOString(),
          more: [],
        };
      } else {
        const suffix = cursor
          ? "?" +
            new URLSearchParams({
              source: cursor.source,
              before: cursor.before,
            })
          : "";
        next = await api("v2/actions" + suffix);
        if (staff.id && staff.id !== next.actor)
          throw Error("Your account changed. Reload the workspace.");
      }
      if (seq.current !== n) return;
      if (cursor) {
        const rows = new Map(data.items.map((x) => [x.key, x]));
        for (const x of next.items) if (!rows.has(x.key)) rows.set(x.key, x);
        next.items = [...rows.values()];
        next.more = [
          ...data.more.filter((c) => c.source !== cursor.source),
          ...next.more,
        ];
        next.asOf = data.asOf;
        next.workflow = data.workflow;
        next.warnings = next.more.length ? data.warnings : [];
      } else show(20);
      set(next);
    } catch (e) {
      if (seq.current === n) {
        set(null);
        fail(e.message);
      }
    } finally {
      if (seq.current === n) wait(false);
    }
  }
  useEffect(() => {
    load();
    return () => {
      seq.current++;
    };
  }, []);
  const rows = useMemo(
    () => arrange(data?.items || [], Date.parse(data?.asOf) || Date.now()),
    [data],
  );
  const groups = [...new Set(rows.map((r) => r.group))].sort();
  const visible = filterActions(rows, filters);
  function update(fields) {
    filter({ ...filters, ...fields });
    show(20);
  }
  function open(x) {
    if (["referral", "case", "delivery", "private"].includes(x.kind)) {
      select(x);
      dialog.current?.closest("dialog")?.scrollTo(0, 0);
      return;
    }
    close();
    if (portal) return change(x.tab);
    if (owner) return chooseClinic(x.clinic);
    if (onTask?.(x)) return;
    goToWork(x);
  }
  function back() {
    select(null);
    load();
  }
  return (
    <Modal title="Pending actions" close={close} className="workDialog">
      <div className="workBody" ref={dialog}>
        {selected ? (
          <>
            <div className="workToolbar">
              <Button icon="back" onClick={back}>
                All actions
              </Button>
              <b>
                {selected.kind === "referral"
                  ? "Referral"
                  : selected.kind === "delivery"
                    ? "Delivery recovery"
                    : selected.kind === "private"
                      ? "Private notes"
                      : "Patient request"}
              </b>
            </div>
            {selected.kind === "referral" ? (
              <Referrals staff={staff} focus={selected.id} refresh={back} />
            ) : selected.kind === "private" ? (
              <PrivateReview selected={selected} back={back} />
            ) : (
              <RequestPanel
                selected={selected}
                today={data.today}
                back={back}
              />
            )}
          </>
        ) : (
          <>
            <div className="workToolbar">
              <div>
                <strong>
                  {portal
                    ? "My care"
                    : owner
                      ? "Organisation"
                      : position(staff)}
                </strong>
                <small role="status">
                  {busy
                    ? "Checking assignments…"
                    : data
                      ? "Last updated " +
                        time.format(new Date(data.asOf)) +
                        " IST"
                      : "Update unavailable"}
                </small>
              </div>
              <Button icon="refresh" disabled={busy} onClick={() => load()}>
                Refresh
              </Button>
            </div>
            {error && (
              <div role="alert" className="error">
                {error}
              </div>
            )}
            {data && (
              <>
                {owner && (
                  <small>
                    Subscriptions across clinics and invitations for the
                    selected clinic.
                  </small>
                )}
                <div className="workStats" aria-label="Filter by urgency">
                  {periods.map(([key, name, icon]) => (
                    <button
                      type="button"
                      key={key}
                      className={"workStat " + key}
                      aria-pressed={filters.status === key}
                      onClick={() => update({ status: key })}
                    >
                      <Icon name={icon} />
                      <b>
                        {key === "all"
                          ? rows.length
                          : rows.filter((r) => r[key]).length}
                      </b>
                      <span>{name}</span>
                    </button>
                  ))}
                </div>
                {!portal && !owner && (
                  <Shift
                    key={data.asOf}
                    rows={rows}
                    data={data}
                    filter={update}
                    done={back}
                  />
                )}
                <div className="workTools">
                  <label>
                    <Icon name="search" />
                    <input
                      type="search"
                      aria-label="Search actions"
                      placeholder={
                        portal ? "Search actions" : "Find work, person or team"
                      }
                      value={filters.text}
                      onChange={(e) => update({ text: e.target.value })}
                    />
                  </label>
                  <select
                    aria-label="Filter by service"
                    value={filters.group}
                    onChange={(e) => update({ group: e.target.value })}
                  >
                    <option value="">All services</option>
                    {[
                      ...new Set([...groups, filters.group].filter(Boolean)),
                    ].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </div>
                <div className="workToolbar">
                  <small aria-live="polite">
                    {visible.length} matching ·{" "}
                    {{
                      handover: "Awaiting handover",
                      unassigned: "Missing owner",
                      escalated: "Escalated",
                    }[filters.status] || "Urgent first"}
                  </small>
                  {(filters.group ||
                    filters.status !== "all" ||
                    filters.text) && (
                    <button
                      type="button"
                      className="textAction"
                      onClick={() => update(initial)}
                    >
                      Clear filters
                    </button>
                  )}
                </div>
                {!!data.more.length && (
                  <section className="workPages">
                    <small>
                      Counts cover loaded items. More source pages are
                      available.
                    </small>
                    {data.more.map((c) => (
                      <Button
                        disabled={busy}
                        key={c.source}
                        onClick={() => load(c)}
                      >
                        {c.label}
                      </Button>
                    ))}
                  </section>
                )}
                <div className="workRows">
                  {visible.slice(0, limit).map((r) => (
                    <article className="workItem" key={r.key}>
                      <div className="workSummary">
                        <div className="workMeta">
                          {r.urgent && <span>Urgent</span>}
                          {r.group}
                          {r.location && " · " + r.location}
                        </div>
                        <strong>{r.title}</strong>
                        {r.subject && <div>{r.subject}</div>}
                        {r.detail && <small>{r.detail}</small>}
                      </div>
                      <div className="workWhen">
                        <Due row={r} />
                        <small>{r.owner}</small>
                      </div>
                      <Button
                        disabled={busy}
                        aria-label={"Open " + r.title + " " + (r.subject || "")}
                        onClick={() => open(r)}
                      >
                        Open <Icon name="next" />
                      </Button>
                    </article>
                  ))}
                  {!visible.length && (
                    <div className="workEmpty">
                      <Icon name={rows.length ? "search" : "done"} />
                      <strong>
                        {rows.length
                          ? "No matching actions"
                          : data.more.length || data.warnings?.length
                            ? "No actions on this page"
                            : "No pending actions"}
                      </strong>
                      <small>Refresh to check for changes.</small>
                    </div>
                  )}
                </div>
                {limit < visible.length && (
                  <Button onClick={() => show(limit + 20)}>
                    Show more ({visible.length - limit})
                  </Button>
                )}
              </>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
