import { useEffect, useRef, useState } from "react";
import { Icon } from "../shared/Icon";

export const stages = [
  {
    icon: "calendar",
    title: "Appointments",
    heading: "Make room for walk-ins.",
    detail:
      "Publish available appointments and register walk-ins on the same schedule. Search by phone or scan a patient card, then confirm the right chart for families sharing a number.",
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
      "Reception can route patients to the right doctor. A waiting-room display shows tokens by room, and patients can check their own position on their phone.",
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
      "The treating clinician can review visits across the hospital, compare a dictated draft with their edits and check every proposed medicine or test before signing.",
    screen: "Consultation · Mira Patel",
    rows: [
      ["01", "Visit history", "Reviewed"],
      ["02", "Consultation note", "Signed"],
      ["03", "Prescription", "Ready to share"],
    ],
  },
  {
    icon: "pulse",
    title: "Diagnostics",
    heading: "Follow an order through review.",
    detail:
      "Nurses record vitals. Lab and imaging teams track orders, verify reports and route results to the clinician. The doctor decides what patients can see.",
    screen: "Orders · Mira Patel",
    rows: [
      ["01", "Vitals", "Recorded"],
      ["02", "Lab report", "Verified"],
      ["03", "Next steps", "For review"],
    ],
  },
  {
    icon: "clock",
    title: "Test booking",
    heading: "Offer a time they can keep.",
    detail:
      "Reception sees the earliest free time for each scan or test. When a day is full, the next free day comes up. Staff read it out, and nothing is booked until the patient agrees.",
    screen: "Ultrasound · Earliest times",
    rows: [
      ["Mon", "24 of 24 booked", "Full"],
      ["Tue", "09:40", "Earliest"],
      ["Tue", "Mira Patel", "Agreed"],
    ],
  },
  {
    icon: "pill",
    title: "Pharmacy",
    heading: "Sell the right batch first.",
    detail:
      "Signed prescriptions reach the counter on their own. The earliest expiry is picked first and expired stock is blocked. The bill also goes to the patient’s record.",
    screen: "Counter · Mira Patel",
    rows: [
      ["01", "Paracetamol 500 mg", "10 tablets"],
      ["02", "Batch PX21", "Exp 08/27"],
      ["03", "Bill", "Paid"],
    ],
  },
  {
    icon: "wallet",
    title: "Billing",
    heading: "Explain what’s due today.",
    detail:
      "Trace consultations and tests to their charges. Review missing prices and unbilled work before closing the day, then issue receipts for partial or full payments.",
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
      "Patients can see next steps in English or Hindi, check balances, request a change and upload a report when their clinician requests it. Clinical instructions appear in the languages provided by the care team.",
    screen: "My care · Mira Patel",
    rows: [
      ["01", "Visit summary", "Available"],
      ["02", "Prescription", "Available"],
      ["03", "Follow-up", "In 7 days"],
    ],
  },
  {
    icon: "check",
    title: "Pending actions",
    heading: "Give every follow-up an owner.",
    detail:
      "Open a personal worklist, check urgent and overdue items, then go straight to the record. A covering doctor accepts a handover before taking responsibility.",
    screen: "Pending actions · Dr Shah",
    rows: [
      ["01", "Review result", "Urgent"],
      ["02", "Referral report", "Due today"],
      ["03", "Handover", "Awaiting reply"],
    ],
  },
  {
    icon: "arrow",
    title: "Transfers",
    heading: "Send the papers with the patient.",
    detail:
      "A doctor accepts or declines a patient from another hospital and says where they should arrive. Letters list allergies and implants. Two hospitals using AsyncEHR can link and see each other’s answers.",
    screen: "Referrals & transfers",
    rows: [
      ["01", "City Hospital", "Accepted"],
      ["02", "Letter", "Signed"],
      ["03", "Patient", "On the way"],
    ],
  },
  {
    icon: "flag",
    title: "Safety registers",
    heading: "Keep problems from getting lost.",
    detail:
      "Staff record police cases, incidents, complaints and implants in one place. Managers see what still needs an answer. After a recall, search by maker and lot to find the patients.",
    screen: "Safety & feedback",
    rows: [
      ["01", "Near miss", "In review"],
      ["02", "Complaint", "Reply due"],
      ["03", "Implant recall", "2 patients"],
    ],
  },
  {
    icon: "bed",
    title: "Inpatient pilot",
    heading: "Keep the next shift informed.",
    detail:
      "Participating hospitals can rehearse admissions, bed transfers, pharmacy work and discharge follow-up. Each department opens after local review.",
    screen: "Ward census · Pilot",
    rows: [
      ["01", "Bed 04", "Occupied"],
      ["02", "Shift handover", "Accepted"],
      ["03", "Discharge", "In review"],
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
          {String(stage + 1).padStart(2, "0")} /{" "}
          {String(stages.length).padStart(2, "0")} &nbsp; · &nbsp;{" "}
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
            stage < stages.length - 1
              ? show(stage + 1)
              : close
                ? close()
                : show(0)
          }
        >
          {stage < stages.length - 1 ? "Next" : close ? "Finish" : "Restart"}{" "}
          <Icon
            name={stage === stages.length - 1 && close ? "check" : "arrow"}
          />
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
