import { HospitalHistory } from "../clinical/HospitalHistory";
import { Packet } from "../interop/Exchange";
import { takeTarget } from "../actions/target";
import { StaffShell, SidebarItems } from "../shared/ClinicShell";
import { useEffect, useRef, useState } from "react";
import { Button, Form, Field, Modal } from "../shared/UI";
import { Icon } from "../shared/Icon";
import { money } from "../shared/api";
import { useCommands } from "../operations/client";
import { Facts, stamp, Pages } from "../wards/Ledger";
import { read, labels, icons, openLabels, groups, hints } from "./workflows";
import Action from "./Action";
import "../wards/wards.css";
import "./hospital.css";

function Overview({ home, choose, configure }) {
  return Object.entries(groups).map(([title, keys]) => {
    const available = keys.filter((k) => home.modules[k]);
    return available.length ? (
      <section key={title} className="stack">
        <h2>{title}</h2>
        <div className="hospitalGrid">
          {available.map((k) => {
            const m = home.modules[k];
            return (
              <article key={k}>
                <button
                  type="button"
                  className="hospitalCard"
                  onClick={() => (m.allowed ? choose(k) : configure(k))}
                >
                  <span className="hospitalMark">
                    <Icon name={icons[k]} />
                  </span>
                  <span>
                    <b>{m.name}</b>
                    <small>{m.description}</small>
                    {!m.active && <small>Intake paused</small>}
                  </span>
                  <span aria-hidden="true">›</span>
                </button>
                {home.manager && (
                  <button
                    type="button"
                    className="hospitalSetting"
                    onClick={() => configure(k)}
                  >
                    {m.allowed ? "Manage service" : "Settings only"}
                  </button>
                )}
              </article>
            );
          })}
        </div>
      </section>
    ) : null;
  });
}
const amounts = [
  "amount",
  "paid",
  "approved",
  "incoming",
  "payerRemaining",
  "patientRemaining",
];
function Summary({ item: x, list }) {
  const names = Object.fromEntries(
    Object.entries(list.team).map(([key, x]) => [key, x.name]),
  );
  const data = Object.fromEntries(
    Object.entries(x)
      .filter(
        ([k]) =>
          ![
            "booking",
            "id",
            "page",
            "fields",
            "patient",
            "version",
            "module",
            "created",
            "updated",
            "title",
            "label",
            "status",
            "suffix",
            "packet",
            "document",
          ].includes(k),
      )
      .map(([k, v]) => [
        k,
        amounts.includes(k)
          ? money(v)
          : [
                "start",
                "until",
                "arrived",
                "due",
                "started",
                "delivered",
                "observed",
                "reviewed",
                "accepted",
                "departed",
              ].includes(k)
            ? stamp(v)
            : v,
      ]),
  );
  return (
    <>
      <div className="wardPatient">
        <strong>
          {x.label || x.title} {x.suffix && " · " + x.suffix}
        </strong>
        <small>
          {x.title} · {x.status} · v{x.version}
        </small>
      </div>
      <Facts data={data} names={names} />
      {x.unavailable && (
        <p className="notice">
          Exchange unavailable. Check partner status, permission dates and
          clinic access.
        </p>
      )}
      {x.packet && x.link && (
        <Packet
          packet={x.packet}
          refresh={async () =>
            (await read("detail", "exchange", { id: x.id })).item.packet
          }
        />
      )}
      {x.packet && !x.link && x.status === "Prepared" && (
        <Field
          name="packet"
          label="Outgoing fixture · copy JSON"
          multi
          readOnly
          rows={9}
          value={JSON.stringify(x.packet, null, 2)}
        />
      )}
    </>
  );
}
function History({ module, item }) {
  const [events, set] = useState(),
    [error, fail] = useState("");
  async function fetchPage(page = -1) {
    try {
      set(await read("events", module, { id: item.id, page }));
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {!events ? (
        <Button onClick={() => fetchPage()}>Activity history</Button>
      ) : (
        <>
          <Pages {...events} load={fetchPage} />
          {events.items.map((e) => (
            <details key={e.id}>
              <summary>
                {labels[e.action]} · {e.by} · {stamp(e.at)}
              </summary>
              <p>
                {e.previous} → {e.status}
              </p>
              <Facts data={e.details} />
            </details>
          ))}
        </>
      )}
    </>
  );
}
function Panel({ module, home, list, panel, close, save }) {
  const [action, choose] = useState(panel.create ? "create" : "");
  const m = home.modules[module],
    item = panel.item;
  return (
    <Modal className="wardModal hospitalModal" title={m.name} close={close}>
      <div className="stack">
        {panel.setup ? (
          <Form
            label={m.active ? "Pause new work" : "Resume new work"}
            submit={(d) =>
              save("configure", {
                ...d,
                active: !m.active,
                version: m.revision,
              })
            }
          >
            <p>Clinical owner · {m.clinical}</p>
            <p>Operations owner · {m.operations}</p>
            <small>
              Existing cases remain accessible. Record the training and recovery
              steps before changing intake.
            </small>
            <Field
              multi
              name="training"
              label="Training record"
              defaultValue={m.training}
            />
            <Field
              multi
              name="recovery"
              label="Recovery exercise"
              defaultValue={m.recovery}
            />
          </Form>
        ) : (
          <>
            {item && <Summary item={item} list={list} />}
            {item?.patient &&
              ["Doctor", "Dentist"].includes(home.staff.role) && (
                <HospitalHistory
                  context={{ source: "hospital", module, id: item.id }}
                />
              )}
            {action ? (
              <Action
                key={action}
                {...{ module, action, item, list, staff: home.staff, save }}
                cancel={() => (item ? choose("") : close?.())}
              />
            ) : (
              <>
                <div className="row">
                  {panel.actions.map((a, i) => (
                    <Button key={a} primary={!i} onClick={() => choose(a)}>
                      {labels[a]}
                    </Button>
                  ))}
                </div>
                {!panel.actions.length && (
                  <small>No action is due for your role at this stage.</small>
                )}
                {home.staff.role !== "Reception" && (
                  <History module={module} item={item} />
                )}
              </>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
export default function Hospital() {
  const [home, setHome] = useState(),
    [module, setModule] = useState(""),
    [list, setList] = useState(),
    [panel, show] = useState(),
    [error, fail] = useState(""),
    [loading, wait] = useState(false),
    [filter, search] = useState("");
  const { post, busy } = useCommands(undefined, "v2/hospital"),
    seq = useRef(0);
  async function load(m = "", page = -1, id) {
    const request = ++seq.current;
    show(null);
    fail("");
    wait(true);
    try {
      const data = await read(m ? "list" : "home", m, { page });
      const detail = id ? await read("detail", m, { id }) : null;
      if (request !== seq.current) return;
      if (m) setList(data);
      else {
        setHome(data);
        setList(null);
      }
      if (module !== m) search("");
      setModule(m);
      show(detail);
    } catch (e) {
      if (seq.current === request) {
        fail(e.message);
        setList(null);
        setModule("");
      }
    } finally {
      if (seq.current === request) wait(false);
    }
  }
  useEffect(() => {
    const target = takeTarget();
    load().then(() => {
      if (target.kind === "hospital" && seq.current === 1)
        load(target.context, -1, target.id);
    });
    return () => {
      seq.current++;
    };
  }, []);
  async function open(id) {
    fail("");
    wait(true);
    const request = ++seq.current;
    try {
      const d = await read("detail", module, { id });
      if (seq.current === request) show(d);
    } catch (e) {
      fail(e.message);
    } finally {
      if (seq.current === request) wait(false);
    }
  }
  async function save(action, fields) {
    const result = await post(action, {
      ...fields,
      module: panel.setup || module,
      ...(panel.item ? { id: panel.item.id, version: panel.item.version } : {}),
    });
    if (panel.setup) await load();
    else await load(module, panel.create ? -1 : list.entries.page, result.id);
  }
  const m = home?.modules[module],
    items = list?.entries.items.filter((x) =>
      [x.title, x.status, x.label, x.room]
        .join(" ")
        .toLowerCase()
        .includes(filter.toLowerCase()),
    );
  return (
    <StaffShell workspace="Hospital services" data={home}>
      <main className="nursePage wardPage stack hospital">
        {home && (
          <SidebarItems
            title="Services"
            items={Object.entries(home.modules)
              .filter(([, x]) => x.allowed)
              .map(([k, x]) => [
                x.name,
                icons[k],
                () => load(k),
                k === module,
                loading,
              ])}
          />
        )}
        <section className="hospitalTitle">
          <div className="wardLine">
            <h1>{m?.name || "Hospital services"}</h1>
            <div className="row">
              {m && <Button onClick={() => load()}>All services</Button>}
              <Button
                disabled={loading}
                onClick={() => load(module, list?.entries.page)}
              >
                Refresh
              </Button>
            </div>
          </div>
        </section>
        {loading && <p role="status">Updating…</p>}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {home && !m && (
          <Overview
            home={home}
            choose={(k) => load(k)}
            configure={(setup) => show({ setup })}
          />
        )}
        {list && m && (
          <section className="wardBox stack">
            <div className="wardLine">
              <p>{hints[module]}</p>
              <small>Updated {stamp(list.asOf)} IST</small>
            </div>
            <div className="wardLine">
              <Field
                optional
                name="filter"
                type="search"
                label="Filter this page"
                value={filter}
                onChange={(e) => search(e.target.value)}
              />
              {list.entitled === false ? (
                <small>
                  Existing cases only · finish care in the list below
                </small>
              ) : list.canCreate ? (
                <Button primary onClick={() => show({ create: true })}>
                  {openLabels[module]}
                </Button>
              ) : (
                !m.active && <b>Intake paused</b>
              )}
            </div>
            {!items.length && <p>No matching records on this page.</p>}
            {items.map((x) => (
              <button
                type="button"
                key={x.id}
                className="wardEntry"
                disabled={loading}
                onClick={() => open(x.id)}
              >
                <span>
                  <b>{x.title}</b>
                  <small>{x.label || "Reference " + x.id.slice(-8)}</small>
                </span>
                <span>
                  {x.start ? stamp(x.start) : stamp(x.updated)}
                  <small>
                    {x.room ||
                      (x.due &&
                        x.status !== "Closed" &&
                        (Date.parse(x.due) <= Date.parse(list.asOf)
                          ? "Overdue"
                          : "Review") +
                          " · " +
                          stamp(x.due))}
                  </small>
                </span>
                <strong>{x.status} →</strong>
              </button>
            ))}
            <Pages {...list.entries} load={(page) => load(module, page)} />
          </section>
        )}
        {panel && (
          <Panel
            key={panel.item?.id + ":" + panel.item?.version}
            {...{ home, list, panel, save }}
            module={panel.setup || module}
            close={busy ? null : () => show(null)}
          />
        )}
      </main>
    </StaffShell>
  );
}
