import { site } from "./paths";
import { demographics } from "./api";
import { useEffect, useState } from "react";
import { Brand, Button, Modal, Field, Form, Empty } from "./UI";
import { useReminderControls, logout } from "./Push";
import { Icon } from "./Icon";
import { act, dateText, portal } from "./api";

import {
  deskPages,
  recordsPages,
  destination,
  staffCanOpen,
} from "./navigation";
const personal = {
  "My records": "book",
  "My queue": "queue",
  Progress: "pulse",
  Reports: "file",
  Privacy: "lock",
  Appointments: "calendar",
  Requests: "inbox",
  "Private notes": "edit",
};
const icons = { ...deskPages, ...recordsPages, ...personal };
export function Avatar({ name = "" }) {
  const words = name
    .replace(/^Dr\.?\s+/i, "")
    .trim()
    .split(/\s+/);
  const initials = words[0]?.[0] + (words.length > 1 ? words.at(-1)[0] : "");
  return (
    <span
      aria-hidden="true"
      className={"avatar tone" + ((name.charCodeAt(0) + name.length) % 5)}
    >
      {initials.toUpperCase()}
    </span>
  );
}
function Search({ close, onChart }) {
  const [results, set] = useState();
  return (
    <Modal title="Find a patient" close={close}>
      <Form
        label="Search patients"
        submit={async (d) => {
          set();
          set((await act("lookup", d)).people);
        }}
      >
        <Field
          autoFocus
          type="tel"
          name="phone"
          label="Mobile number"
          placeholder="Enter a 10-digit number"
          maxLength={24}
        />
      </Form>
      {results?.length === 0 && (
        <Empty>No patients found for this number.</Empty>
      )}
      {results?.map((x) => (
        <article className="line" key={x.id}>
          <Avatar name={x.name} />
          <div className="grow">
            <strong>{x.name}</strong>
            <small>{demographics(x)}</small>
          </div>
          <Button
            href={onChart ? undefined : "/care#record-" + x.id}
            onClick={
              onChart
                ? () => {
                    close();
                    onChart(x.id);
                  }
                : undefined
            }
          >
            Open chart
          </Button>
        </article>
      ))}
    </Modal>
  );
}

export function ClinicShell({
  onChart,
  readingChart = false,
  staff,
  clinic,
  demo,
  active,
  change,
  desk,
  choices,
  due = 0,
  children,
}) {
  const [panel, setPanel] = useState("");
  const close = () => setPanel("");
  const reminderControls = useReminderControls(staff);
  const assigned = staff.role === "Doctor";
  const doctor = staff.role === "Dentist";
  useEffect(() => {
    const onKey = (e) => {
      if (
        !portal &&
        !assigned &&
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        setPanel("search");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const shortcuts = portal
    ? [
        "My records",
        "My queue",
        "Appointments",
        "Progress",
        "Reports",
        "Requests",
      ]
        .filter((k) => choices.includes(k))
        .slice(0, 4)
    : ["Overview", "Queue", "Appointments", assigned ? "History" : "Patients"];
  function link(name, short = false) {
    const local = portal || Boolean(desk) === Object.hasOwn(deskPages, name);
    const label =
      short === true
        ? {
            "My records": "Records",
            "My queue": "Queue",
            Appointments: "Visits",
            Overview: "Home",
          }[name] || name
        : name === "KPIs"
          ? "Clinic KPIs"
          : name === "Queue"
            ? "Patient queue"
            : name;
    const attrs = {
      "aria-current": name === active ? "page" : undefined,
      className: "navItem",
    };
    const child = (
      <>
        <Icon name={icons[name]} />
        {label}
        {name === "Inbox" && due > 0 && <b>{due}</b>}
      </>
    );
    const href = destination(name);
    return local ? (
      <button
        {...attrs}
        key={name}
        type="button"
        onClick={() => {
          close();
          change(name);
        }}
      >
        {child}
      </button>
    ) : (
      <a {...attrs} key={name} href={href}>
        {child}
      </a>
    );
  }
  const nav = (
    <nav className="mainNav" aria-label="Main">
      {portal ? (
        <>
          <h3>My care</h3>
          {choices.filter(Boolean).map((name) => link(name))}
        </>
      ) : (
        <>
          <h3>Workspace</h3>
          {["Overview", "Queue", "Appointments", "Patients", "History"]
            .filter((k) => !assigned || k !== "Patients")
            .map((name) => link(name))}
          <h3>Clinic</h3>
          {["Inbox", "Availability", "Catalogue", "Ledger", "KPIs"]
            .filter((k) => !assigned && staffCanOpen(k, doctor))
            .map((name) => link(name))}
          <a className="navItem" href={site("/desk/settings")}>
            <Icon name="clinic" />
            Team &amp; services
          </a>
        </>
      )}
    </nav>
  );
  return (
    <div className="appShell">
      <aside className="sideNav">
        <Brand />
        {nav}
        <div className="navBottom">
          {demo && (
            <div className="demo">
              <i /> Demo · Fictional data only
            </div>
          )}
          <Button icon="logout" onClick={logout}>
            Sign out
          </Button>
        </div>
      </aside>
      <div className="appStage">
        <header className="topBar">
          <button
            className="hamburger"
            type="button"
            aria-label="Open menu"
            onClick={() => setPanel("nav")}
          >
            <Icon name="menu" />
          </button>
          <Brand />
          <div className="org">
            <Icon name={portal ? "lock" : "clinic"} />
            {portal ? "Patient portal" : clinic}
          </div>
          <div className="topTools">
            {!portal && !assigned && (
              <button
                type="button"
                className="globalSearch"
                aria-label="Search patients"
                onClick={() => setPanel("search")}
              >
                <Icon name="search" />
                <span>Search patients</span>
                <kbd>Ctrl K</kbd>
              </button>
            )}
            {doctor && (
              <a
                className="bell"
                href={site("/care#inbox")}
                aria-label={"Inbox, " + due + " due"}
                onClick={
                  !desk
                    ? (e) => {
                        e.preventDefault();
                        change("Inbox");
                      }
                    : undefined
                }
              >
                <Icon name="bell" />
                {due > 0 && <i />}
              </a>
            )}
            <button
              type="button"
              className="account"
              aria-label="Account and reminders"
              onClick={() => setPanel("account")}
            >
              <Avatar name={staff.name} />
              <span>
                {staff.name}
                <small>{portal ? staff.scope : staff.role}</small>
              </span>
              <Icon name="down" />
            </button>
          </div>
        </header>
        {demo && (
          <small className="demo mobileDemo">Demo · Fictional data only</small>
        )}
        {children}
        {!readingChart && (
          <nav className="quickNav" aria-label="Quick access">
            {shortcuts.map((name) => link(name, true))}
            <button
              className="navItem"
              type="button"
              onClick={() => setPanel("nav")}
            >
              <Icon name="more" />
              More
            </button>
          </nav>
        )}
      </div>
      {panel === "nav" && (
        <Modal title={portal ? "My care" : clinic} close={close}>
          {nav}
          <Button icon="logout" onClick={logout}>
            Sign out
          </Button>
        </Modal>
      )}
      {panel === "account" && (
        <Modal title="My account" close={close}>
          <div className="stack">
            <div className="row">
              <Avatar name={staff.name} />
              <div>
                <strong>{staff.name}</strong>
                <small>{staff.scope || staff.role}</small>
              </div>
            </div>
            {reminderControls}
            <Button icon="logout" onClick={logout}>
              Sign out
            </Button>
          </div>
        </Modal>
      )}
      {panel === "search" && <Search close={close} onChart={onChart} />}
    </div>
  );
}
