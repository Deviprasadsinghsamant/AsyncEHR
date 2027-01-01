import { PendingActions } from "../actions/PendingActions";
import { site } from "./paths";
import { demographics } from "./api";
import { createContext, useContext, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Brand, Button, Modal, Field, Form, Empty } from "./UI";
import { useReminderControls, logout } from "./Push";
import { Icon } from "./Icon";
import { PlanNotice, SupportPanel } from "./Support";
import { lockScreen } from "./ScreenLock";
import { act, dateText, portal } from "./api";

import {
  deskPages,
  recordsPages,
  destination,
  staffCanOpen,
} from "./navigation";
const Rail = createContext(null);
export function SidebarItems({ title, items }) {
  const rail = useContext(Rail);
  if (!rail) return null;
  return [rail.desktop, rail.mobile].map(
    (target, i) =>
      target &&
      createPortal(
        <>
          {title && <h3>{title}</h3>}
          {items
            .filter(Boolean)
            .map(([label, icon, action, current, disabled]) => (
              <button
                type="button"
                key={label}
                className="navItem"
                aria-current={current ? "page" : undefined}
                disabled={disabled}
                onClick={() => {
                  rail.close();
                  action();
                }}
              >
                <Icon name={icon} />
                {label}
              </button>
            ))}
        </>,
        target,
        String(i),
      ),
  );
}
export function StaffShell({ data, workspace, children, ...props }) {
  return (
    <ClinicShell
      capabilities={data?.capabilities}
      staff={data?.staff}
      planNotice={data?.planNotice}
      clinic={data?.clinic}
      demo={data?.simulation ?? data?.demo}
      wards={
        data?.hasWards ??
        (data?.wards === true || data?.simulation !== undefined)
      }
      multi={data?.multi ?? data?.outpatientV2}
      workspace={workspace}
      {...props}
    >
      {children}
    </ClinicShell>
  );
}
function SignOutEverywhere() {
  const [error, fail] = useState("");
  return (
    <>
      <Button
        onClick={async () => {
          if (
            !confirm(
              "Sign out on every device, including this one? Unsaved work on them will be lost.",
            )
          )
            return;
          fail("");
          try {
            await logout(true);
          } catch (e) {
            fail(e.message);
          }
        }}
      >
        Sign out on all devices
      </Button>
      <small>Use this if a phone or computer is lost.</small>
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
    </>
  );
}
const personal = {
  "My records": "book",
  "My queue": "queue",
  Progress: "pulse",
  Reports: "file",
  Privacy: "lock",
  Appointments: "calendar",
  Requests: "inbox",
  Feedback: "check",
  "Private notes": "edit",
};
const icons = { ...deskPages, ...recordsPages, ...personal };
export function Avatar({ name = "" }) {
  const words = name
    .replace(/^Dr\.?\s+/i, "")
    .trim()
    .split(/\s+/);
  const initials =
    (words[0]?.[0] || "A") + (words.length > 1 ? words.at(-1)[0] : "");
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
  capabilities,
  onChart,
  readingChart = false,
  staff = {},
  clinic,
  workspace,
  multi,
  wards,
  signOut = logout,
  password,
  demo,
  active,
  change,
  desk,
  choices,
  localRead,
  chooseClinic,
  onTask,
  due = 0,
  planNotice,
  children,
}) {
  const [panel, setPanel] = useState("");
  const [topic, setTopic] = useState("");
  const canAsk = !portal && staff.role && staff.role !== "Owner";
  const ask = (about = "") => {
    setTopic(about);
    setPanel("support");
  };
  const [accessNotice, showAccessNotice] = useState("");
  useEffect(() => {
    const changed = (e) => showAccessNotice(e.detail);
    window.addEventListener("feature-denied", changed);
    return () => window.removeEventListener("feature-denied", changed);
  }, []);
  const [desktop, setDesktop] = useState(null),
    [mobile, setMobile] = useState(null);
  const legacy = ["Dentist", "Reception"].includes(staff.role);
  const hasDesk = legacy || (staff.role === "Doctor" && multi);
  const canSearch = legacy && !portal;
  const clinical = ["Dentist", "Doctor"].includes(staff.role);
  const finance = ["Cashier", "Finance supervisor"].includes(staff.role);
  const lab = ["Lab operator", "Imaging operator", "Result verifier"].includes(
    staff.role,
  );
  const secondary = (name, path, icon) => (
    <a
      key={path}
      className="navItem"
      aria-current={workspace === name ? "page" : undefined}
      href={site(path)}
    >
      <Icon name={icon} />
      {name}
    </a>
  );
  const services = [];
  if (
    legacy ||
    (staff.directoryScope === "*" &&
      ["Doctor", "Facility admin"].includes(staff.role))
  )
    services.push(secondary("Registration", "/registration", "patients"));
  if ((multi && clinical) || staff.role === "Nurse")
    services.push(secondary("Nursing intake", "/nursing", "pulse"));
  if ((multi && clinical) || lab)
    services.push(secondary("Orders & results", "/diagnostics", "file"));
  if (
    multi &&
    (hasDesk ||
      (lab && staff.role !== "Result verifier") ||
      staff.directoryScope)
  )
    services.push(secondary("Tests & scans", "/bookings", "calendar"));
  if (multi && (hasDesk || staff.directoryScope))
    services.push(secondary("Referrals & transfers", "/transfers", "arrow"));
  if (multi && staff.role && staff.role !== "Owner")
    services.push(secondary("Safety & feedback", "/safety", "check"));
  if (multi && (clinical || staff.role === "Facility admin"))
    services.push(secondary("Codes & order sets", "/library", "book"));
  if (finance)
    services.push(secondary("Billing & accounts", "/billing", "wallet"));
  if (
    staff.role === "Pharmacist" ||
    (multi && (staff.role === "Finance supervisor" || staff.directoryScope))
  )
    services.push(secondary("Pharmacy", "/pharmacy", "pill"));
  if (
    multi &&
    staff.role &&
    staff.role !== "Owner" &&
    (staff.role === "Housekeeping" ||
      capabilities?.["facility.housekeeping"] !== false)
  )
    services.push(secondary("Housekeeping", "/housekeeping", "broom"));
  if (wards && (hasDesk || ["Nurse", "Facility admin"].includes(staff.role)))
    services.push(secondary("Ward census", "/wards", "bed"));
  if (
    wards &&
    !["Imaging operator", "Pharmacist", "Cashier", "Housekeeping"].includes(
      staff.role,
    )
  )
    services.push(secondary("Hospital services", "/hospital", "clinic"));
  if (hasDesk || staff.role === "Facility admin")
    services.push(secondary("Team & services", "/desk/settings", "settings"));

  useEffect(() => {
    if (canAsk) window.dispatchEvent(new Event("clinic-loaded"));
  }, [canAsk]);
  const close = () => setPanel("");
  const reminderControls = useReminderControls(
    capabilities?.["push.reminders"] === false ||
      (!multi && !portal && staff.role !== "Dentist")
      ? {}
      : staff,
  );
  const assigned = staff.role === "Doctor";
  const doctor = staff.role === "Dentist";
  useEffect(() => {
    const onKey = (e) => {
      if (
        canSearch &&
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
  }, [canSearch]);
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
    const local =
      (!workspace || workspace === "Visit") &&
      (portal || Boolean(desk) === Object.hasOwn(deskPages, name));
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
  const nav = (mobileView) => (
    <nav className="mainNav" aria-label="Main">
      {(staff.role || portal) && (
        <button
          type="button"
          className="navItem actionLink"
          onClick={() => setPanel("pending")}
        >
          <Icon name="check" />
          Pending actions
        </button>
      )}
      {portal ? (
        <>
          <h3>My care</h3>
          {choices.filter(Boolean).map((name) => link(name))}
        </>
      ) : (
        <>
          {hasDesk && (
            <>
              <h3>Workspace</h3>
              {["Overview", "Queue", "Appointments", "Patients", "History"]
                .filter((k) => !assigned || k !== "Patients")
                .map((name) => link(name))}
            </>
          )}
          <div
            className="railActions"
            ref={mobileView ? setMobile : setDesktop}
          />
          {services.length > 0 && <h3>{hasDesk ? "Services" : "Workspace"}</h3>}
          {services}
          {legacy && (
            <>
              <h3>Clinic</h3>
              {["Inbox", "Availability", "Catalogue", "Ledger", "KPIs"]
                .filter(
                  (k) =>
                    !assigned &&
                    staffCanOpen(k, doctor) &&
                    !(
                      k === "KPIs" && capabilities?.["analytics.kpi"] === false
                    ) &&
                    !(
                      k === "Availability" &&
                      capabilities?.["patient.booking"] === false
                    ),
                )
                .map((name) => link(name))}
            </>
          )}
        </>
      )}
    </nav>
  );
  return (
    <div className="appShell">
      <aside className="sideNav">
        <Brand />
        {nav(false)}
        {demo && (
          <div className="navBottom">
            <div className="demo">
              <i /> Demo · Fictional data only
            </div>
          </div>
        )}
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
            <span title={clinic}>
              {portal ? "Patient portal" : clinic || "AsyncEHR"}
            </span>
          </div>
          {demo && <small className="demo mobileDemo">Demo</small>}
          <div className="topTools">
            {canSearch && (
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
                  !desk && !workspace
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
              <Avatar name={staff.name || "Account"} />
              <span>
                {staff.name}
                <small>{portal ? staff.scope : staff.role}</small>
              </span>
              <Icon name="down" />
            </button>
          </div>
        </header>

        {accessNotice && (
          <div className="notice row" role="alert">
            <span className="grow">
              {accessNotice} Save any open work before refreshing.
            </span>
            <Button onClick={() => location.reload()}>Refresh tools</Button>
            <Button aria-label="Dismiss" onClick={() => showAccessNotice("")}>
              Dismiss
            </Button>
          </div>
        )}
        {canAsk && <PlanNotice plan={planNotice} open={ask} />}
        <Rail.Provider value={{ desktop, mobile, close }}>
          {children}
        </Rail.Provider>
        {!workspace && !readingChart && (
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
      {panel === "pending" && (
        <PendingActions
          {...{
            staff,
            close,
            change,
            choices,
            localRead,
            chooseClinic,
            onTask,
          }}
        />
      )}
      {panel === "nav" && (
        <Modal
          className="navDrawer"
          title={portal ? "My care" : clinic || "Navigation"}
          close={close}
        >
          {nav(true)}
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
            {canAsk && (
              <Button icon="inbox" onClick={() => ask()}>
                Help &amp; support
              </Button>
            )}
            {password && (
              <Button
                onClick={() => {
                  close();
                  password();
                }}
              >
                Change password
              </Button>
            )}
            {canAsk && (
              <Button
                icon="lock"
                onClick={() => {
                  close();
                  lockScreen();
                }}
              >
                Lock screen
              </Button>
            )}
            <Button icon="logout" onClick={signOut}>
              Sign out
            </Button>
            {canAsk && <SignOutEverywhere />}
          </div>
        </Modal>
      )}
      {panel === "support" && <SupportPanel close={close} topic={topic} />}
      {panel === "search" && <Search close={close} onChart={onChart} />}
    </div>
  );
}
