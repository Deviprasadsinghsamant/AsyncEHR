import { Button, Check, Form, Field, Empty } from "../shared/UI";

export function Protocols({ catalog, write, back, safe }) {
  const active = catalog.medicines.filter((m) => m.active);
  return (
    <section className="stack">
      <header>
        <h2>Clinic suggestions</h2>
        <Button onClick={back}>Back to catalogue</Button>
      </header>
      <div className="grid cardPair">
        <Form
          className="card stack"
          label="Approve suggestion"
          submit={async (d, f, form) => {
            await write("catalogue-change", {
              ...d,
              revision: catalog.version,
              kind: "protocols",
              verified: true,
            });
            form.reset();
          }}
        >
          <p>
            Set an exact assessment phrase and a medicine or investigation to
            consider. Each rule is shared with this clinic's dentists. Never
            include patient information.
          </p>
          <Field
            name="phrase"
            label="Assessment phrase"
            minLength={3}
            maxLength={120}
          />
          <Field
            name="medicine"
            label="Active medicine"
            optional
            options={[
              { value: "", label: "None" },
              ...active.map((m) => ({
                value: m.id,
                label: [m.name, m.strength, m.form, m.route]
                  .filter(Boolean)
                  .join(" · "),
              })),
            ]}
          />
          <Field
            name="category"
            label="Investigation type"
            options={["Investigation", "Laboratory", "Imaging"]}
          />
          <Field name="test" label="Investigation" optional maxLength={100} />
          <Field
            name="basis"
            label="Clinical reference or local policy"
            maxLength={240}
          />
          <Check name="verified">
            I have reviewed this suggestion for this clinic and will assess each
            patient individually.
          </Check>
        </Form>
        <section className="card stack">
          {!(catalog.protocols || []).some((x) => x.active) && (
            <Empty>No approved rules yet.</Empty>
          )}
          {catalog.protocols
            ?.filter((r) => r.active)
            .map((r) => (
              <div key={r.id} className="stack report">
                <strong>{r.phrase}</strong>
                <p>
                  {[
                    r.medicine &&
                      (active.find((m) => m.id === r.medicine)?.name ||
                        "Medicine retired"),
                    r.test && [r.category, r.test].filter(Boolean).join(" - "),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                <small>{r.basis}</small>
                <Button
                  onClick={safe(() =>
                    write("catalogue-change", {
                      kind: "protocols",
                      retire: r.id,
                      revision: catalog.version,
                    }),
                  )}
                >
                  Remove rule
                </Button>
              </div>
            ))}
        </section>
      </div>
    </section>
  );
}
