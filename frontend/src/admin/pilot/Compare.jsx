import { useState } from "react";
import { Button, Field, Check, Form } from "../../shared/UI";
import { dateText, clock } from "../../shared/api";
import { Terms } from "./Pilot";

export function download(name, text, type = "text/plain") {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function studyText(r) {
  return [
    "# Outpatient pilot review",
    r.start + " to " + r.end + " (IST)",
    "",
    ...r.sites.map(
      (site, i) =>
        "Facility " +
        (i + 1) +
        " completed " +
        site.completed +
        " visits and was active on " +
        site.active +
        " of " +
        site.scheduled +
        " scheduled days.",
    ),
    "",
    r.paid +
      " of " +
      r.partners +
      " partners recorded a paid continuation agreement or renewal.",
    "",
    "A scheduled day is active when at least one outpatient visit was completed. Schedules and continuation decisions were reported by the pilot team. Visit totals include unscheduled days. These observations describe participating sites only.",
  ].join("\n");
}
export function Compare({ request, clinics, origin }) {
  const [links, publications] = useState(null);
  const url = (link) => new URL("/api/case-studies/" + link, origin).href;
  const [options, set] = useState([]),
    [pair, show] = useState(null),
    [busy, lock] = useState(false),
    [error, fail] = useState(""),
    [loaded, done] = useState(false);
  const label = (c) => clinics.find((x) => x.id === c)?.name || c;
  async function run(fn) {
    lock(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e.message);
    } finally {
      lock(false);
    }
  }
  async function load() {
    show(null);
    const data = await request("history");
    set(
      data.items.map((x) => ({
        value: x.id,
        label: [
          label(x.clinic),
          x.site,
          x.start + " – " + x.end,
          clock(x.asOf),
          x.id.slice(-5),
        ].join(" · "),
      })),
    );
    done(true);
  }
  async function compare(d) {
    show(null);
    show(await request("compare", { ids: [d.one, d.two] }));
  }
  async function permit(action, fields = {}) {
    const r = await request(action, {
      ids: pair.rows.map((x) => x.id),
      revision: pair.permission.revision,
      ...fields,
    });
    if (action === "study")
      download("pilot-case-study.md", studyText(r), "text/markdown");
    else {
      show({ ...pair, permission: r });
      publications(null);
    }
  }
  return (
    <>
      <section className="card stack">
        <div className="pilotRow">
          <h2>Compare two partners</h2>
          <Button disabled={busy} onClick={() => run(load)}>
            Load saved reviews
          </Button>
        </div>
        <small>
          Choose two different clinics for the same dates. The 30 most recent
          saved reviews are available here.
        </small>
        {loaded &&
          (options.length < 2 ? (
            <p className="notice">
              Save an activity review for each partner first.
            </p>
          ) : (
            <Form submit={compare} label="Compare partners">
              <div className="pilotGrid">
                {["one", "two"].map((name, i) => (
                  <Field
                    key={name}
                    label={"Review " + (i + 1)}
                    name={name}
                    options={options}
                    defaultValue={options[i].value}
                    onChange={() => show(null)}
                  />
                ))}
              </div>
            </Form>
          ))}
        <div className="pilotRow">
          <Button
            disabled={busy}
            onClick={() =>
              run(async () =>
                publications((await request("publications")).items),
              )
            }
          >
            Manage published links
          </Button>
          {links?.length === 0 && <small>No published links</small>}
        </div>
        {links?.map((x) => (
          <div className="pilotRow" key={x.link}>
            <span>
              {x.start} – {x.end} · {x.link.slice(-6)}
            </span>
            <Button
              disabled={busy}
              onClick={() =>
                run(() => compare({ one: x.ids[0], two: x.ids[1] }))
              }
            >
              Review sharing
            </Button>
          </div>
        ))}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </section>
      {pair && (
        <>
          <section className="card stack">
            <div className="pilotRow">
              <h2>
                {pair.blockers.length
                  ? "Before expanding"
                  : "Ready for a rollout review"}
              </h2>
              <small>
                {pair.paid}/2 paid continuations · {pair.renewed}/2 renewals
              </small>
            </div>
            {pair.blockers.map((x) => (
              <p className="notice" key={x}>
                {x}
              </p>
            ))}
            <small>
              Based on saved snapshots. Resolve delivery issues and confirm the
              lab rehearsal with the partner separately. This review never
              activates a subscription.
            </small>
          </section>
          <div className="pilotPair">
            {pair.rows.map((r, i) => (
              <section className="card stack" key={r.id}>
                <small>
                  Partner {i + 1} · {label(r.clinic)}
                </small>
                <h2>{r.site}</h2>
                <small>
                  {r.start} – {r.end} · Saved {dateText(r.asOf)} {clock(r.asOf)}{" "}
                  IST
                </small>
                <strong>
                  {r.stats.active} / {r.stats.scheduled} scheduled days active ·{" "}
                  {r.stats.completed} visits
                </strong>
                <progress max={r.stats.scheduled} value={r.stats.active} />
                <Terms row={r} />
                <small>
                  {r.stats.delivery.failed ?? "—"} clinic delivery failures ·{" "}
                  {r.stats.finance.flagged || 0} service flags
                </small>
              </section>
            ))}
          </div>
          <section className="card stack">
            <h2>Case study</h2>
            <p>
              Export a publication draft with dates, anonymous facility counts
              and the paid continuation ratio. Check that both partners permit
              this level of detail before sharing.
            </p>
            {pair.permission.allowed ? (
              <>
                <p className="notice">
                  Permission recorded · {pair.permission.references.join(" · ")}
                </p>
                {pair.permission.link ? (
                  <a
                    href={url(pair.permission.link)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {url(pair.permission.link)}
                  </a>
                ) : (
                  <small>
                    Publishing creates a link that anyone with the URL can read.
                    Download and review the draft first.
                  </small>
                )}
                <div className="pilotRow">
                  <Button
                    disabled={busy}
                    primary
                    onClick={() => run(() => permit("study"))}
                  >
                    Download case study
                  </Button>
                  {!pair.permission.link && (
                    <Button
                      disabled={busy}
                      onClick={() => {
                        if (
                          confirm(
                            "Publish the approved aggregate results to anyone with the link?",
                          )
                        )
                          run(() => permit("publish", { confirmed: true }));
                      }}
                    >
                      Publish by link
                    </Button>
                  )}
                  <Button
                    disabled={busy}
                    onClick={() => run(() => permit("withdraw"))}
                  >
                    Withdraw sharing permission
                  </Button>
                </div>
                <small>
                  Withdrawal disables the link and prevents new downloads.
                  Retrieve previously shared copies separately.
                </small>
              </>
            ) : (
              <Form
                label="Record permission"
                submit={(d) =>
                  permit("allow", { ...d, confirmed: d.confirmed === "on" })
                }
              >
                <div className="pilotGrid">
                  <Field
                    label="Partner 1 approval reference"
                    name="first"
                    maxLength={48}
                  />
                  <Field
                    label="Partner 2 approval reference"
                    name="second"
                    maxLength={48}
                  />
                </div>
                <Check name="confirmed">
                  Both partners approved this specific comparison for
                  publication.
                </Check>
              </Form>
            )}
          </section>
        </>
      )}
    </>
  );
}
