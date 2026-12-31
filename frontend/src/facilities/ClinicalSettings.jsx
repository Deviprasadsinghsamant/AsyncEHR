import { useState, useEffect } from "react";
import { api, uuid } from "../shared/api";
import { Form, Field, Button, Check } from "../shared/UI";

export function ClinicalSettings({ data, index, facility, refresh }) {
  const [config, set] = useState(),
    [error, fail] = useState(""),
    [service, choose] = useState(""),
    [nurse, select] = useState(""),
    [message, note] = useState("");
  const [open, toggle] = useState(false);
  useEffect(() => {
    if (!open) return;
    let live = true;
    api("v2/clinical-config?facility=" + facility)
      .then((v) => {
        if (live) set(v);
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
    };
  }, [open, facility, data.revision]);
  async function save(action, fields) {
    await api("v2/clinical-config", {
      request_id: uuid(),
      action,
      data: { ...fields, revision: config.revision },
    });
    note(
      action === "publish"
        ? "Published for future visits. Open visits retain their original form."
        : "Coverage updated.",
    );
    await refresh();
  }
  const form = config?.services[service];
  const coverage = config?.coverage[nurse];
  const pack = config?.packs[service];
  const extra = config?.detailed?.[service];
  return (
    <section className="card stack">
      <header>
        <h2>Clinical forms & intake</h2>
        <Button onClick={() => toggle(!open)}>
          {open ? "Close" : "Configure"}
        </Button>
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {message && <small role="status">{message}</small>}
      {open && config && (
        <>
          <Field
            label="Consultation form"
            name="service"
            value={service}
            options={[
              { value: "", label: "Select a service" },
              ...Object.keys(config.services).map((id) => ({
                value: id,
                label: index.name(id),
              })),
            ]}
            onChange={(e) => choose(e.target.value)}
          />
          {form && (
            <>
              <strong>
                {
                  {
                    general: "General medicine",
                    dental: "Dentistry",
                    generic: form.specialtyForm
                      ? form.specialtyForm + " form"
                      : "Common outpatient form",
                    unpublished: "Private drafts only",
                  }[form.kind]
                }{" "}
                · Revision {form.revision}
              </strong>
              {form.kind !== "unpublished" && (
                <details>
                  <summary>Preview current form</summary>
                  <p>Example patient · New outpatient visit</p>
                  <small>{form.pages.join(" → ")}</small>
                  <p>
                    Chief complaint ·{" "}
                    {(form.order || Object.keys(form.fields))
                      .map((k) => form.fields[k])
                      .join(" · ") ||
                      (pack === "dental"
                        ? "Dental chart and treatment plan"
                        : "Common outpatient fields")}
                  </p>
                </details>
              )}
              {((data.staff.role === "Doctor" && pack !== "dental") ||
                (data.staff.role === "Dentist" && pack === "dental")) && (
                <Form
                  key={service + form.revision}
                  label="Publish new revision"
                  submit={(d) =>
                    save("publish", {
                      service,
                      enabled: pack === "dental" || !!d.enabled,
                      detailed: !!d.enabled && !!d.detailed,
                      voice: !!d.voice,
                      testsFirst: !!d.tests,
                      reviewDefault: !!d.reviewDefault,
                      restore: d.restore ? +d.restore : undefined,
                    })
                  }
                >
                  {pack !== "dental" && (
                    <Check
                      name="enabled"
                      required={false}
                      defaultChecked={form.kind !== "unpublished"}
                    >
                      {pack === "general"
                        ? "Enable general medicine signing for new visits"
                        : "Enable the common outpatient form for this service after local review"}
                    </Check>
                  )}
                  {extra && (
                    <>
                      <Check
                        name="detailed"
                        required={false}
                        defaultChecked={!!form.specialtyForm}
                      >
                        Add {extra.name} headings to the common form
                      </Check>
                      <small>
                        {extra.headings.join(" · ")}. These are a starting
                        draft. A doctor in this specialty should review them
                        before you publish. They stay in the clinic’s notes and
                        are not part of the patient summary.
                        {extra.private.length > 0 &&
                          " Only the doctor who writes them can open: " +
                            extra.private.join(", ") +
                            "."}
                      </small>
                    </>
                  )}
                  {pack && (
                    <Check
                      name="voice"
                      required={false}
                      defaultChecked={form.voice}
                    >
                      Allow configured voice assistance with patient permission
                    </Check>
                  )}
                  <Check
                    name="tests"
                    required={false}
                    defaultChecked={
                      form.pages.indexOf("investigations") <
                      form.pages.indexOf("prescription")
                    }
                  >
                    Show tests before medicines
                  </Check>
                  {pack === "general" && (
                    <Check
                      name="reviewDefault"
                      required={false}
                      defaultChecked={form.reviewDefault}
                    >
                      Start new visits in the general medicine follow-up
                      template
                    </Check>
                  )}
                  {form.revision > 1 && (
                    <Field
                      name="restore"
                      label="Restore a previous version for new visits"
                      optional
                      options={[
                        { value: "", label: "Use settings above" },
                        ...Array.from(
                          { length: form.revision - 1 },
                          (_, i) => i + 1,
                        ),
                      ]}
                    />
                  )}
                </Form>
              )}
            </>
          )}
          {data.allSites && (
            <>
              <h3>Nurse coverage</h3>
              <small>
                Invite nurses through the organisation console. Coverage applies
                only to selected queues. Enable intake under Services.
              </small>
              <Field
                label="Nurse"
                name="nurse"
                value={nurse}
                options={[
                  { value: "", label: "Select a nurse" },
                  ...Object.entries(config.nurses).map(([value, label]) => ({
                    value,
                    label,
                  })),
                ]}
                onChange={(e) => select(e.target.value)}
              />
              {nurse && (
                <Form
                  key={nurse + config.revision}
                  label="Save coverage"
                  submit={(d, f) =>
                    save("coverage", {
                      nurse,
                      lanes: f.getAll("lane"),
                      through: d.through,
                    })
                  }
                >
                  {data.items
                    .filter((x) => x.kind === "assignment" && x.active)
                    .map((l) => (
                      <Check
                        key={l.id}
                        name="lane"
                        value={l.id}
                        required={false}
                        defaultChecked={coverage?.lanes.includes(l.id)}
                      >
                        {index.name(l.facility)} · {index.name(l.practitioner)}{" "}
                        · {index.name(l.room)} · {index.name(l.service)}
                      </Check>
                    ))}
                  <Field
                    type="date"
                    name="through"
                    optional
                    label="Coverage through · IST"
                    min={data.today}
                    defaultValue={coverage?.through || ""}
                  />
                  <small>Clear every queue to revoke coverage.</small>
                </Form>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
