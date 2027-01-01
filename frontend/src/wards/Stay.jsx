import Care from "./Care";
import { useState } from "react";
import { Button, Field, Form } from "../shared/UI";
import { choices } from "../operations/client";
import { Carried } from "../safety/Implants";
import { Patient, Identify, Handoff, personOptions, Team } from "./Forms";
import { stamp, Facts, Ledger } from "./Ledger";

function Transfer({ r, home }) {
  const targets = choices(home.wards).filter((x) => x.value !== r.ward);
  const [target, set] = useState(targets[0]?.value);
  return (
    <>
      <Field
        name="target"
        label="Receiving ward"
        options={targets}
        value={target}
        onChange={(e) => set(e.target.value)}
      />
      {r.meds && (
        <Field
          name="reconciliation"
          label="Reconcile changed orders, held doses and ward stock"
          multi
        />
      )}
      <Team home={home} ward={target} kinds={home.kinds[target]} />
      <Handoff initial={r.handover} />
    </>
  );
}
function Shift({ r, home, escalate }) {
  const roles = r.offer
    ? [r.offer.role]
    : escalate && home.staff.role !== "Nurse"
      ? ["doctor", "nurse"]
      : [home.staff.role === "Nurse" ? "nurse" : "doctor"];
  const [role, change] = useState(roles[0]);
  return (
    <>
      <Field
        name="role"
        label="Responsibility"
        options={roles}
        value={role}
        onChange={(e) => change(e.target.value)}
      />
      <Field
        key={role}
        name="to"
        label="Receiving staff"
        options={personOptions(home.teams[r.ward], role, r[role])}
      />
      <Handoff initial={r.offer?.notes || r.handover} />
    </>
  );
}
const labels = {
  accept: "Accept request",
  decline: "Decline",
  withdraw: "Withdraw request",
  hold: "Hold a bed",
  release: "Cancel hold",
  admit: "Admit patient",
  move: "Complete transfer",
  transfer: "Request transfer",
  "cancel-transfer": "Cancel transfer",
  offer: "Hand over shift",
  escalate: "Escalate duty",
  "receive-shift": "Accept responsibility",
  "decline-shift": "Decline handover",

  "approve-correction": "Approve correction",
  "reject-correction": "Reject correction",
};
export default function Stay({ home, census, r, save, reload, tab, select }) {
  const [action, choose] = useState("");
  const { staff } = home,
    { ward, beds } = census,
    me = staff.id,
    clinical = ["Doctor", "Dentist", "Nurse"].includes(staff.role),
    doctor = clinical && staff.role !== "Nurse",
    names =
      r.teamNames ||
      Object.fromEntries(
        Object.entries(home.teams[ward]).map(([id, p]) => [id, p.name]),
      );
  const tr = clinical && r.transfer,
    local = r.ward === ward,
    receiving = tr || r,
    waiting = ["Requested", "Accepted"].includes(r.status),
    current = beds.find((b) => b.id === r.bed),
    hold = r.hold,
    held = beds.find((b) => b.id === hold?.bed),
    eligible = beds.filter(
      (b) => b.state === "Available" && b.kind === receiving.kind,
    ),
    member = [r.doctor, r.nurse].includes(me);
  const actions = [];
  if (
    receiving.ward === ward &&
    receiving.status === "Requested" &&
    me === receiving.doctor
  )
    actions.push("accept", "decline");
  if (
    receiving.ward === ward &&
    receiving.status === "Accepted" &&
    [receiving.doctor, receiving.nurse].includes(me) &&
    clinical
  ) {
    if (hold) actions.push(tr ? "move" : "admit", "release");
    else if (eligible.length) actions.push("hold");
  }
  if (waiting && local && [r.requestedBy, r.doctor].includes(me))
    actions.push("withdraw");
  if (r.status === "Admitted" && local && clinical) {
    if (tr) {
      if (member) actions.push("cancel-transfer");
    } else {
      if (!r.offer && member && (!r.summary || me === r.nurse)) {
        if (!r.summary && Object.keys(home.wards).length > 1)
          actions.push("transfer");
        actions.push("offer");
      }
      if (r.offer?.to === me) actions.push("receive-shift", "decline-shift");
      if (
        (doctor && !r.summary) ||
        (me === r.nurse && (!r.offer || r.offer.role === "nurse"))
      )
        actions.push("escalate");
    }
  }
  if (local && doctor && r.correction && r.correction.proposer !== me)
    actions.push("approve-correction", "reject-correction");
  async function submit(d) {
    const data = { ...d };
    if (action === "transfer" && !current)
      throw Error("The patient has moved. Refresh the ward.");
    if (action === "hold") {
      data.minutes = Number(d.minutes);
      data.bedVersion = eligible.find((b) => b.id === d.bed).version;
    }
    if (["admit", "move"].includes(action))
      Object.assign(data, {
        bed: hold.bed,
        bedVersion: hold.version,
        sourceVersion: tr?.sourceVersion,
      });
    if (["admit", "move"].includes(action)) data.patient = r.patient.id;
    if (action === "transfer") data.sourceVersion = current.version;
    await save(action, data);
  }
  return (
    <div className="stack">
      <Patient p={r.patient} />
      {clinical && (
        <Carried
          p={r.patient}
          canAdd={r.status === "Admitted" && local && member}
          facility={home.facility}
          source={{ stay: r.id }}
          reload={reload}
        />
      )}
      <div className="wardBox stack">
        <strong>
          {r.stage || r.status} · {home.wards[r.ward]}{" "}
          {current && " · Bed " + current.name}
        </strong>
        <small>
          {r.source} {r.reference} · {stamp(r.requested)}
        </small>
        <span>
          {names[r.doctor] || "Assigned clinician"} ·{" "}
          {names[r.nurse] || "Assigned nurse"}
        </span>
        {clinical && (
          <>
            <p>{r.reason}</p>
            {r.pending && <b>Pending · {r.pending}</b>}
            <small>Bed type · {receiving.kind}</small>
          </>
        )}
        {hold && (
          <b>
            Hold {held?.name} · {names[hold.owner]} · until{" "}
            {stamp(hold.expires)}
          </b>
        )}
        {receiving.status === "Accepted" &&
          !hold &&
          receiving.ward === ward && (
            <p>
              {eligible.length
                ? "Awaiting allocation"
                : "Waitlisted · no matching bed available"}
            </p>
          )}
        {r.lastObserved && <b>Ward observation · {stamp(r.lastObserved)}</b>}
        {clinical && r.context?.lastObserved && (
          <b>Last observation · {stamp(r.context.lastObserved)}</b>
        )}
        {r.context?.orders?.map((o, i) => (
          <p key={i}>
            {o.urgent ? "Urgent · " : ""}
            {o.name} · {o.status} ·{" "}
            {typeof o.review === "string" ? o.review : ""}{" "}
            {o.updated && stamp(o.updated)}
          </p>
        ))}
      </div>
      {!!Object.keys(r.unitCases || {}).length && (
        <Button href="/hospital">
          Active hospital work · {Object.values(r.unitCases).join(", ")}
        </Button>
      )}
      {r.care && !action && (
        <Care {...{ r, home, census, save, tab, select }} />
      )}
      {r.handover && (
        <details className="wardBox">
          <summary>Current handover</summary>
          <Facts data={r.handover} />
        </details>
      )}
      {tr && (
        <div className="wardBox">
          <strong>
            {tr.fromWard} · {tr.fromBed} → {home.wards[tr.ward]} · {tr.status}
          </strong>
          <p>
            {names[tr.doctor]} · {names[tr.nurse]} · {tr.reason}
          </p>
          <p>{tr.reconciliation}</p>
          <Facts data={tr.notes} />
        </div>
      )}
      {r.offer && (
        <div className="wardBox">
          <strong>
            {r.offer.escalated ? "Escalation" : "Shift"} ·{" "}
            {names[r.offer.sender]} → {names[r.offer.to]}
          </strong>
          <p>{r.offer.reason} Awaiting acceptance</p>
          <Facts data={r.offer.notes} />
        </div>
      )}
      {!action ? (
        <div className="row">
          {r.status === "Admitted" && doctor && me === r.doctor && !tr && (
            <Button href={"/transfers#work-stay." + r.id + "."}>
              Transfer to another hospital
            </Button>
          )}
          {actions.map((x, i) => (
            <Button
              key={x}
              primary={
                !i &&
                x !== "withdraw" &&
                x !== "escalate" &&
                x !== "cancel-transfer"
              }
              onClick={() => choose(x)}
            >
              {labels[x]}
            </Button>
          ))}
        </div>
      ) : (
        <Form key={action} label={labels[action]} submit={submit}>
          <div className="row">
            <b>{labels[action]}</b>
            <Button onClick={() => choose("")}>Back</Button>
          </div>
          {[
            "withdraw",
            "decline",
            "release",
            "transfer",
            "cancel-transfer",

            "decline-shift",
            "escalate",
            "approve-correction",
            "reject-correction",
          ].includes(action) && (
            <Field name="reason" label="Reason" maxLength={500} />
          )}
          {action === "hold" && (
            <>
              <Field
                name="bed"
                label="Available bed"
                options={eligible.map((b) => ({
                  value: b.id,
                  label: b.name + " · " + b.kind,
                }))}
              />
              <Field
                name="minutes"
                label="Hold duration in minutes"
                type="number"
                defaultValue={15}
                min={1}
                max={120}
              />
            </>
          )}
          {["admit", "move"].includes(action) && <Identify />}
          {["admit", "move"].includes(action) && (
            <>
              <Field
                name="suitability"
                label="Bed suitability check"
                maxLength={240}
              />
              <Handoff initial={tr?.notes || { orders: r.pending }} />
            </>
          )}
          {action === "transfer" && <Transfer r={r} home={home} />}
          {["offer", "escalate"].includes(action) && (
            <Shift r={r} home={home} escalate={action === "escalate"} />
          )}
        </Form>
      )}
      {clinical && !action && <Ledger r={r} ward={ward} save={save} />}
    </div>
  );
}
