import { Templates } from "../treatment/Templates";
import { Protocols } from "./Protocols";
import { useMemo, useState } from "react";
import { PrescriptionFields } from "./PrescriptionFields";
import { Button, Empty, Field, Tabs, Form, Modal } from "../shared/UI";
import { money } from "../shared/api";
import { medicineIndex, searchMedicines } from "./search";
import { variant } from "./medicineFields";
import { NewItem } from "./NewItem";
export function Catalogue({
  capabilities,
  catalog,
  write,
  safe,
  refreshCatalog,
}) {
  const [preset, editPreset] = useState(null);
  const [kind, select] = useState("medicines"),
    [q, set] = useState("");
  const index = useMemo(
    () => medicineIndex(catalog?.medicines || []),
    [catalog],
  );
  if (!catalog) return <Empty>Opening catalogue…</Empty>;
  if (kind === "Treatment plans")
    return (
      <Templates
        {...{ catalog, write, safe }}
        back={() => select("medicines")}
      />
    );
  if (kind === "Rules")
    return (
      <Protocols
        {...{ catalog, write, safe }}
        back={() => select("medicines")}
      />
    );
  const med = kind === "medicines";
  const pending = catalog.medicines.filter((x) => x.pending);
  if (kind === "Review")
    return (
      <section className="card stack">
        <header>
          <h2>Review imports · {pending.length}</h2>
          <Button onClick={() => select("medicines")}>Back to catalogue</Button>
        </header>
        <p>
          Data Warehouse, NHSBSA Copyright 2026 · FOI-03775, England. These
          presentations are inactive. Check local approval, strength,
          availability and safety before activating one.
        </p>
        <Field
          name="search"
          type="search"
          label="Find a presentation"
          value={q}
          onChange={(e) => set(e.target.value)}
          optional
        />
        {pending
          .filter((x) => x.name.toLowerCase().includes(q.toLowerCase()))
          .map((x) => (
            <article className="line" key={x.id}>
              <div className="grow">
                <strong>{x.name}</strong>
                <small>
                  Rank {x.rank} · {x.items.toLocaleString("en-IN")} estimated
                  items
                </small>
              </div>
              <Button
                onClick={safe(
                  () =>
                    confirm(
                      "I verified the local product, strength and safety for " +
                        x.name +
                        ". Activate it?",
                    ) &&
                    write("catalogue-change", {
                      kind: "medicines",
                      revision: catalog.version,
                      activate: x.id,
                      verified: true,
                    }),
                )}
              >
                Review & activate
              </Button>
            </article>
          ))}
      </section>
    );
  const tests = kind === "tests";
  const items = med
    ? searchMedicines(index, q, 50)
    : (catalog[kind] || [])
        .filter(
          (i) =>
            i.active &&
            [i.name, i.category, i.alias]
              .join(" ")
              .toLowerCase()
              .includes(q.toLowerCase()),
        )
        .slice(0, 50);
  return (
    <>
      <Tabs
        choices={[
          "Medicines",
          "Procedures",
          "Tests & imaging",
          capabilities?.["care.plans"] !== false && "Treatment plans",
          pending.length > 0 && "Review",
          "Rules",
        ]}
        value={med ? "Medicines" : tests ? "Tests & imaging" : "Procedures"}
        change={(value) => {
          set("");
          select(
            value === "Tests & imaging"
              ? "tests"
              : ["Medicines", "Procedures"].includes(value)
                ? value.toLowerCase()
                : value,
          );
        }}
      />
      {preset && (
        <Modal title="Prescription preset" close={() => editPreset(null)}>
          <Form
            label="Save preset"
            submit={async (values) => {
              await write("catalogue-change", {
                kind: "medicines",
                revision: catalog.version,
                presetFor: preset.id,
                preset: values,
              });
              editPreset(null);
            }}
          >
            <strong>{variant(preset)}</strong>
            <small>
              Future prescriptions in this clinic start with these directions.
              Leave fields blank to decide at the visit. Never include patient
              details.
            </small>
            <PrescriptionFields
              medicine={preset}
              values={catalog.presets?.[preset.id]}
            />
            {catalog.presets?.[preset.id] && (
              <Button
                onClick={safe(async () => {
                  await write("catalogue-change", {
                    kind: "medicines",
                    revision: catalog.version,
                    presetFor: preset.id,
                    preset: {},
                  });
                  editPreset(null);
                })}
              >
                Remove preset
              </Button>
            )}
          </Form>
        </Modal>
      )}
      <div className="grid cardPair">
        <section className="card stack">
          <h2>
            {med
              ? "Clinic medicines"
              : tests
                ? "Tests & imaging"
                : "Clinic procedures"}
          </h2>
          <Field
            name="search"
            label="Search by name"
            type="search"
            value={q}
            onChange={(e) => set(e.target.value)}
            optional
          />
          <div className="catalogueList">
            {!items.length && (
              <Empty>{q ? "No matches found." : "No active items yet."}</Empty>
            )}
            {items.map((m) => (
              <article className="line" key={m.id}>
                <strong className="grow">
                  {med
                    ? variant(m)
                    : m.name + " · " + (tests ? m.category : money(m.price))}
                </strong>
                {med && (
                  <Button onClick={() => editPreset(m)}>
                    {catalog.presets?.[m.id] ? "Edit preset" : "Set preset"}
                  </Button>
                )}
                <Button
                  onClick={safe(
                    () =>
                      confirm("Retire this item from future use?") &&
                      write("catalogue-change", {
                        kind,
                        revision: catalog.version,
                        retire: m.id,
                      }),
                  )}
                >
                  Retire
                </Button>
              </article>
            ))}
          </div>
          <Button onClick={safe(refreshCatalog)}>Refresh catalogue</Button>
        </section>
        <section className="card stack cardForm">
          <h2>
            {med
              ? "New medicine"
              : tests
                ? "New test or scan"
                : "New procedure"}
          </h2>
          <NewItem key={kind} {...{ catalog, write, kind }} />
        </section>
      </div>
    </>
  );
}
