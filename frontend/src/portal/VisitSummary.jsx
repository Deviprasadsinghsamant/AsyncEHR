import { useState } from "react";
import { Button } from "../shared/UI";
import { Document } from "../clinical/Document";
import { MyImplants } from "../safety/ImplantCard";
import { summaryFor } from "./summary";
import "./summary.css";

const statuses = {
  "In consultation": "परामर्श जारी है",
  Waiting: "प्रतीक्षा में",
  Intake: "प्रारंभिक जाँच",
  Called: "बुलाया गया",
  Deferred: "रुका हुआ",
  Result: "जाँच का परिणाम",
  Report: "रिपोर्ट",
  Image: "चित्र",
};

export function VisitSummary({ p, staff, change, read, hi, setHindi }) {
  const [doc, show] = useState(null),
    [busy, lock] = useState(false),
    [error, fail] = useState("");
  const text = (en, hindi) => (hi ? hindi : en);
  const lang = text("en-IN", "hi-IN");
  const day = (s) =>
    new Date(s.length === 10 ? s + "T12:00:00+05:30" : s).toLocaleDateString(
      lang,
      {
        day: "numeric",
        month: "short",
        year: "numeric",
        timeZone: "Asia/Kolkata",
      },
    );
  const time = (s) =>
    new Date(s).toLocaleTimeString(lang, {
      hour: "numeric",
      minute: "2-digit",
      timeZone: "Asia/Kolkata",
    });
  const cash = (value) =>
    new Intl.NumberFormat(lang, {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 2,
    }).format(value / 100);
  const { scope } = staff;
  const {
    visit,
    next,
    goals,
    reviewDate,
    appt,
    files,
    invoices,
    requests,
    tickets,
    progress,
    balance,
    prescription,
    asOf,
    clinical,
  } = summaryFor(p, scope, hi);
  async function open(id) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      const response = await read("document", { id });
      if (!response.released || response.status !== "Issued") throw Error();
      show(response);
    } catch {
      fail(
        text(
          "This document is no longer available. Refresh your records.",
          "यह दस्तावेज़ अभी उपलब्ध नहीं है। अपने रिकॉर्ड रीफ़्रेश करें।",
        ),
      );
    } finally {
      lock(false);
    }
  }
  const to = (tab) => () => change(tab);
  const defaultStep =
    scope === "Billing"
      ? text("Review your shared invoices", "साझा किए गए बिल देखें")
      : text("Check your appointment details", "अपनी अपॉइंटमेंट की जानकारी देखें");
  const hint = requests.length
    ? text("Send the requested report", "माँगी गई रिपोर्ट भेजें")
    : next ||
      (reviewDate
        ? text("Plan your follow-up visit", "अगली मुलाकात की योजना बनाएँ")
        : appt || scope === "Billing"
          ? defaultStep
          : files.length
            ? text("View your released reports", "अपनी साझा रिपोर्ट देखें")
            : text(
                "No next step has been shared yet",
                "अभी कोई अगला कदम साझा नहीं किया गया है",
              ));
  return (
    <section
      className="visitOverview"
      lang={hi ? "hi" : "en"}
      aria-label={text("Your visit summary", "आपकी मुलाकात का सारांश")}
    >
      <div className="overviewHeading">
        <div>
          <h2>{text("Your care at a glance", "आपकी देखभाल एक नज़र में")}</h2>
          {asOf && (
            <small>
              {text("Updated", "अपडेट")} · {day(asOf)} · {time(asOf)} IST
            </small>
          )}
        </div>
        <div
          className="summaryLanguage"
          role="group"
          aria-label="Summary language / भाषा"
        >
          {[false, true].map((h) => (
            <button
              key={String(h)}
              lang={h ? "hi" : "en"}
              type="button"
              aria-pressed={hi === h}
              onClick={() => setHindi(h)}
            >
              {h ? "हिन्दी" : "English"}
            </button>
          ))}
        </div>
      </div>
      <div className="overviewTiles">
        <article className="overviewStep">
          <h3>{text("Next step", "अगला कदम")}</h3>
          <strong dir="auto">{hint}</strong>
          {requests.length > 0 && (
            <>
              <p>
                {requests[0].label} · {text("Due", "अंतिम तारीख")}{" "}
                {day(requests[0].due)}
              </p>
              <Button onClick={to("Reports")}>
                {text("Open request", "अनुरोध खोलें")}
              </Button>
            </>
          )}
          {requests.length > 0 && next && <p>{next}</p>}
          {goals && (
            <p>
              {text("Goal", "लक्ष्य")} · {goals}
            </p>
          )}
          {reviewDate && (
            <p>
              {text("Suggested review", "सुझाई गई समीक्षा")} · {day(reviewDate)}
              <small>
                {text(
                  "This is not a confirmed booking.",
                  "यह पक्की अपॉइंटमेंट नहीं है।",
                )}
              </small>
            </p>
          )}
          {visit && (
            <small>
              {visit.author} · {day(visit.at)}
            </small>
          )}
          {p.overview?.amended && (
            <p role="status">
              {text(
                "A visit summary has been amended. Check the correction in your records.",
                "मुलाकात का सारांश बदला गया है। अपने रिकॉर्ड में संशोधन देखें।",
              )}
            </p>
          )}
        </article>
        {scope !== "Billing" && (
          <article>
            <h3>{text("Next appointment", "अगली अपॉइंटमेंट")}</h3>
            <strong>
              {appt
                ? day(appt.day) + " · " + appt.time + " IST"
                : text("No upcoming appointment", "कोई आगामी अपॉइंटमेंट नहीं है")}
            </strong>
            {appt && (
              <p>
                {[
                  appt.serviceName || appt.visit,
                  appt.dentist,
                  appt.facilityName,
                  appt.roomName,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            )}
            <Button onClick={to("Appointments")}>
              {!appt &&
              scope === "Patient" &&
              p.capabilities?.["patient.booking"] !== false
                ? text("Book a visit", "अपॉइंटमेंट लें")
                : text("View appointments", "अपॉइंटमेंट देखें")}
            </Button>
          </article>
        )}
        {p.overview?.tests?.length > 0 && (
          <article>
            <h3>{text("Booked tests", "तय जाँच")}</h3>
            {p.overview.tests.map((x) => (
              <div key={x.name + x.start}>
                <strong>
                  {day(x.start + "+05:30")} · {time(x.start + "+05:30")} IST
                </strong>
                <p>
                  {x.name} · {x.room}
                </p>
                {x.position && (
                  <p>
                    {x.position === 1
                      ? text("You are next.", "अगली बारी आपकी है।")
                      : text(
                          `${x.position - 1} waiting before you.`,
                          `आपसे पहले ${x.position - 1} लोग हैं।`,
                        )}{" "}
                    <small>
                      {text(
                        "Urgent patients may go first.",
                        "ज़रूरी मरीज़ पहले जा सकते हैं।",
                      )}
                    </small>
                  </p>
                )}
                {x.arrived === false && (
                  <p>
                    {text(
                      "Tell reception when you arrive.",
                      "पहुँचने पर रिसेप्शन को बताएँ।",
                    )}
                  </p>
                )}
                {x.preparation && (
                  <small>
                    {text("Before you come", "आने से पहले")} · {x.preparation}
                  </small>
                )}
              </div>
            ))}
          </article>
        )}
        {scope === "Patient" && p.queueEnabled && (
          <article>
            <h3>{text("Queue at last update", "पिछले अपडेट पर कतार")}</h3>
            {tickets.length ? (
              tickets.map((x) => (
                <div key={x.token}>
                  <strong>
                    {text("Your token", "आपका टोकन")} {x.token} · {x.room}
                  </strong>
                  <p>
                    {text("Now serving", "वर्तमान टोकन")} {x.current || "—"} ·{" "}
                    {x.position
                      ? text("Position ", "स्थान ") + x.position
                      : hi
                        ? statuses[x.status] || x.status
                        : x.status}
                  </p>
                </div>
              ))
            ) : (
              <p>{text("No active token", "कोई सक्रिय टोकन नहीं")}</p>
            )}
            <Button onClick={to("My queue")}>
              {text("Check live queue", "वर्तमान कतार देखें")}
            </Button>
          </article>
        )}
        {clinical && (
          <article>
            <h3>{text("Shared reports", "साझा रिपोर्ट")}</h3>
            {files.length === 0 ? (
              <p>
                {text(
                  "No reports shared yet",
                  "अभी कोई रिपोर्ट साझा नहीं की गई है",
                )}
              </p>
            ) : (
              <>
                {files.slice(0, 2).map((x) => (
                  <Button key={x.id} disabled={busy} onClick={() => open(x.id)}>
                    {hi ? statuses[x.kind] : x.kind} · {day(x.at)}
                  </Button>
                ))}
                {files.length > 2 && (
                  <small>
                    {text(
                      "All reports are in the records below.",
                      "सभी रिपोर्ट नीचे रिकॉर्ड में हैं।",
                    )}
                  </small>
                )}
              </>
            )}
          </article>
        )}
        <MyImplants p={p} hi={hi} />
        {progress.length > 0 && (
          <article>
            <h3>{text("Treatment progress", "इलाज की प्रगति")}</h3>
            {progress.slice(0, 2).map((row) => (
              <div key={row.id}>
                <strong>{row.name}</strong>
                <p>
                  {row.completed} / {row.sessions.length}{" "}
                  {text("sessions completed", "सत्र पूरे हुए")}
                </p>
                <progress
                  aria-label={row.name}
                  max={row.sessions.length || 1}
                  value={row.completed}
                />
              </div>
            ))}
            <Button onClick={to("Progress")}>
              {text("View progress", "प्रगति देखें")}
            </Button>
          </article>
        )}
        {scope !== "Scheduling" && (
          <article>
            <h3>{text("Shared invoice balance", "साझा बिलों की बकाया राशि")}</h3>
            {invoices.length ? (
              <>
                <strong>{cash(balance)}</strong>
                <small>
                  {text(
                    "Only invoices shared with you are included.",
                    "केवल आपके साथ साझा किए गए बिल शामिल हैं।",
                  )}
                </small>
                <Button
                  disabled={busy}
                  onClick={() =>
                    open(
                      (invoices.find((x) => x.balance > 0) || invoices[0]).id,
                    )
                  }
                >
                  {text("View invoice", "बिल देखें")}
                </Button>
              </>
            ) : (
              <p>{text("No invoices shared", "कोई बिल साझा नहीं किया गया है")}</p>
            )}
          </article>
        )}
      </div>
      {(visit || prescription) && (
        <article className="overviewVisit">
          {visit && (
            <>
              <div className="overviewHeading">
                <div>
                  <h3>{text("Latest shared visit", "हाल की साझा मुलाकात")}</h3>
                  <strong>
                    {[visit.specialty, visit.author]
                      .filter(Boolean)
                      .join(" · ")}
                  </strong>
                  <small>
                    {day(visit.at)} · {visit.facility}
                  </small>
                </div>
                <Button disabled={busy} onClick={() => open(visit.id)}>
                  {text("Full summary", "पूरा सारांश")}
                </Button>
              </div>
              <dl>
                {Object.entries({
                  complaint: text("Reason for visit", "मुलाकात का कारण"),
                  exam: text("Examination", "जाँच"),
                  assessment: text("Assessment", "आकलन"),
                  plan: text("Plan", "योजना"),
                  tests: text("Tests", "परीक्षण"),
                  advice: text("Advice", "सलाह"),
                  followUp: text("Follow-up", "अगली मुलाकात"),
                }).map(
                  ([k, label]) =>
                    visit[k] && (
                      <div key={k}>
                        <dt>{label}</dt>
                        <dd>
                          {k === "tests" ? visit[k].join(" · ") : visit[k]}
                        </dd>
                      </div>
                    ),
                )}
              </dl>
            </>
          )}
          {prescription && (
            <Button disabled={busy} onClick={() => open(prescription.id)}>
              {text("Latest shared prescription", "हाल का साझा पर्चा")} ·{" "}
              {day(prescription.at)}
            </Button>
          )}
          <small>
            {text(
              "Clinical text appears as written by your care team.",
              "चिकित्सकीय जानकारी उसी भाषा में है जिसमें आपकी टीम ने लिखी है।",
            )}
          </small>
        </article>
      )}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {doc && <Document doc={doc} close={() => show(null)} />}
    </section>
  );
}
