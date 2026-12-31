import { site } from "../shared/paths";
import { useState } from "react";
import { api, uuid, dateText } from "../shared/api";
import { Form, Field, Check, Empty } from "../shared/UI";

function Password() {
  return (
    <Field
      type="password"
      label="Current password"
      name="password"
      autoComplete="current-password"
      maxLength={128}
    />
  );
}

export function Privacy({ p, refresh }) {
  const [message, set] = useState("");
  const volumes = Math.max(1, Math.ceil(p.timeline.length / 10));
  async function submit(action, d, form) {
    set("");
    const data = { ...d, action, version: p.version };
    form.elements.password.value = "";
    return api("portal/privacy", data);
  }
  return (
    <section className="stack">
      {message && (
        <p role="status" className="notice">
          {message}
        </p>
      )}
      <div className="grid cardPair">
        <Form
          className="card stack"
          label="Download JSON"
          submit={async (d, f, form) => {
            const data = await submit(
              "export",
              { ...d, personal: !!d.personal, page: Number(d.page) },
              form,
            );
            const url = URL.createObjectURL(
              new Blob([JSON.stringify(data, null, 2)], {
                type: "application/json",
              }),
            );
            const a = document.createElement("a");
            a.href = url;
            a.download = `my-records-${data.volume}-of-${data.volumes}.json`;
            document.body.append(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(url), 60000);
            set("Download requested. Keep your copy private.");
          }}
        >
          <h2>Take a copy of my records</h2>
          <p>
            Includes your profile, appointments, requests and released documents
            in groups of ten. Report images are separate. Save only to a trusted
            device.
          </p>
          <Field
            label="Document volume"
            name="page"
            options={Array.from({ length: volumes }, (_, i) => ({
              value: i + 1,
              label: `${i + 1} of ${volumes}`,
            }))}
          />
          <Check name="personal" required={false}>
            Include private health notes
          </Check>
          <Password />
        </Form>
        <section className="card stack">
          <h2>People with access</h2>
          {!p.delegates?.length ? (
            <Empty>No active delegates.</Empty>
          ) : (
            p.delegates.map((g) => (
              <Form
                key={g.id}
                label="Revoke access"
                submit={async (d, f, form) => {
                  await submit("withdraw", { ...d, id: g.id }, form);
                  await refresh();
                  set("Access revoked.");
                }}
              >
                <strong>
                  {g.name} · {g.scope}
                </strong>
                <small>Until {dateText(g.expires)}</small>
                <Password />
                <Check>End this person's access immediately</Check>
              </Form>
            ))
          )}
        </section>
        <Form
          className="card stack"
          label="Change password and sign out"
          submit={async (d, f, form) => {
            if (d.confirm !== d.replacement)
              throw Error("New passwords must match.");
            await submit(
              "change-password",
              { password: d.password, replacement: d.replacement },
              form,
            );
            location.replace(site("/portal"));
          }}
        >
          <h2>Change password</h2>
          <Password />
          <Field
            name="replacement"
            type="password"
            label="New password · 15 or more characters"
            minLength={15}
            maxLength={128}
            autoComplete="new-password"
          />
          <Field
            name="confirm"
            type="password"
            label="Confirm new password"
            autoComplete="new-password"
          />
        </Form>
      </div>
    </section>
  );
}

export function Contact({ p, write, issued, change = true }) {
  return (
    <>
      {change && (
        <details>
          <summary>Change verified mobile</summary>
          <Form
            label="Change mobile and end access"
            submit={async (d, f, form) => {
              await write("change-contact", { ...d, verified: true });
              issued(null);
              form.reset();
            }}
          >
            <p>
              This signs out the patient and all delegates, cancels invitations
              and removes reminder devices. Verify the patient again to restore
              their access.
            </p>
            <Field
              name="phone"
              type="tel"
              maxLength={24}
              label="New mobile · +91"
            />
            <Field name="reason" maxLength={250} label="Reason for change" />
            <Check name="verified">
              I verified the patient's identity and control of the new number.
            </Check>
          </Form>
        </details>
      )}
      {p.grants
        .filter((g) => g.needsVerification)
        .map((g) => (
          <Form
            key={g.id}
            label="Reissue invitation"
            submit={async (d) => {
              const secret = uuid().replaceAll("-", "");
              const { account } = await write("reinvite", {
                id: g.id,
                evidence: d.evidence,
                verified: true,
                secret,
              });
              issued({ account, secret });
            }}
          >
            <strong>
              Restore access for {g.name} · {g.account}
            </strong>
            <Field
              name="evidence"
              label="How was identity verified?"
              maxLength={300}
            />
            <Check>I confirmed this is the same account holder.</Check>
          </Form>
        ))}
    </>
  );
}
