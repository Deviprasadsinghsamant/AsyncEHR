import { useEffect, useRef, useState } from "react";
import { Icon } from "../shared/Icon";

export const stages = [
  {
    icon: "calendar",
    title: "Appointments",
    heading: "Make room for walk-ins.",
    detail:
      "Publish the slots patients can book. At reception, add a walk-in with a name and mobile number, then see both types of visit on one schedule.",
    screen: "Today's appointments",
    rows: [
      ["09:30", "Isha Shah", "Completed"],
      ["10:00", "Mira Patel", "Checked in"],
      ["10:30", "Arun Dev", "Booked"],
    ],
  },
  {
    icon: "queue",
    title: "Live queue",
    heading: "See who needs care next.",
    detail:
      "Reception can flag a priority visit and see who is waiting. When the doctor starts a visit, the patient’s chart opens immediately.",
    screen: "Patient queue",
    rows: [
      ["A06", "Mira Patel", "In consultation"],
      ["A07", "Arun Dev", "Priority"],
      ["A08", "Neha Rao", "Waiting"],
    ],
  },
  {
    icon: "file",
    title: "Clinical records",
    heading: "Keep the visit in context.",
    detail:
      "Review prior consultations, allergies and requested reports while writing a note. Check the prescription and follow-up instructions before signing.",
    screen: "Consultation · Mira Patel",
    rows: [
      ["01", "Visit history", "Reviewed"],
      ["02", "Consultation note", "Signed"],
      ["03", "Prescription", "Ready to share"],
    ],
  },
  {
    icon: "wallet",
    title: "Billing",
    heading: "Explain what’s due today.",
    detail:
      "Turn approved items on an estimate into an invoice. Record partial payments, issue receipts and reconcile the day’s collections.",
    screen: "Invoice · Mira Patel",
    rows: [
      ["01", "Consultation", "₹800"],
      ["02", "Payment received", "₹500"],
      ["03", "Balance due", "₹300"],
    ],
  },
  {
    icon: "patients",
    title: "Patient portal",
    heading: "Stay in touch after the visit.",
    detail:
      "Patients can open the records you release, see upcoming visits and upload a report when their clinician requests it.",
    screen: "My care · Mira Patel",
    rows: [
      ["01", "Visit summary", "Available"],
      ["02", "Prescription", "Available"],
      ["03", "Follow-up", "In 7 days"],
    ],
  },
];

export function Wave() {
  return (
    <span className="wave" aria-hidden="true">
      {[
        7, 13, 8, 17, 30, 21, 12, 22, 15, 32, 42, 29, 18, 24, 12, 19, 30, 22,
        13, 9, 16, 7, 11, 6,
      ].map((h, i) => (
        <svg key={i} width="3" height={h} viewBox={`0 0 3 ${h}`}>
          <rect width="3" height={h} rx="1.5" fill="currentColor" />
        </svg>
      ))}
    </span>
  );
}

function Preview({ stage }) {
  const { rows, screen, icon } = stages[stage];
  return (
    <div className="tourPreview">
      <div className="sampleBar">
        <img src="/static/icon.svg" alt="" width="26" height="26" />
        AsyncEHR <small>Sample data</small>
      </div>
      <div className="sampleTitle">
        <Icon name={icon} />
        {screen}
      </div>
      {rows.map(([time, person, status]) => (
        <div className="sampleRow" key={time}>
          <span>{time}</span>
          <strong>{person}</strong>
          <b>{status}</b>
        </div>
      ))}
    </div>
  );
}

export function Walkthrough({ initial = 0, close }) {
  const [stage, show] = useState(initial);
  const active = stages[stage];
  return (
    <div className="walkthrough">
      <div className="stepCopy" aria-live="polite">
        <div className="overline">
          {String(stage + 1).padStart(2, "0")} / 05 &nbsp; · &nbsp;{" "}
          {active.title}
        </div>
        <h3>{active.heading}</h3>
        <p>{active.detail}</p>
      </div>
      <Preview stage={stage} />
      <div className="steps">
        <button
          className="round"
          aria-label="Previous step"
          disabled={!stage}
          onClick={() => show(stage - 1)}
        >
          <Icon name="back" />
        </button>
        <div className="dots">
          {stages.map(({ title }, i) => (
            <button
              aria-label={title}
              key={title}
              aria-current={i === stage ? "step" : undefined}
              onClick={() => show(i)}
            />
          ))}
        </div>
        <button
          className="pill solid"
          onClick={() =>
            stage < 4 ? show(stage + 1) : close ? close() : show(0)
          }
        >
          {stage < 4 ? "Next" : close ? "Finish" : "Restart"}{" "}
          <Icon name={stage === 4 && close ? "check" : "arrow"} />
        </button>
      </div>
    </div>
  );
}

export function TourDialog({ initial, close }) {
  const el = useRef(null);
  useEffect(() => {
    const modal = el.current;
    modal.showModal();
    return () => modal.close();
  }, []);
  return (
    <dialog
      ref={el}
      aria-label="AsyncEHR product tour"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="tourInner">
        <div className="dialogTop">
          <strong>Product tour</strong>
          <button className="round" onClick={close} aria-label="Close tour">
            <Icon name="close" />
          </button>
        </div>
        <Walkthrough initial={initial} close={close} />
      </div>
    </dialog>
  );
}
