import { StaffShell, SidebarItems } from "../shared/ClinicShell";
const operationalRoles = [
  "Lab operator",
  "Imaging operator",
  "Result verifier",
  "Cashier",
  "Finance supervisor",
  "Pharmacist",
  "Housekeeping",
];
import { useEffect, useState } from "react";
import { api, dateText } from "../shared/api";
import { roleName } from "../shared/jobs";
import { site, deskPath } from "../shared/paths";
import { Brand, Button, Field, Form, Modal, Empty } from "../shared/UI";
import { Avatar } from "../shared/ClinicShell";
import "./organisation.css";
import { Features } from "./features/Features";
import { Pilot } from "./pilot/Pilot";
import { Partners } from "./Partners";
import { Operations } from "./Operations";

const states = ["trial", "active", "past_due", "grace", "restricted", "closed"];
const title = {
  create: "New clinic",
  update: "Subscription settings",
  invite: "Invite staff",
  prescriber: "Clinician registration",
  disable: "Disable account",
  reinvite: "Replace invitation",
  "directory-access": "Manager access",
  "pause-directory": "Pause directory",
  "resume-directory": "Resume directory",
};

function Administration({ data, refresh, leave, changed }) {
  const [pilot, setPilot] = useState(false);
  const [features, openFeatures] = useState(false);
  const [dialog, setDialog] = useState(null),
    [role, setRole] = useState("Doctor"),
    [query, search] = useState(""),
    [error, fail] = useState("");
  const { team, clinics, selected } = data;
  const clinic = clinics.find((c) => c.id === selected);
  const url = (data.origin || location.origin) + clinic.path;
  const action = dialog?.action;
  const member = dialog?.member;
  const open = (action, member) => {
    setRole("Doctor");
    setDialog({ action, member });
  };
  const scopes = [
    { value: "*", label: "All facilities in this clinic" },
    ...(data.facilities || []).map((f) => ({ value: f.id, label: f.name })),
  ];
  const selectedSettings = action === "update";
  async function choose(id) {
    fail("");
    try {
      await refresh({ action: "list", clinic: id });
    } catch (e) {
      fail(e.message);
    }
  }
  return (
    <StaffShell
      workspace="Administration"
      staff={{ role: "Owner", name: "Administrator" }}
      clinic="Organisation console"
      localRead={() => refresh({ action: "list", clinic: selected })}
      chooseClinic={(id) => {
        search("");
        choose(id);
      }}
      signOut={leave}
      password={() => open("password")}
    >
      <main className="orgDesk stack">
        <SidebarItems
          title="Organisation"
          items={[
            [
              "Clinics",
              "clinic",
              () => {
                setPilot(false);
                requestAnimationFrame(() =>
                  document.querySelector('[aria-label="Find clinic"]')?.focus(),
                );
              },
              !pilot,
            ],
            [
              "Clinic team",
              "patients",
              () => {
                setPilot(false);
                requestAnimationFrame(() =>
                  document.getElementById("team")?.scrollIntoView(),
                );
              },
            ],
            ["New clinic", "plus", () => open("create")],
            [
              "Operations",
              "book",
              () => setPilot("operations"),
              pilot === "operations",
            ],
            ["Pilot review", "bars", () => setPilot(true), pilot === true],
            [
              "Partners",
              "file",
              () => setPilot("partners"),
              pilot === "partners",
            ],
          ]}
        />
        {pilot === "operations" ? (
          <Operations
            key={selected}
            clinic={clinic}
            today={data.today}
            back={() => setPilot(false)}
            changed={() => refresh({ action: "list", clinic: selected })}
          />
        ) : pilot === "partners" ? (
          <Partners key={selected} data={data} back={() => setPilot(false)} />
        ) : pilot ? (
          <Pilot key={selected} data={data} />
        ) : (
          <>
            <header className="row">
              <div>
                <small>Organisation</small>
                <h1>Clinic administration</h1>
              </div>
              <Button primary icon="plus" onClick={() => open("create")}>
                New clinic
              </Button>
            </header>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <div className="orgGrid">
              <section className="card stack">
                <h2>Clinics · {clinics.length}</h2>
                <input
                  type="search"
                  aria-label="Find clinic"
                  placeholder="Find a clinic"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
                <div className="orgList">
                  {clinics
                    .filter((c) =>
                      c.name.toLowerCase().includes(query.toLowerCase()),
                    )
                    .map((c) => (
                      <button
                        key={c.id}
                        aria-pressed={selected === c.id}
                        onClick={() => choose(c.id)}
                      >
                        <Avatar name={c.name} />
                        <span>
                          {c.name}
                          <small>
                            {c.state.replace("_", " ")} · {c.id}
                          </small>
                          {c.support?.waiting > 0 && (
                            <small className="orgWaiting">
                              {c.support.urgent ? "Urgent · " : ""}
                              {c.support.waiting} waiting for a reply
                            </small>
                          )}
                        </span>
                      </button>
                    ))}
                </div>
              </section>
              <section className="card stack">
                <header className="row">
                  <div>
                    <small>{clinic.id}</small>
                    <h2>{clinic.name}</h2>
                  </div>
                  <div className="row">
                    <Button onClick={() => openFeatures(true)}>Features</Button>
                    <Button icon="edit" onClick={() => open("update")}>
                      Subscription
                    </Button>
                  </div>
                </header>
                {features && (
                  <Features
                    key={selected}
                    clinic={clinic}
                    close={() => openFeatures(false)}
                  />
                )}
                <div className="orgMetrics">
                  {[
                    ["Subscription", clinic.state.replace("_", " ")],
                    [
                      "Through",
                      clinic.through ? dateText(clinic.through) : "Open",
                    ],
                    ["Active staff", team.filter((m) => m.enabled).length],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <small>{k}</small>
                      <strong>{v}</strong>
                    </div>
                  ))}
                </div>
                <div className="row">
                  <a
                    href={
                      (data.origin || location.origin) + deskPath(clinic.path)
                    }
                    target="_blank"
                    rel="noreferrer"
                  >
                    Staff sign-in ↗
                  </a>
                  <a
                    href={url + "/desk/settings"}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Team &amp; services ↗
                  </a>
                  <a href={url + "/portal"} target="_blank" rel="noreferrer">
                    Patient portal ↗
                  </a>
                  {data.directoryRevision > 0 && (
                    <Button
                      onClick={() =>
                        open(
                          data.directoryPaused
                            ? "resume-directory"
                            : "pause-directory",
                        )
                      }
                    >
                      {data.directoryPaused
                        ? "Resume directory"
                        : "Pause directory"}
                    </Button>
                  )}
                </div>
                <header className="row">
                  <h2 id="team">Clinic team</h2>
                  <Button primary icon="plus" onClick={() => open("invite")}>
                    Invite staff
                  </Button>
                </header>
                {!team.length && (
                  <Empty>
                    Invite your team, including a manager, to get started.
                  </Empty>
                )}
                {team.map((m) => (
                  <article key={m.id} className="orgMember">
                    <Avatar name={m.name} />
                    <div className="grow">
                      <strong>{m.name}</strong>
                      <small>
                        {roleName(m.role)} · +91 {m.phone}
                      </small>
                      {m.registration && (
                        <small>Registration {m.registration}</small>
                      )}
                      {m.directoryScope && (
                        <small>
                          Manages ·{" "}
                          {scopes.find((s) => s.value === m.directoryScope)
                            ?.label || "Inactive facility"}
                        </small>
                      )}
                    </div>
                    <b>
                      {m.enabled
                        ? "Active"
                        : m.expires > Date.now() / 1000
                          ? "Invited"
                          : m.expires
                            ? "Expired"
                            : "Disabled"}
                    </b>
                    <div className="row">
                      {m.role !== "Nurse" &&
                        !operationalRoles.includes(m.role) && (
                          <Button onClick={() => open("directory-access", m)}>
                            Manager access
                          </Button>
                        )}
                      {["Doctor", "Dentist"].includes(m.role) && (
                        <Button onClick={() => open("prescriber", m)}>
                          Registration
                        </Button>
                      )}
                      {!m.enabled && (
                        <Button onClick={() => open("reinvite", m)}>
                          Reinvite
                        </Button>
                      )}
                      {(m.enabled || m.expires) && (
                        <Button onClick={() => open("disable", m)}>
                          Disable
                        </Button>
                      )}
                    </div>
                  </article>
                ))}
              </section>
            </div>
          </>
        )}
        {action === "password" ? (
          <Modal title="Change password" close={() => setDialog(null)}>
            <Form
              label="Change password & sign out"
              submit={async ({ confirm, ...values }) => {
                if (confirm !== values.password)
                  throw Error("Passwords do not match.");
                await api("admin/password", values);
                changed();
              }}
            >
              <p>
                Changing your administrator password signs you out on every
                device.
              </p>
              <Field
                label="Current password"
                type="password"
                name="current"
                autoComplete="current-password"
                maxLength={128}
              />
              <NewPassword />
            </Form>
          </Modal>
        ) : action === "issued" ? (
          <Modal title="Staff invitation" close={() => setDialog(null)}>
            <div className="stack">
              <strong>
                {clinic.name} · +91 {dialog.phone}
              </strong>
              <p>
                Share this link and the single-use code privately with the named
                staff member. The code expires in 24 hours.
              </p>
              <Field
                label="Activation link"
                value={url + "/activate"}
                readOnly
                onFocus={(e) => e.target.select()}
              />
              <Field
                label="Invitation code"
                value={dialog.code}
                readOnly
                onFocus={(e) => e.target.select()}
              />
              <Button primary onClick={() => setDialog(null)}>
                Done
              </Button>
            </div>
          </Modal>
        ) : (
          dialog && (
            <Modal title={title[action]} close={() => setDialog(null)}>
              <Form
                label={
                  action === "prescriber" ? "Save registration" : title[action]
                }
                submit={async (values) => {
                  const phone = member?.phone || values.phone;
                  const result = await refresh({
                    ...values,
                    phone,
                    id: member?.id,
                    action,
                    clinic: selected,
                    previous: member?.directoryScope || "",
                    directoryRevision: data.directoryRevision,
                    revision: selectedSettings ? clinic.revision : 0,
                  });
                  setDialog(
                    result.invite
                      ? { action: "issued", phone, code: result.invite }
                      : null,
                  );
                  search("");
                }}
              >
                {(action === "pause-directory" ||
                  action === "resume-directory") && (
                  <p>
                    {title[action]} for {clinic.name}? This affects Team &amp;
                    services access only. Saved settings, patient records and
                    live clinical operations stay unchanged.
                  </p>
                )}
                {(action === "create" || selectedSettings) && (
                  <>
                    <Field
                      name="name"
                      label="Clinic name"
                      maxLength={80}
                      defaultValue={selectedSettings ? clinic.name : ""}
                    />
                    <Field
                      name="state"
                      label="Subscription"
                      options={states}
                      defaultValue={
                        selectedSettings && clinic.state !== "pilot"
                          ? clinic.state
                          : "trial"
                      }
                    />
                    <Field
                      name="through"
                      label="Valid through"
                      type="date"
                      optional
                      defaultValue={selectedSettings ? clinic.through : ""}
                    />
                    <small>
                      Blank dates use 30 days. After seven days of grace, intake
                      pauses. Existing charts remain accessible. This does not
                      charge the clinic.
                    </small>
                  </>
                )}
                {action === "invite" && (
                  <>
                    <strong>{clinic.name}</strong>
                    <Field label="Full name" name="name" maxLength={80} />
                    <Field
                      label="Mobile number"
                      name="phone"
                      type="tel"
                      placeholder="+91"
                    />
                    <Field
                      label="Role"
                      name="role"
                      options={[
                        "Doctor",
                        "Nurse",
                        ...operationalRoles,
                        {
                          value: "Facility admin",
                          label: roleName("Facility admin"),
                        },
                        "Dentist",
                        "Reception",
                      ]}
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                    />
                    <small>
                      {role === "Housekeeping"
                        ? "Cleaning, linen and waste only, without patient records. Give access in Housekeeping settings after activation."
                        : operationalRoles.includes(role)
                          ? "Assign a facility and coverage end date in Team & services after activation."
                          : role === "Nurse"
                            ? "Assigned intake and observations only. Set duty coverage in Team & services."
                            : role === "Doctor"
                              ? "Assigned outpatient care. Medical registration is required for general medicine signing."
                              : role === "Facility admin"
                                ? "Runs the clinic: queue, bookings, patients, billing, reports, team and settings. Cannot open clinical notes."
                                : role === "Dentist"
                                  ? "Existing dental workspace with clinical access."
                                  : "Existing reception desk access."}
                    </small>
                  </>
                )}
                {(action === "directory-access" ||
                  (action === "invite" &&
                    ["Facility admin", "Doctor", "Dentist"].includes(
                      role,
                    ))) && (
                  <>
                    <Field
                      key={role}
                      label="Runs the clinic"
                      name="directoryScope"
                      options={
                        action === "invite" && role === "Facility admin"
                          ? scopes
                          : [
                              { value: "", label: "No, own work only" },
                              ...scopes.map((x) => ({
                                ...x,
                                label:
                                  "Yes, " +
                                  (x.value === "*"
                                    ? "every facility"
                                    : "only " + x.label),
                              })),
                            ]
                      }
                      defaultValue={
                        member?.directoryScope ||
                        (action === "invite" && role === "Facility admin"
                          ? "*"
                          : "")
                      }
                      optional
                    />
                    <small>
                      A manager sets up the clinic and also covers the front
                      desk, billing and reports. In a small clinic, give this to
                      the doctor who runs it. It does not open other doctors'
                      notes.
                    </small>
                  </>
                )}
                {member && (
                  <strong>
                    {member.name} · {clinic.name}
                  </strong>
                )}
                {["disable", "reinvite"].includes(action) &&
                  member?.enabled &&
                  ["Doctor", "Dentist"].includes(member.role) &&
                  clinic.doctorLimit != null &&
                  team.filter(
                    (m) => m.enabled && ["Doctor", "Dentist"].includes(m.role),
                  ).length > clinic.doctorLimit && (
                    <>
                      <Field
                        name="cover"
                        label="Clinician covering open work"
                        options={[
                          {
                            value: "",
                            label: "Select another active clinician",
                          },
                          ...team
                            .filter(
                              (m) =>
                                m.enabled &&
                                m.id !== member.id &&
                                ["Doctor", "Dentist"].includes(m.role),
                            )
                            .map((m) => ({ value: m.id, label: m.name })),
                        ]}
                      />
                      <small>
                        Complete all clinical handovers first. Recording the
                        cover name does not transfer cases or grant access.
                      </small>
                    </>
                  )}
                {action === "disable" && (
                  <p>
                    This revokes active sessions and outstanding invitations.
                  </p>
                )}
                {action === "reinvite" && (
                  <p>
                    Replace the old code and require a new password and
                    authenticator.
                  </p>
                )}
                {action === "prescriber" && (
                  <>
                    <p>
                      This number appears on prescriptions. Doctors need it
                      before signing. Dentists can enter it on first use.
                    </p>
                    <Field
                      name="registration"
                      label={
                        member.role === "Dentist"
                          ? "Dental council registration number"
                          : "Medical registration number"
                      }
                      optional
                      maxLength={80}
                      defaultValue={member.registration || ""}
                    />
                  </>
                )}
              </Form>
            </Modal>
          )
        )}
      </main>
    </StaffShell>
  );
}
function NewPassword() {
  return (
    <>
      <Field
        name="password"
        type="password"
        minLength={15}
        maxLength={128}
        label="New password · at least 15 characters"
        autoComplete="new-password"
      />
      <Field
        name="confirm"
        type="password"
        label="Confirm new password"
        autoComplete="new-password"
        maxLength={128}
      />
    </>
  );
}
export function Organisation() {
  const [setup, activate] = useState(false),
    [message, notify] = useState("");
  const [data, set] = useState(null),
    [error, fail] = useState("");
  async function refresh(payload = { action: "list" }) {
    try {
      const { invite, ...result } = await api("admin", payload);
      set(result);
      return { ...result, invite };
    } catch (e) {
      if (e.status === 401) set(null);
      throw e;
    }
  }
  useEffect(() => {
    refresh().catch((e) => {
      if (e.status !== 401) fail(e.message);
    });
  }, []);
  if (setup) return <Activate owner back={() => activate(false)} />;
  if (data)
    return (
      <Administration
        data={data}
        refresh={refresh}
        changed={() => {
          set(null);
          notify("Password changed. Sign in again on each device.");
        }}
        leave={async () => {
          await api("admin", { action: "logout" });
          set(null);
        }}
      />
    );
  return (
    <main className="orgGate card stack">
      <Brand />
      <h1>Organisation sign in</h1>
      <p>For administrators managing clinics and team access.</p>
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
      {error && <p className="error">{error}</p>}
      <Form
        label="Sign in"
        submit={async (values) => {
          await api("admin/login", values);
          await refresh();
        }}
      >
        <Field
          label="Administrator email or mobile"
          autoCapitalize="none"
          name="phone"
          autoComplete="username"
        />
        <Field
          label="Password"
          type="password"
          name="password"
          autoComplete="current-password"
        />
        <Field
          label="Authenticator code"
          name="code"
          inputMode="numeric"
          optional
          pattern="[0-9]{6}"
          maxLength={6}
          autoComplete="one-time-code"
        />
      </Form>
      <Button onClick={() => activate(true)}>Set up administrator</Button>
    </main>
  );
}

export function Activate({ owner = false, back }) {
  const path = owner ? "admin/activate" : "activate";
  const [pending, set] = useState(null);
  return (
    <main className="orgGate card stack">
      <Brand />
      <h1>{owner ? "Set up administrator" : "Activate staff account"}</h1>
      {pending?.done ? (
        <>
          <p>
            Account activated. Wait for the next authenticator code before
            signing in.
          </p>
          {owner ? (
            <Button primary onClick={back}>
              Administrator sign in
            </Button>
          ) : (
            <Button primary href="/">
              Staff sign in
            </Button>
          )}
        </>
      ) : pending ? (
        <Form
          key="finish"
          label="Activate account"
          submit={async (values) => {
            if (owner && values.confirm !== values.password)
              throw Error("Passwords do not match.");
            delete values.confirm;
            await api(path, {
              ...pending.credentials,
              ...values,
              action: "finish",
            });
            set({ done: true });
          }}
        >
          <strong>{pending.name}</strong>
          <p>
            Add a time-based account in your authenticator app with this private
            setup key. Keep it confidential.
          </p>
          <code>{pending.seed}</code>
          <Field
            name="code"
            label="Authenticator code"
            inputMode="numeric"
            maxLength={6}
            autoComplete="one-time-code"
          />
          {owner ? (
            <NewPassword />
          ) : (
            <Field
              name="password"
              type="password"
              minLength={15}
              maxLength={128}
              label="New password · at least 15 characters"
              autoComplete="new-password"
            />
          )}
        </Form>
      ) : (
        <Form
          label="Continue"
          submit={async (credentials) => {
            const user = await api(path, {
              ...credentials,
              action: "prepare",
            });
            set({ ...user, credentials });
          }}
        >
          <Field name="phone" type="tel" label="Mobile number" />
          <Field
            name="invite"
            type="password"
            label={owner ? "Private setup code" : "Invitation code"}
            autoComplete="off"
          />
        </Form>
      )}
      {!pending?.done &&
        (owner ? (
          <Button onClick={back}>Back to sign in</Button>
        ) : (
          <Button href={site("/")}>Back to sign in</Button>
        ))}
    </main>
  );
}
