import { useState } from "react";
import { Button, Field, Check } from "../shared/UI";
import { api, uuid, demographics, money } from "../shared/api";
import { Carried } from "../safety/Implants";
import { LegalLabel } from "../safety/LegalLabel";
import { Observations } from "./Observations";

export function Banner({ p, status, reload, dirty, entry }) {
  const [error, fail] = useState("");
  async function acknowledge() {
    try {
      const item = await api("v2/intakes/" + p.encounter);
      if (item.revision !== p.intakeRevision)
        throw Error("Observations changed. Refresh and review again.");
      await api("v2/intakes/" + p.encounter + "/observations", {
        action: "acknowledge",
        request_id: uuid(),
        data: {
          patient: p.id,
          revision: item.revision,
          ticketRevision: item.ticketRevision,
        },
      });
      await reload();
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <section className="visitContext stack">
      <header>
        <div>
          <strong>
            {entry?.token} · {p.name}
          </strong>
          <small>
            {demographics(p)} · Chart {p.id.slice(-8).toUpperCase()} · Phone
            ending {p.phone.slice(-4)}
          </small>
        </div>
        <small role="status">{status}</small>
      </header>
      <small>
        {p.clinician} · {p.location} · {p.duty} · Form v{p.form.revision}
      </small>
      {p.legal?.length > 0 && <LegalLabel numbers={p.legal} />}
      <Carried
        p={p}
        canAdd
        facility={p.facility}
        source={{ encounter: p.encounter }}
        reload={reload}
      />
      <div className="row">
        <span className="grow">
          <b>Allergies</b> · {p.profile.allergies || "Not recorded"}
        </span>
        <Button onClick={reload} icon="refresh">
          Refresh clinical data
        </Button>
      </div>
      {p.referralDetails && (
        <div className="notice">
          Referred for {p.referralDetails.reason} · {p.referralDetails.request}{" "}
          · Due {p.referralDetails.due}
        </div>
      )}
      {p.intakeReason && <small>Intake bypassed · {p.intakeReason}</small>}
      {p.escalation && (
        <div role="alert" className="notice">
          Nursing escalation · Review with the care team now.
        </div>
      )}
      {(p.observations?.length > 0 || p.escalation) && (
        <details open={!!p.pending?.length || !!p.escalation}>
          <summary>Vitals & measurements · {p.observations.length}</summary>
          <Observations values={p.observations} pending={p.pending} />
          {(p.pending?.length > 0 || p.escalation) && (
            <Button primary onClick={acknowledge}>
              Acknowledge escalation
            </Button>
          )}
        </details>
      )}
      {error && (
        <div role="alert" className="error">
          {error}
        </div>
      )}
    </section>
  );
}

export function PlanFields({ p, draft, update, today }) {
  const lines = draft.estimate || [],
    referral = draft.referral;
  return (
    <section className="card stack">
      <h2>Referral & estimate</h2>
      {(p.capabilities?.["opd.referrals"] !== false || referral) && (
        <Field
          name="recipient"
          label="Refer to another clinician"
          optional
          options={[
            { value: "", label: "No referral" },
            ...p.targets.map((t) => ({ value: t.id, label: t.label })),
          ]}
          value={referral?.to || ""}
          onChange={(e) =>
            update(
              "referral",
              e.target.value
                ? {
                    to: e.target.value,
                    due: today,
                    reason: "",
                    request: "",
                    recipient: p.targets.find((t) => t.id === e.target.value)
                      ?.label,
                  }
                : null,
            )
          }
        />
      )}
      {referral && (
        <>
          {[
            ["reason", "Referral reason"],
            ["request", "Requested action"],
            ["due", "Respond by"],
          ].map(([key, label]) => (
            <Field
              key={key}
              name={key}
              label={label}
              type={key === "due" ? "date" : "text"}
              min={key === "due" ? today : undefined}
              maxLength={key === "reason" ? 1000 : 500}
              value={referral[key]}
              onChange={(e) =>
                update("referral", { ...referral, [key]: e.target.value })
              }
            />
          ))}
          <small>
            Signing sends this referral for acceptance. The patient keeps their
            existing visit.
          </small>
        </>
      )}
      <header>
        <h3>
          Estimated charges · {money(lines.reduce((s, x) => s + x.amount, 0))}
        </h3>
        <Button
          onClick={() =>
            update("estimate", [...lines, { name: "", amount: 0 }])
          }
          disabled={lines.length >= 20}
        >
          Add item
        </Button>
      </header>
      {p.tariff != null && (
        <Button
          disabled={lines.length >= 20 || lines.some((r) => r.name === p.duty)}
          onClick={() =>
            update("estimate", [...lines, { name: p.duty, amount: p.tariff }])
          }
        >
          Include consultation · {money(p.tariff)}
        </Button>
      )}
      {lines.map((r, i) => (
        <div className="grid" key={i}>
          <Field
            name="item"
            label="Service or procedure"
            maxLength={100}
            value={r.name}
            onChange={(e) =>
              update(
                "estimate",
                lines.map((l, j) =>
                  j === i ? { ...l, name: e.target.value } : l,
                ),
              )
            }
          />
          <Field
            name="amount"
            label="Estimate (₹)"
            type="number"
            min="0"
            step="0.01"
            key={lines.length + "-" + i}
            defaultValue={r.amount / 100}
            onChange={(e) =>
              update(
                "estimate",
                lines.map((l, j) =>
                  j === i
                    ? { ...l, amount: Math.round(Number(e.target.value) * 100) }
                    : l,
                ),
              )
            }
          />
          <Button
            onClick={() =>
              update(
                "estimate",
                lines.filter((_, j) => j !== i),
              )
            }
          >
            Remove
          </Button>
        </div>
      ))}
      <small>
        Estimates stay in the chart. Billing and payment remain separate.
      </small>
    </section>
  );
}

export function SummaryFields({ p, draft, update, fields }) {
  const selected =
    draft.patientFields ||
    (p.form.kind !== "dental"
      ? ["complaint", "advice", "followUp"]
      : p.form.summary);
  return (
    <section className="card stack">
      <h2>Patient summary</h2>
      <small>
        Select narrative sections to include in the printed summary and
        prescription. Medicines, tests and dental findings are included when
        entered. You decide when to release each document.
      </small>
      {p.form.summary.map((k) => (
        <Check
          key={k}
          required={false}
          checked={selected.includes(k)}
          onChange={(e) =>
            update(
              "patientFields",
              e.target.checked
                ? [...selected, k]
                : selected.filter((x) => x !== k),
            )
          }
        >
          {fields[k]}
        </Check>
      ))}
    </section>
  );
}

export function Reconcile({ p, draft, update }) {
  return (
    <section className="card stack">
      <h2>Shared chart updated</h2>
      <p>
        Compare the latest entries with this draft. Edit the draft or use the
        latest values before signing.
      </p>
      {["allergies", "history", "current"].map((k) => (
        <div key={k} className="line">
          <div className="grow">
            <strong>{k}</strong>
            <small>Latest · {p.profile[k] || "Not recorded"}</small>
            <small>Draft · {draft[k] || "Not recorded"}</small>
          </div>
          <Button onClick={() => update(k, p.profile[k] || "")}>
            Use latest
          </Button>
        </div>
      ))}
      <Button onClick={() => update("profileResolution", "reviewed")}>
        {draft.profileResolution
          ? "Review recorded"
          : "Confirm reconciled draft"}
      </Button>
    </section>
  );
}
