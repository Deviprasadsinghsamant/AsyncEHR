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

import { ownRole, position } from "./jobs";
import {
  deskPages,
  recordsPages,
  destination,
  places,
  staffMenu,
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
// A closed line for occasional work. It opens by itself on one of its own pages and
// stays the way this person last left it.
function Folded({ title, icon, current, children }) {
  const key = "asyncehr.menu." + title;
  const [open, set] = useState(() => {
    try {
      return current || localStorage.getItem(key) === "1";
    } catch {
      return current;
    }
  });
  useEffect(() => {
    if (current) set(true);
  }, [current]);
  return (
    <details
      className="navMore"
      open={open}
      onToggle={(e) => {
        const now = e.currentTarget.open;
        if (now === open) return;
        set(now);
        try {
          localStorage.setItem(key, now ? "1" : "0");
        } catch {}
      }}
    >
      <summary className="navItem">
        <Icon name={icon} />
        {title}
        <Icon name="down" />
      </summary>
      {children}
    </details>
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
function ReportProblem({ close, ask, cleaning }) {
  return (
    <Modal title="Report a problem" close={close}>
      <div className="stack reportChoices">
        <a className="btn" href={site("/safety")}>
          <Icon name="flag" />
          <span>
            <strong>Something unsafe, or a complaint</strong>
            <small>A fall, a wrong dose, a near miss or patient feedback</small>
          </span>
        </a>
        {cleaning && (
          <a className="btn" href={site("/housekeeping")}>
            <Icon name="broom" />
            <span>
              <strong>Cleaning needed</strong>
              <small>A spill, a dirty room or waste to collect</small>
            </span>
          </a>
        )}
        <button type="button" className="btn" onClick={ask}>
          <Icon name="inbox" />
          <span>
            <strong>A problem with this app</strong>
            <small>Ask the support team</small>
          </span>
        </button>
      </div>
    </Modal>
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
  const menu = staffMenu(portal ? {} : staff, { multi, wards, capabilities });
  const canSearch = menu.search && !portal;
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
  useEffect(() => {
    if (canAsk) window.dispatchEvent(new Event("clinic-loaded"));
  }, [canAsk]);
  const close = () => setPanel("");
  const reminderControls = useReminderControls(
    capabilities?.["push.reminders"] === false ||
      (!multi && !portal && ownRole(staff) !== "Dentist")
      ? {}
      : staff,
  );
  const assigned = ownRole(staff) === "Doctor";
  const doctor = ownRole(staff) === "Dentist";
  const clinical = assigned || doctor;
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
    : [
        "Overview",
        "Queue",
        "Appointments",
        menu.search ? "Patients" : "History",
      ];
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
        : {
            KPIs: "Clinic KPIs",
            Queue: "Patient queue",
            Referrals: "Internal referrals",
          }[name] || name;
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
  const here = workspace && workspace !== "Visit" ? workspace : active;
  const entry = (name) =>
    places[name] ? secondary(name, ...places[name]) : link(name);
  const folded = (title, icon, names) =>
    names.length > 0 && (
      <Folded key={title} current={names.includes(here)} {...{ title, icon }}>
        {names.map(entry)}
      </Folded>
    );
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
          {menu.work.length > 0 && <h3>My work</h3>}
          {menu.work.map(entry)}
          {menu.care.length > 0 && (
            <h3>{clinical ? "Patient care" : "Services"}</h3>
          )}
          {menu.care.map(entry)}
          <div
            className="railActions"
            ref={mobileView ? setMobile : setDesktop}
          />
          {folded("Front desk & billing", "wallet", menu.front)}
          {folded("More tools", "more", menu.more)}
          {ownRole(staff) !== "Facility admin" ? (
            folded("Manage clinic", "settings", menu.manage)
          ) : (
            <>
              {menu.manage.length > 0 && <h3>Manage clinic</h3>}
              {menu.manage.map(entry)}
            </>
          )}
          {canAsk && menu.report && (
            <button
              type="button"
              className="navItem reportLink"
              onClick={() => setPanel("report")}
            >
              <Icon name="flag" />
              Report a problem
            </button>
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
                <small>{portal ? staff.scope : position(staff)}</small>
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
                <small>{staff.scope || position(staff)}</small>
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
      {panel === "report" && (
        <ReportProblem
          close={close}
          ask={() => ask()}
          cleaning={
            staff.role !== "Housekeeping" &&
            capabilities?.["facility.housekeeping"] !== false
          }
        />
      )}
      {panel === "support" && <SupportPanel close={close} topic={topic} />}
      {panel === "search" && <Search close={close} onChart={onChart} />}
    </div>
  );
}
