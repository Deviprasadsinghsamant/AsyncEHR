import { useEffect, useRef, useState } from "react";
import { takeTarget } from "../actions/target";
import { StaffShell } from "../shared/ClinicShell";
import { Button, Empty, Field, Form, Modal, Tabs } from "../shared/UI";
import { dateText } from "../shared/api";
import { choices, useCommands } from "./client";
import { BookTest, readBookings, slotDay, slotTime } from "./BookTest";
import { errorBox } from "./Parts";
import "./operations.css";

const week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function CloseRoom({ room, today, post, close, saved }) {
  return (
    <Modal title={"Close " + room.name} close={close}>
      <Form
        label="Close room"
        submit={async (d) => {
          const result = await post("close-room", { room: room.id, ...d });
          await saved(
            result.affected
              ? `${result.affected} booked patients need a new time.`
              : "Room closed. No booked patients are affected.",
          );
        }}
      >
        <div className="grid">
          <Field
            name="from"
            label="From"
            type="date"
            min={today}
            defaultValue={today}
          />
          <Field
            name="to"
            label="Until"
            type="date"
            min={today}
            defaultValue={today}
          />
        </div>
        <Field
          name="reason"
          label="Reason"
          placeholder="Machine service"
          maxLength={200}
        />
        <small>
          Patients booked on these days stay listed until someone gives them a
          new time.
        </small>
      </Form>
    </Modal>
  );
}

function Waiting({ desk, open }) {
  const line = (r, key, detail, label) => (
    <article className="task" key={key}>
      <div>
        <b>
          {r.label} · {r.name}
        </b>
        <small className="status">{detail}</small>
      </div>
      <Button primary={r.priority === "Urgent"} onClick={() => open(r.id)}>
        {label}
      </Button>
    </article>
  );
  return (
    <>
      {desk.displaced.length > 0 && (
        <section className="card stack attention">
          <h2>Needs a new time</h2>
          {desk.displaced.map((r) =>
            line(
              r,
              "moved-" + r.id,
              [r.room, slotDay(r.start), slotTime(r.start), r.reason].join(
                " · ",
              ),
              "Change time",
            ),
          )}
        </section>
      )}
      <section className="card stack">
        <h2>Waiting for a time</h2>
        {!desk.rooms.length && (
          <Empty>
            No rooms yet. {desk.canManage ? "Add one under Rooms." : ""}
          </Empty>
        )}
        {desk.rooms.length > 0 && !desk.waiting.length && (
          <Empty>Every test has a time.</Empty>
        )}
        {desk.waiting.map((r) =>
          line(
            r,
            r.id,
            [
              r.priority,
              r.ward,
              r.requestedBy,
              "Ordered " + dateText(r.ordered),
              r.missed && "Missed " + r.missed,
              r.callBack && "Call on " + dateText(r.callBack),
              r.note,
            ]
              .filter(Boolean)
              .join(" · "),
            "Offer time",
          ),
        )}
      </section>
    </>
  );
}

function DayList({ rooms, open }) {
  return rooms.map((room) => (
    <section className="card stack" key={room.id}>
      <header>
        <div>
          <h2>{room.name}</h2>
          <small>
            {room.modality} · {room.opens} to {room.closes}
          </small>
        </div>
        <b className={room.left ? "" : "fullTag"}>
          {room.booked} of {room.limit} booked
        </b>
      </header>
      {(room.closed || !room.open) && (
        <p className="notice">
          Closed{room.closed ? " · " + room.closed : " on this day"}
        </p>
      )}
      <small>
        {room.waiting} waiting now · {room.done} done
        {room.open &&
          !room.closed &&
          ` · ${room.left || "no"} ${room.left === 1 ? "place" : "places"} left`}
        {room.open &&
          !room.closed &&
          room.kept > 0 &&
          ` · ${room.kept} kept for urgent tests`}
      </small>
      {!room.items.length && <Empty>No bookings on this day.</Empty>}
      {room.items.map((x) => (
        <article
          className={"task " + (x.position === 1 ? "nextUp" : "")}
          key={x.id}
        >
          <div>
            <b>
              {slotTime(x.start)} · {x.hidden ? "Booked" : x.label}
            </b>
            <small className="status">
              {[
                x.state === "Arrived"
                  ? x.position === 1
                    ? "Next"
                    : "Waiting, number " + x.position
                  : x.state,
                x.token && "Token " + x.token,
                x.urgent && "Urgent",
                x.hold && "Doctor must clear safety answers",
                x.name,
                x.ward,
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </div>
          {!x.hidden && x.state !== "Done" && (
            <Button onClick={() => open(x.id)}>Open</Button>
          )}
        </article>
      ))}
    </section>
  ));
}

function RoomForm({ room = {}, setup, post, saved, close }) {
  const [category, pick] = useState(room.category || "Imaging");
  const [picked, choose] = useState(room.services || []);
  const services = setup.services.filter((s) => s.category === category);
  const number = (name, label, value, extra) => (
    <Field
      name={name}
      label={label}
      type="number"
      defaultValue={value}
      {...extra}
    />
  );
  return (
    <Modal title={room.id ? "Change " + room.name : "Add a room"} close={close}>
      <Form
        label="Save room"
        submit={async (d, form) => {
          await post("room", {
            id: room.id,
            revision: setup.revision,
            name: d.name,
            category,
            modality: category === "Laboratory" ? category : d.modality,
            weekdays: form.getAll("weekday").map(Number),
            opens: d.opens,
            closes: d.closes,
            pause: d.pauseFrom ? [d.pauseFrom, d.pauseTo] : [],
            minutes: Number(d.minutes),
            limit: Number(d.limit),
            urgent: Number(d.urgent),
            services: picked,
            preparation: d.preparation,
            active: d.active !== "No",
          });
          await saved("Room saved.");
        }}
      >
        <Field
          name="name"
          label="Room or machine name"
          placeholder="MRI 1"
          defaultValue={room.name}
          maxLength={60}
        />
        <div className="grid">
          <Field
            name="category"
            label="Used for"
            value={category}
            disabled={!!room.id}
            onChange={(e) => {
              pick(e.target.value);
              choose([]);
            }}
            options={[
              { value: "Imaging", label: "Scans" },
              { value: "Laboratory", label: "Lab tests" },
            ]}
          />
          {category === "Imaging" && (
            <Field
              name="modality"
              label="Type of scan"
              defaultValue={room.modality}
              options={setup.modalities}
            />
          )}
        </div>
        <fieldset className="weekdays">
          <legend>Working days</legend>
          {week.map((name, i) => (
            <label className="check" key={name}>
              <input
                type="checkbox"
                name="weekday"
                value={i}
                defaultChecked={(room.weekdays || [0, 1, 2, 3, 4, 5]).includes(
                  i,
                )}
              />
              {name}
            </label>
          ))}
        </fieldset>
        <div className="grid">
          <Field
            name="opens"
            label="Opens"
            type="time"
            step="300"
            defaultValue={room.opens || "09:00"}
          />
          <Field
            name="closes"
            label="Closes"
            type="time"
            step="300"
            defaultValue={room.closes || "17:00"}
          />
          <Field
            name="pauseFrom"
            label="Break from"
            type="time"
            step="300"
            optional
            defaultValue={room.pause?.[0]}
          />
          <Field
            name="pauseTo"
            label="Break until"
            type="time"
            step="300"
            optional
            defaultValue={room.pause?.[1]}
          />
          {number("minutes", "Minutes for one test", room.minutes || 30, {
            min: 5,
            max: 240,
            step: 5,
          })}
          {number("limit", "Most tests in a day", room.limit || 10, {
            min: 1,
            max: 300,
          })}
          {number("urgent", "Places kept for urgent", room.urgent ?? 1, {
            min: 0,
            max: 299,
          })}
        </div>
        <Field
          name="preparation"
          label="How the patient should prepare"
          multi
          optional
          defaultValue={room.preparation}
          maxLength={500}
        />
        {services.length > 0 && (
          <fieldset className="stack">
            <legend>Tests done here</legend>
            <small>Leave all unticked if this room does every one.</small>
            {services.map((s) => (
              <label className="check" key={s.code}>
                <input
                  type="checkbox"
                  checked={picked.includes(s.code)}
                  onChange={(e) =>
                    choose(
                      e.target.checked
                        ? [...picked, s.code]
                        : picked.filter((x) => x !== s.code),
                    )
                  }
                />
                {s.name}
              </label>
            ))}
          </fieldset>
        )}
        {room.id && (
          <Field
            name="active"
            label="In use"
            defaultValue={room.active ? "Yes" : "No"}
            options={["Yes", "No"]}
          />
        )}
      </Form>
    </Modal>
  );
}

function Rooms({ facility, today, desk, post, reload }) {
  const [setup, set] = useState(),
    [error, fail] = useState(""),
    [edit, open] = useState(),
    [note, say] = useState("");
  async function load() {
    try {
      set(await readBookings("setup", { facility }));
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    if (desk.canManage) load();
  }, []);
  async function saved(message) {
    open(null);
    say(message);
    if (desk.canManage) await load();
    await reload();
  }
  const rooms = setup?.rooms || desk.rooms;
  return (
    <section className="card stack">
      <header>
        <h2>Rooms and daily limits</h2>
        {setup && (
          <Button icon="plus" onClick={() => open({ form: true })}>
            Add room
          </Button>
        )}
      </header>
      {errorBox(error)}
      {note && (
        <p className="notice" role="status">
          {note}
        </p>
      )}
      {!rooms.length && <Empty>No rooms yet.</Empty>}
      {rooms.map((r) => (
        <article className="task" key={r.id}>
          <div>
            <b>
              {r.name}
              {r.active === false && " · Not in use"}
            </b>
            <small>
              {r.limit
                ? [
                    r.modality,
                    r.limit + " a day",
                    r.urgent + " kept for urgent",
                    r.minutes + " min each",
                    r.opens + " to " + r.closes,
                    r.weekdays.map((d) => week[d]).join(", "),
                  ].join(" · ")
                : r.modality}
            </small>
            {Object.entries(r.closed || {})
              .sort()
              .map(([day, reason]) => (
                <small key={day}>
                  Closed {dateText(day)} · {reason}{" "}
                  <button
                    type="button"
                    className="textAction"
                    onClick={async () => {
                      try {
                        await post("open-room", { room: r.id, from: day });
                        await saved(
                          "Room open again on " + dateText(day) + ".",
                        );
                      } catch (e) {
                        fail(e.message);
                      }
                    }}
                  >
                    Open again
                  </button>
                </small>
              ))}
          </div>
          <div className="chips">
            {setup && (
              <Button onClick={() => open({ form: true, room: r })}>
                Change
              </Button>
            )}
            <Button onClick={() => open({ room: r })}>Close days</Button>
          </div>
        </article>
      ))}
      {edit?.form && setup && (
        <RoomForm
          room={edit.room}
          {...{ setup, post, saved }}
          close={() => open(null)}
        />
      )}
      {edit && !edit.form && (
        <CloseRoom
          room={edit.room}
          {...{ today, post, saved }}
          close={() => open(null)}
        />
      )}
    </section>
  );
}

function Facility({ facility, home }) {
  const { post } = useCommands(facility, "v2/bookings");
  const [desk, set] = useState(),
    [list, setList] = useState(),
    [tab, change] = useState("To book"),
    [day, pick] = useState(home.today),
    [error, fail] = useState(""),
    [order, open] = useState("");
  const seq = useRef(0);
  async function load(date = day) {
    const n = ++seq.current;
    fail("");
    try {
      const [next, found] = await Promise.all([
        readBookings("desk", { facility }),
        readBookings("day", { facility, day: date }),
      ]);
      if (n !== seq.current) return;
      set(next);
      setList(found);
    } catch (e) {
      if (n === seq.current) fail(e.message);
    }
  }
  useEffect(() => {
    load();
    return () => {
      seq.current++;
    };
  }, []);
  const staff = home.staff.role;
  return (
    <>
      <div className="row">
        <Tabs
          choices={[
            "To book",
            "Day list",
            desk && (desk.canClose || desk.canManage) && "Rooms",
          ]}
          value={tab}
          change={change}
        />
        <Button icon="refresh" onClick={() => load()}>
          Refresh
        </Button>
      </div>
      {errorBox(error)}
      {!desk && !error && <p role="status">Loading tests…</p>}
      {desk && tab === "To book" && <Waiting desk={desk} open={open} />}
      {desk && tab === "Day list" && (
        <>
          <Field
            name="day"
            label="Day"
            type="date"
            value={day}
            onChange={(e) => {
              if (!e.target.value) return;
              pick(e.target.value);
              load(e.target.value);
            }}
          />
          {list && !list.rooms.length && <Empty>No rooms yet.</Empty>}
          {list && <DayList rooms={list.rooms} open={open} />}
        </>
      )}
      {desk && tab === "Rooms" && (
        <Rooms
          {...{ facility, desk, post }}
          today={home.today}
          reload={() => load()}
        />
      )}
      {order && (
        <BookTest
          key={order}
          facility={facility}
          id={order}
          urgentDesk={staff !== "Reception"}
          close={() => open("")}
          done={() => load()}
        />
      )}
    </>
  );
}

function Setup({ facility, today }) {
  const { post } = useCommands(facility, "v2/bookings");
  return (
    <Rooms
      {...{ facility, today, post }}
      desk={{ canManage: true, rooms: [] }}
      reload={async () => {}}
    />
  );
}

export default function Bookings() {
  const [target] = useState(takeTarget);
  const [home, set] = useState(),
    [site, select] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    readBookings("home")
      .then((h) => {
        set(h);
        select(
          Object.hasOwn(h.sites, target.id)
            ? target.id
            : Object.keys(h.sites)[0] || "",
        );
      })
      .catch((e) => fail(e.message));
  }, []);
  const books = [
    "Reception",
    "Dentist",
    "Doctor",
    "Lab operator",
    "Imaging operator",
  ].includes(home?.staff.role);
  return (
    <StaffShell workspace="Tests & scans" data={home}>
      <main className="nursePage stack ops">
        <div className="pageHeading">
          <h1>Tests & scans</h1>
          {home && Object.keys(home.sites).length > 1 && (
            <Field
              name="facility"
              label="Facility"
              options={choices(home.sites)}
              value={site}
              onChange={(e) => select(e.target.value)}
            />
          )}
        </div>
        {errorBox(error)}
        {site &&
          (books ? (
            <Facility key={site} facility={site} home={home} />
          ) : (
            <Setup key={site} facility={site} today={home.today} />
          ))}
      </main>
    </StaffShell>
  );
}
