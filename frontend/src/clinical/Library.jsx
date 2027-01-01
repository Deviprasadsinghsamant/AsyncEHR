import { useEffect, useMemo, useState } from "react";
import { choices, useCommands } from "../operations/client";
import { errorBox } from "../operations/Parts";
import { StaffShell } from "../shared/ClinicShell";
import { Button, Check, Empty, Field, Form, Modal, Tabs } from "../shared/UI";
import { api, uuid } from "../shared/api";
import { parseCodes, searchDiagnoses } from "./diagnosis";
import "../operations/operations.css";
import "../transfers/transfers.css";
import "./library.css";

const read = (action, data = {}) =>
  api("v2/library/read", { action, data, request_id: uuid() });

function Codes({ data, save }) {
  const [q, type] = useState(""),
    [form, open] = useState(""),
    [system, choose] = useState(data.systems[0]),
    [text, paste] = useState("");
  const rows = useMemo(
    () =>
      q.trim()
        ? searchDiagnoses(data.diagnoses, q, 60)
        : [...data.diagnoses]
            .sort((a, b) => a.code.localeCompare(b.code))
            .slice(0, 60),
    [q, data],
  );
  const lines = parseCodes(text);
  const close = () => {
    open("");
    paste("");
  };
  const kind = (
    <Field
      name="system"
      label="Code type"
      options={data.systems}
      value={system}
      onChange={(e) => choose(e.target.value)}
    />
  );
  return (
    <section className="card stack">
      <header>
        <h2>Diagnosis codes · {data.diagnoses.length}</h2>
        <div className="chips">
          <Button icon="plus" onClick={() => open("add")}>
            Add one
          </Button>
          <Button icon="plus" onClick={() => open("import")}>
            Add a list
          </Button>
        </div>
      </header>
      <p>
        Doctors pick from this list during a visit or a discharge. The app does
        not come with codes, so add the ones your clinic uses.
      </p>
      <Field
        name="search"
        type="search"
        label="Find by name or code"
        optional
        value={q}
        onChange={(e) => type(e.target.value)}
      />
      {!rows.length && (
        <Empty>{q ? "No matches found." : "No codes added yet."}</Empty>
      )}
      {rows.map((x) => (
        <article className="line" key={x.id}>
          <div className="grow">
            <strong>
              <span className="codeTag">{x.code}</span> {x.name}
            </strong>
            <small>{x.system}</small>
          </div>
          <Button
            aria-label={"Remove " + x.code + " " + x.name}
            onClick={() =>
              confirm("Remove " + x.code + " from future visits?") &&
              save("remove", { id: x.id })
            }
          >
            Remove
          </Button>
        </article>
      ))}
      {!q && data.diagnoses.length > rows.length && (
        <small>
          Showing the first {rows.length}. Search to find the others.
        </small>
      )}
      {data.diagnoses.some((x) => x.system === "ICD-11") && (
        <small>
          ICD-11: International Classification of Diseases, Eleventh Revision,
          World Health Organization 2019. Licensed under CC BY-ND 3.0 IGO.
        </small>
      )}
      {form === "add" && (
        <Modal title="Add a diagnosis code" close={close}>
          <Form
            label="Add code"
            submit={async (d) => {
              await save("add", d);
              close();
            }}
          >
            {kind}
            <Field name="code" label="Code" maxLength={40} autoComplete="off" />
            <Field name="name" label="Diagnosis" maxLength={200} />
            {system === "ICD-11" && (
              <Field
                name="link"
                label="WHO link of this entry · optional"
                maxLength={160}
                optional
              />
            )}
          </Form>
        </Modal>
      )}
      {form === "import" && (
        <Modal title="Add a list of codes" close={close}>
          <Form
            label={lines.length ? `Add ${lines.length} lines` : "Add lines"}
            submit={async () => {
              await save("import", { system, rows: lines });
              close();
            }}
          >
            {kind}
            <p>
              One diagnosis per line: the code, a comma, then the name. You can
              copy two columns straight from a spreadsheet. Use a list your
              clinic is allowed to use.
            </p>
            <Field
              name="lines"
              label={`Codes and names · up to ${data.limits.rows} lines at a time`}
              multi
              rows={8}
              value={text}
              onChange={(e) => paste(e.target.value)}
              placeholder={
                system === "ICD-11" ? "Code, name, WHO link" : "Code, name"
              }
            />
            {lines.length > data.limits.rows && (
              <p className="error" role="alert">
                Paste {data.limits.rows} lines or fewer at a time.
              </p>
            )}
            <small>A code that is already listed gets the new name.</small>
          </Form>
        </Modal>
      )}
    </section>
  );
}

function SetForm({ set, data, submit }) {
  const [tests, change] = useState(set?.tests || []),
    [medicines, pick] = useState(set?.medicines || []),
    [name, type] = useState(""),
    [category, choose] = useState("Laboratory"),
    [q, search] = useState("");
  const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const found = words.length
    ? data.medicines
        .filter((m) =>
          words.every((w) =>
            [m.name, m.strength, m.form].join(" ").toLowerCase().includes(w),
          ),
        )
        .slice(0, 8)
    : [];
  const label = (m) => [m.name, m.strength, m.form].filter(Boolean).join(" · ");
  const known = data.tests.find(
    (x) => x.name.toLowerCase() === name.trim().toLowerCase(),
  );
  const kind = ["Laboratory", "Imaging"].includes(known?.category)
    ? known.category
    : category;
  function addTest() {
    const value = name.trim();
    if (
      value &&
      !tests.some((x) => x.name.toLowerCase() === value.toLowerCase())
    )
      change([...tests, { name: known?.name || value, category: kind }]);
    type("");
  }
  return (
    <Form
      label="Save set"
      submit={(d) =>
        submit({
          ...(set ? { id: set.id } : {}),
          name: d.name,
          use: d.use,
          basis: d.basis,
          advice: d.advice,
          verified: !!d.verified,
          tests,
          medicines,
        })
      }
    >
      <Field
        name="name"
        label="Name"
        placeholder="Fever, first visit"
        maxLength={80}
        defaultValue={set?.name}
      />
      <Field
        name="use"
        label="When to use it · optional"
        maxLength={200}
        optional
        defaultValue={set?.use}
      />
      <fieldset className="stack setItems">
        <legend>Tests</legend>
        {tests.map((x) => (
          <div className="line" key={x.name}>
            <span className="grow">
              {x.name} · {x.category}
            </span>
            <Button
              aria-label={"Remove " + x.name}
              onClick={() => change(tests.filter((y) => y !== x))}
            >
              Remove
            </Button>
          </div>
        ))}
        <Field
          label="Test name"
          name=""
          optional
          maxLength={120}
          list="library-tests"
          autoComplete="off"
          value={name}
          onChange={(e) => type(e.target.value)}
        />
        <datalist id="library-tests">
          {data.tests.map((x) => (
            <option key={x.name} value={x.name} />
          ))}
        </datalist>
        <div className="row">
          {!known && (
            <select
              aria-label="Type of test"
              value={category}
              onChange={(e) => choose(e.target.value)}
            >
              <option>Laboratory</option>
              <option>Imaging</option>
            </select>
          )}
          <Button icon="plus" disabled={!name.trim()} onClick={addTest}>
            Add test
          </Button>
        </div>
      </fieldset>
      <fieldset className="stack setItems">
        <legend>Medicines</legend>
        {medicines.map((id) => {
          const m = data.medicines.find((x) => x.id === id);
          return (
            <div className="line" key={id}>
              <span className="grow">
                {m ? label(m) : "No longer in the clinic list. Remove it."}
              </span>
              <Button
                aria-label={"Remove " + (m?.name || "medicine")}
                onClick={() => pick(medicines.filter((x) => x !== id))}
              >
                Remove
              </Button>
            </div>
          );
        })}
        <Field
          label="Find a clinic medicine"
          name=""
          type="search"
          optional
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        {found.length > 0 && (
          <div className="results">
            {found.map((m) => (
              <Button
                key={m.id}
                disabled={medicines.includes(m.id)}
                onClick={() => {
                  pick([...medicines, m.id]);
                  search("");
                }}
              >
                {label(m)}
              </Button>
            ))}
          </div>
        )}
        <small>
          Dose and directions come from the medicine’s own preset, and the
          doctor checks them at each visit.
        </small>
      </fieldset>
      <Field
        name="advice"
        label="Advice for the patient · optional"
        multi
        optional
        maxLength={1000}
        defaultValue={set?.advice}
      />
      <Field
        name="basis"
        label="Guideline or clinic policy it follows"
        maxLength={240}
        defaultValue={set?.basis}
      />
      <Check name="verified">
        I reviewed this set for our clinic. Each patient is still assessed
        individually.
      </Check>
    </Form>
  );
}

function Sets({ data, save }) {
  const [form, open] = useState(null);
  return (
    <section className="card stack">
      <header>
        <h2>Order sets · {data.sets.length}</h2>
        <Button icon="plus" onClick={() => open({})}>
          New set
        </Button>
      </header>
      <p>
        A set holds the tests, medicines and advice your doctors usually need
        for one problem. During a visit the doctor ticks what this patient
        needs.
      </p>
      {!data.sets.length && <Empty>No order sets yet.</Empty>}
      {data.sets.map((x) => (
        <article className="line" key={x.id}>
          <div className="grow">
            <strong>{x.name}</strong>
            <small>
              {[
                x.tests.length && `${x.tests.length} tests`,
                x.medicines.length && `${x.medicines.length} medicines`,
                x.advice && "advice",
                "by " + x.author,
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </div>
          <Button onClick={() => open({ set: x })}>Edit</Button>
          <Button
            aria-label={"Remove " + x.name}
            onClick={() =>
              confirm("Remove " + x.name + "?") &&
              save("remove-set", { id: x.id })
            }
          >
            Remove
          </Button>
        </article>
      ))}
      {form && (
        <Modal
          title={form.set ? "Edit order set" : "New order set"}
          close={() => open(null)}
        >
          <SetForm
            set={form.set}
            data={data}
            submit={async (d) => {
              await save("set", d);
              open(null);
            }}
          />
        </Modal>
      )}
    </section>
  );
}

function Counts({ home }) {
  const [site, select] = useState(Object.keys(home.sites)[0] || ""),
    [month, choose] = useState(home.month),
    [items, set] = useState(),
    [error, fail] = useState("");
  useEffect(() => {
    if (!site || !month) return;
    let live = true;
    set();
    fail("");
    read("counts", { facility: site, month })
      .then((r) => live && set(r.items))
      .catch((e) => live && fail(e.message));
    return () => {
      live = false;
    };
  }, [site, month]);
  return (
    <section className="card stack">
      <h2>Most common diagnoses</h2>
      <div className="grid">
        {Object.keys(home.sites).length > 1 && (
          <Field
            name="site"
            label="Facility"
            options={choices(home.sites)}
            value={site}
            onChange={(e) => select(e.target.value)}
          />
        )}
        <Field
          name="month"
          label="Month"
          type="month"
          max={home.month}
          value={month}
          onChange={(e) => choose(e.target.value)}
        />
      </div>
      {errorBox(error)}
      {!items && !error && <p role="status">Loading…</p>}
      {items?.length === 0 && (
        <Empty>No diagnoses were signed in this month.</Empty>
      )}
      {items?.length > 0 && (
        <div className="libraryTable">
          <table>
            <thead>
              <tr>
                <th scope="col">Diagnosis</th>
                <th scope="col">Code</th>
                <th scope="col">Times signed</th>
                <th scope="col">Only suspected</th>
              </tr>
            </thead>
            <tbody>
              {items.map((x) => (
                <tr key={x.code + x.name}>
                  <th scope="row">{x.name}</th>
                  <td>{x.code || "No code"}</td>
                  <td>{x.total}</td>
                  <td>{x.suspected}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <small>
        Counts signed visits and discharges, so one patient can appear more than
        once.
      </small>
    </section>
  );
}

export default function Library() {
  const [home, set] = useState(),
    [data, load] = useState(),
    [tab, change] = useState("Diagnosis codes"),
    [error, fail] = useState(""),
    [message, note] = useState("");
  const { post } = useCommands("", "v2/library");
  const refresh = async () => load(await read("lists"));
  useEffect(() => {
    read("home")
      .then(async (h) => {
        set(h);
        if (h.editor) await refresh();
        else change("Most common");
      })
      .catch((e) => fail(e.message));
  }, []);
  async function save(action, fields) {
    note("");
    fail("");
    try {
      const r = await post(action, { ...fields, revision: data.revision });
      if (action === "import")
        note(`${r.added} added, ${r.changed} names updated.`);
      await refresh();
    } catch (e) {
      // Dialogs show their own message. Buttons on the page need it here.
      if (action.startsWith("remove")) fail(e.message);
      else throw e;
    }
  }
  return (
    <StaffShell workspace="Codes & order sets" data={home}>
      <main className="nursePage stack ops">
        <div className="pageHeading">
          <h1>Codes & order sets</h1>
        </div>
        {errorBox(error)}
        {message && (
          <p className="notice" role="status">
            {message}
          </p>
        )}
        {!home && !error && <p role="status">Loading…</p>}
        {home?.editor && (
          <Tabs
            choices={["Diagnosis codes", "Order sets", "Most common"]}
            value={tab}
            change={change}
          />
        )}
        {data && tab === "Diagnosis codes" && <Codes {...{ data, save }} />}
        {data && tab === "Order sets" && <Sets {...{ data, save }} />}
        {home && tab === "Most common" && <Counts home={home} />}
      </main>
    </StaffShell>
  );
}
