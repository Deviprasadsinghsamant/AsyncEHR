import { useEffect, useState, useRef } from "react";
import { api, uuid } from "../../shared/api";
import { Button, Field, Modal, Tabs, Form } from "../../shared/UI";
import {
  label,
  limits,
  editable,
  reason,
  ist,
  instant,
  stamp,
  changes,
} from "./model";
import "./features.css";

const all = (name, values) => [
  { value: "", label: name },
  ...Object.entries(values).map(([value, label]) => ({ value, label })),
];
function FeatureTable({ info, cfg, set, site, role }) {
  const [text, search] = useState(""),
    [filter, select] = useState("All");
  const rows = info.registry
    .map((r) => ({
      ...r,
      why: reason(info, cfg, r.key, site, role),
      override: cfg.overrides[r.key],
      excluded: cfg.facilities[site]?.includes(r.key),
    }))
    .filter(
      (r) =>
        (r.title + " " + r.group + " " + r.key)
          .toLowerCase()
          .includes(text.trim().toLowerCase()) &&
        {
          All: true,
          Enabled: !r.why,
          Blocked: !!r.why,
          Overridden: r.override || r.excluded,
          Expiring: r.override?.until,
        }[filter],
    );
  function override(key, value) {
    const overrides = { ...cfg.overrides };
    if (value) overrides[key] = value;
    else delete overrides[key];
    set({ ...cfg, overrides });
  }
  function toggle(k) {
    const disabled = new Set(cfg.facilities[site] || []);
    if (disabled.has(k)) disabled.delete(k);
    else disabled.add(k);
    set({ ...cfg, facilities: { ...cfg.facilities, [site]: [...disabled] } });
  }
  return (
    <>
      <div className="fpGrid">
        <Field
          optional
          label="Find feature"
          name="search"
          type="search"
          placeholder="Try lab or booking"
          value={text}
          onChange={(e) => search(e.target.value)}
        />
        <Field
          label="Show"
          name="filter"
          options={["All", "Enabled", "Blocked", "Overridden", "Expiring"]}
          value={filter}
          onChange={(e) => select(e.target.value)}
        />
      </div>
      <small>
        {site
          ? "Branch exclusions only narrow access. Switch to All facilities to edit clinic defaults."
          : "Use Allow or Deny for exceptions. Leave the expiry blank for a permanent change."}{" "}
        Times use IST.
      </small>
      {!rows.length && <p>No features match these filters.</p>}
      {[...new Set(rows.map((r) => r.group))].map((group) => (
        <section key={group} className="fpSection">
          <h3>{group}</h3>
          {rows
            .filter((r) => r.group === group)
            .map((r) => (
              <div className="fpRow" key={r.key}>
                <div>
                  <strong>{r.title}</strong>
                  <small>
                    Package ·{" "}
                    {info.plans[cfg.plan].includes(r.key)
                      ? "Included"
                      : "Extra"}
                  </small>
                  {r.setup && <small>{r.setup}</small>}
                </div>
                <div>
                  <span className={"fpTag" + (r.why ? " off" : "")}>
                    {r.why ? "Blocked" : "Enabled"}
                  </span>
                  <small>{r.why || "Subject to staff and setup checks"}</small>
                </div>
                {site ? (
                  r.site ? (
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={!!r.excluded}
                        onChange={() => toggle(r.key)}
                      />
                      Exclude here
                    </label>
                  ) : (
                    <small>Clinic-wide</small>
                  )
                ) : (
                  <div className="fpRule">
                    <Field
                      label="Override"
                      aria-label={r.title + " override"}
                      name={r.key}
                      options={["inherit", "allow", "deny"].map((v) => ({
                        value: v,
                        label: v[0].toUpperCase() + v.slice(1),
                      }))}
                      value={r.override?.mode || "inherit"}
                      onChange={(e) =>
                        override(
                          r.key,
                          e.target.value === "inherit"
                            ? null
                            : { ...r.override, mode: e.target.value },
                        )
                      }
                    />
                    {r.override && (
                      <Field
                        label="Until · IST"
                        optional
                        type="datetime-local"
                        name="until"
                        aria-label={r.title + " expiry"}
                        value={ist(r.override.until)}
                        onChange={(e) =>
                          override(r.key, {
                            ...r.override,
                            until: instant(e.target.value),
                          })
                        }
                      />
                    )}
                  </div>
                )}
              </div>
            ))}
        </section>
      ))}
    </>
  );
}
function Diff({ rows }) {
  return rows.length ? (
    <div className="fpSection">
      {rows.map((x, i) => (
        <div key={i} className="fpDiff">
          <strong>{x.name}</strong>
          <span>
            {x.before} → {x.after}
          </span>
        </div>
      ))}
    </div>
  ) : (
    <small>No differences in this view.</small>
  );
}

export function Features({ clinic, close }) {
  const [info, load] = useState(),
    [cfg, set] = useState(),
    [tab, page] = useState("Features"),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [message, notice] = useState("");
  const [site, scope] = useState(""),
    [role, asRole] = useState(""),
    [starts, schedule] = useState(""),
    [preview, show] = useState(),
    [entries, list] = useState(),
    [proposal, review] = useState(false),
    [reference, ref] = useState(""),
    [why, explain] = useState(""),
    [code, confirm] = useState("");
  const top = useRef(),
    request = useRef();
  const call = (action, d = {}) =>
    api("admin", { action: "features" + action, clinic: clinic.id, ...d });
  function jump() {
    top.current?.closest("dialog")?.scrollTo(0, 0);
  }
  async function run(fn) {
    wait(true);
    fail("");
    notice("");
    try {
      await fn();
    } catch (e) {
      if (e.status === 403 && e.message.includes("Sign in again"))
        load({ ...info, fresh: false });
      fail(e.message);
      jump();
    } finally {
      wait(false);
    }
  }
  function reset(data) {
    load(data);
    set(editable(data.config, data.now));
    list(null);
    review(false);
    schedule("");
    scope("");
    asRole("");
    show(null);
    ref("");
    explain("");
    confirm("");
    page("Features");
    jump();
  }
  const reload = async () => reset(await call(""));
  useEffect(() => {
    run(reload);
  }, []);
  async function history(before) {
    const data = await call("-history", { before });
    list(
      before
        ? { ...data, entries: [...entries.entries, ...data.entries] }
        : data,
    );
  }
  function restore(c, start = "", p) {
    set(editable(c, info.now));
    schedule(start);
    page("Features");
    scope("");
    asRole("");
    show(null);
    review(!!p);
    ref(p?.reference || "");
    explain(p?.reason || "");
    confirm("");
    jump();
  }
  const payload = { config: cfg, revision: info?.revision, site, role, starts };
  function check() {
    run(async () => {
      const result = await call("-preview", payload);
      load({ ...info, fresh: result.fresh });
      show(result);
      request.current = uuid();
      jump();
    });
  }
  function apply(e) {
    e.preventDefault();
    run(async () => {
      const response = await call("-apply", {
        ...payload,
        request_id: request.current,
        preview: preview.preview,
        reason: why,
        reference,
        confirm: code,
        approve: proposal,
      });
      await reload();
      notice(
        response.awaiting
          ? "Pause submitted. A different owner must approve within 24 hours."
          : starts
            ? "Scheduled for " + stamp(starts)
            : "Saved revision " + response.revision + ".",
      );
    });
  }
  return (
    <Modal
      title="Feature access"
      close={busy ? undefined : close}
      className="featureDialog"
    >
      <div className="fpBody" ref={top}>
        <header className="fpIntro">
          <div>
            <h3>{clinic.name}</h3>
            <small>
              {clinic.id} · {clinic.state.replace("_", " ")} ·{" "}
              {clinic.through ? "Through " + clinic.through : "Open term"}
            </small>
          </div>
          <Button disabled={busy} onClick={() => run(reload)}>
            Reload
          </Button>
        </header>
        {error && (
          <div role="alert" className="error">
            {error}
          </div>
        )}
        {message && (
          <div role="status" className="notice">
            {message}
          </div>
        )}
        {busy && <small role="status">Checking clinic settings…</small>}
        {info && cfg && (
          <>
            <small>
              {label(info.config.plan)} · Revision {info.revision} ·{" "}
              {Object.keys(info.sites).length} facilities{" "}
              {info.changed ? " · Changed " + stamp(info.changed) : ""}
            </small>
            {!info.fresh && (
              <Form
                label="Verify owner"
                className="fpBody notice"
                submit={async (values) => {
                  await api("admin/login", values);
                  const latest = await call("");
                  if (
                    latest.owner !== info.owner ||
                    latest.revision !== info.revision
                  ) {
                    reset(latest);
                    fail(
                      "The account or configuration changed. Review settings again.",
                    );
                  } else {
                    load(latest);
                    fail("");
                  }
                }}
              >
                <strong>Verify your account to apply changes</strong>
                <small>
                  Your edits will stay here. Verification lasts five minutes.
                </small>
                <Field
                  label="Administrator email or mobile"
                  autoCapitalize="none"
                  name="phone"
                  autoComplete="username"
                />
                <div className="fpGrid">
                  <Field
                    label="Password"
                    type="password"
                    name="password"
                    autoComplete="current-password"
                  />
                  <Field
                    label="Authenticator code"
                    name="code"
                    optional
                    autoComplete="one-time-code"
                    inputMode="numeric"
                    maxLength={6}
                  />
                </div>
              </Form>
            )}
            {preview ? (
              <form onSubmit={apply} className="fpBody">
                <h3>Review changes</h3>
                {info.parallel && reason(info, cfg, "opd.parallel") && (
                  <div className="error">
                    This clinic uses parallel outpatient queues. New bookings
                    and walk-ins will stop. Existing visits can continue.
                  </div>
                )}
                <small>
                  {stamp(starts)} · {info.sites[site] || "All facilities"} ·{" "}
                  {role || "All roles"}. The policy applies to the whole clinic.
                  Role selection only filters the preview.
                </small>
                {preview.replaces && (
                  <p className="notice">
                    This replaces the scheduled revision.
                  </p>
                )}
                {preview.approval && (
                  <p className="notice">
                    {proposal
                      ? "Confirm the pause requested by another owner."
                      : "A second owner must approve this pause. No existing work will be stopped."}
                  </p>
                )}
                {preview.errors.map((x) => (
                  <div key={x} className="error">
                    {x}
                  </div>
                ))}
                <Diff rows={changes(info, cfg)} />
                <h3>Effective access changes</h3>
                <Diff
                  rows={preview.rows
                    .filter((x) => x.before !== x.reason)
                    .map((x) => ({
                      name: info.registry.find((r) => r.key === x.key).title,
                      before: x.before || "Enabled",
                      after: x.reason || "Enabled",
                    }))}
                />
                <h3>Open work across this clinic</h3>
                <div className="fpCounts">
                  {Object.entries(preview.counts).map(([k, v]) => (
                    <div key={k}>
                      <small>{k}</small>
                      <strong>{v ?? "Unknown"}</strong>
                    </div>
                  ))}
                </div>
                <small>
                  Counts cover indexed work. Unknown means the check exceeded
                  the read limit or needs reconciliation. Review active cases
                  with the facility before changing access. Current care and
                  authorised records remain available.
                </small>
                <div className="fpGrid">
                  <Field
                    label="Change reference"
                    name="reference"
                    maxLength={80}
                    value={reference}
                    readOnly={proposal}
                    onChange={(e) => ref(e.target.value)}
                  />
                  <Field
                    label={"Type " + clinic.id + " to confirm"}
                    autoComplete="off"
                    name="confirm"
                    value={code}
                    onChange={(e) => confirm(e.target.value)}
                  />
                </div>
                <Field
                  label="Reason · exclude patient information"
                  name="reason"
                  multi
                  maxLength={300}
                  readOnly={proposal}
                  value={why}
                  onChange={(e) => explain(e.target.value)}
                />
                <footer className="fpBar">
                  <Button
                    disabled={busy}
                    onClick={() => {
                      show(null);
                      jump();
                    }}
                  >
                    Back
                  </Button>
                  <Button
                    primary
                    type="submit"
                    disabled={
                      busy ||
                      !!preview.errors.length ||
                      code !== clinic.id ||
                      !why.trim() ||
                      !reference.trim() ||
                      !info.fresh
                    }
                  >
                    {proposal
                      ? "Approve pause"
                      : preview.approval
                        ? "Submit for review"
                        : starts
                          ? "Schedule change"
                          : "Apply changes"}
                  </Button>
                </footer>
              </form>
            ) : (
              <>
                {info.scheduled && (
                  <div className="notice">
                    Scheduled for {stamp(info.scheduled.starts)}{" "}
                    <Button
                      onClick={() =>
                        restore(info.scheduled.config, info.scheduled.starts)
                      }
                    >
                      Load scheduled settings
                    </Button>
                  </div>
                )}
                {info.review && (
                  <div className="notice">
                    Pause awaiting approval · {info.review.reference} · expires{" "}
                    {stamp(info.review.expires)}{" "}
                    {!info.review.own && (
                      <Button
                        onClick={() =>
                          restore(
                            info.review.config,
                            info.review.starts,
                            info.review,
                          )
                        }
                      >
                        Review request
                      </Button>
                    )}
                  </div>
                )}
                {proposal && (
                  <div className="notice">
                    Reviewing another owner’s change.{" "}
                    <Button onClick={() => reset(info)}>Exit review</Button>
                  </div>
                )}
                <Tabs
                  choices={["Features", "Limits", "History"]}
                  value={tab}
                  change={(t) => {
                    page(t);
                    if (t === "History" && !entries) run(() => history());
                  }}
                />
                {tab === "History" ? (
                  <>
                    {!info.revision && <p>No feature changes yet.</p>}
                    {entries?.entries.map((e) => (
                      <article key={e.revision} className="fpSection fpBody">
                        <strong>
                          Revision {e.revision} · {e.reference}
                        </strong>
                        <small>
                          {stamp(e.at)} · Owner {e.actor}
                          {e.reviewer && " · Approved by " + e.reviewer}
                        </small>
                        <small>
                          Effective {stamp(e.starts)}
                          {e.replaced && " · Replaced " + stamp(e.replaced)}
                        </small>
                        <p>{e.reason}</p>
                        <Diff
                          rows={changes({ ...info, config: e.before }, e.after)}
                        />
                        <Button onClick={() => restore(e.before)}>
                          Restore previous settings for review
                        </Button>
                      </article>
                    ))}
                    {entries?.before > 0 && (
                      <Button
                        disabled={busy}
                        onClick={() => run(() => history(entries.before))}
                      >
                        Earlier revisions
                      </Button>
                    )}
                  </>
                ) : (
                  <fieldset className="fpBody" disabled={busy || proposal}>
                    {tab === "Features" ? (
                      <>
                        <div className="fpGrid">
                          <Field
                            name="package"
                            label="Package"
                            options={Object.keys(info.plans)
                              .filter(
                                (k) => k !== "legacy@1" || info.allowLegacy,
                              )
                              .map((k) => ({ value: k, label: label(k) }))}
                            value={cfg.plan}
                            onChange={(e) =>
                              set({ ...cfg, plan: e.target.value })
                            }
                          />
                          <Field
                            name="start"
                            optional
                            label="Effective from · IST"
                            type="datetime-local"
                            value={ist(starts)}
                            onChange={(e) => schedule(instant(e.target.value))}
                          />
                          <Field
                            name="facility"
                            optional
                            label="Facility"
                            options={all("All facilities", info.sites)}
                            value={site}
                            onChange={(e) => scope(e.target.value)}
                          />
                          <Field
                            name="role"
                            optional
                            label="Preview role"
                            options={all(
                              "All roles",
                              Object.fromEntries(info.roles.map((x) => [x, x])),
                            )}
                            value={role}
                            onChange={(e) => asRole(e.target.value)}
                          />
                        </div>
                        <FeatureTable {...{ info, cfg, set, site, role }} />
                      </>
                    ) : (
                      <>
                        <p>
                          Blank means no package limit. Zero blocks new usage.
                          Lower limits preserve current staff, facilities and
                          records.
                        </p>
                        {Object.entries(limits).map(([k, title]) => (
                          <div key={k} className="fpDiff">
                            <div>
                              <strong>{title}</strong>
                              <small>Current use · {info.usage[k]}</small>
                            </div>
                            <Field
                              label="Limit"
                              optional
                              name={k}
                              type="number"
                              min={0}
                              max={1000000}
                              value={cfg.limits[k] ?? ""}
                              onChange={(e) => {
                                const limits = { ...cfg.limits };
                                if (e.target.value === "") delete limits[k];
                                else limits[k] = Number(e.target.value);
                                set({ ...cfg, limits });
                              }}
                            />
                          </div>
                        ))}
                        <small>
                          AI usage counts dictation and chart review requests
                          separately, including attempted external requests.
                          Existing daily safety limits still apply.
                        </small>
                        <label className="check">
                          <input
                            type="checkbox"
                            checked={cfg.freeze}
                            onChange={() =>
                              set({ ...cfg, freeze: !cfg.freeze })
                            }
                          />
                          Pause new intake and optional services
                        </label>
                        <small>
                          Requires two owners to pause. Ongoing care, discharge
                          and signed records remain accessible.
                        </small>
                      </>
                    )}
                  </fieldset>
                )}
                {tab !== "History" && (
                  <footer className="fpBar">
                    <small>{changes(info, cfg).length} changes</small>
                    <Button disabled={busy} primary onClick={check}>
                      Preview impact
                    </Button>
                  </footer>
                )}
              </>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
