import { lazy, Suspense } from "react";
const Pharmacy = lazy(() => import("./pharmacy/Pharmacy"));
const Housekeeping = lazy(() => import("./housekeeping/Housekeeping"));
const Roster = lazy(() => import("./roster/Roster"));
const Hospital = lazy(() => import("./expansion/Hospital"));
const Bookings = lazy(() => import("./operations/Bookings"));
const Transfers = lazy(() => import("./transfers/Transfers"));
const Safety = lazy(() => import("./safety/Safety"));
const Library = lazy(() => import("./clinical/Library"));
const Wards = lazy(() => import("./wards/Wards"));
import { Operations } from "./operations/Operations";
import { Nursing } from "./nursing/Nursing";
import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { api, portal } from "./shared/api";
import { Brand, Form, Field, Button } from "./shared/UI";
import { CareArt } from "./shared/CareArt";
import { Connection } from "./shared/Connection";
import { ScreenLock, stamp } from "./shared/ScreenLock";
import { base, page, site } from "./shared/paths";
import { Organisation, Activate } from "./admin/Organisation";
import { Desk } from "./desk/Desk";
import { Registration } from "./registration/Registration";
import { DirectorySettings } from "./facilities/DirectorySettings";
import { Workspace } from "./clinical/Workspace";
import "./shared/theme.css";
import "./shared/shell.css";
import "./desk/desk.css";
import "./clinical/clinical.css";
import "./clinical/records.css";
import "./shared/workspace.css";

function Login() {
  const [mfa, requireCode] = useState(false);
  useEffect(() => {
    if (!portal)
      api("access")
        .then((r) => requireCode(r.staff_mfa))
        .catch(() => {});
  }, []);
  return (
    <main className="signin">
      <div className="welcomeScene">
        <Brand />
        <CareArt />
        <div>
          <h2>
            {portal
              ? "Your care, in one place."
              : "A clear view of your clinic."}
          </h2>
          <p>
            {portal
              ? "Keep track of appointments, records and treatment progress."
              : "From the first check-in to the next follow-up."}
          </p>
        </div>
      </div>
      <section className="stack">
        <Brand />
        <h1>{portal ? "Patient sign in" : "Welcome back"}</h1>
        <p>
          {portal
            ? "Open your personal health record."
            : "Sign in to your clinic workspace."}
        </p>
        <Form
          submit={async (d) => {
            await api(portal ? "portal/login" : "login", d);
            if (!portal) stamp();
            location.reload();
          }}
          label="Sign in"
        >
          {portal ? (
            <Field name="account" label="Access ID" autoComplete="username" />
          ) : (
            <Field
              name="phone"
              label="Mobile number"
              type="tel"
              placeholder="+91"
              autoComplete="username"
            />
          )}
          <Field
            name="password"
            label={portal ? "Password or new passphrase" : "Password"}
            type="password"
            autoComplete="current-password"
            maxLength={128}
          />
          {!portal && (
            <Field
              name="code"
              label={
                mfa ? "Authenticator code" : "Authenticator code (if enrolled)"
              }
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              optional={!mfa}
            />
          )}
          {portal && (
            <details>
              <summary>Activate an invitation</summary>
              <p>
                Choose a password of at least 15 characters above. Enter the
                one-time code below.
              </p>
              <Field
                name="invite"
                label="Invitation code"
                optional
                autoComplete="off"
              />
            </details>
          )}
        </Form>
        {!portal && <Button href="/activate">Activate staff invitation</Button>}
        <Button href={portal ? "/" : "/portal"}>
          {portal ? "Clinic staff sign in" : "Patient portal"}
        </Button>
      </section>
    </main>
  );
}
function App() {
  const [expired, set] = useState(false);
  useEffect(() => {
    const reset = () => set(true);
    window.addEventListener("expired", reset);
    return () => window.removeEventListener("expired", reset);
  }, []);
  if (page === "/admin") return <Organisation />;
  if (page === "/activate") return <Activate />;
  if (expired) return <Login />;
  if (["/diagnostics", "/billing"].includes(page)) return <Operations />;
  if (page === "/bookings")
    return (
      <Suspense fallback={<p role="status">Loading tests…</p>}>
        <Bookings />
      </Suspense>
    );
  if (page === "/transfers")
    return (
      <Suspense fallback={<p role="status">Loading transfers…</p>}>
        <Transfers />
      </Suspense>
    );
  if (page === "/safety")
    return (
      <Suspense fallback={<p role="status">Loading safety & feedback…</p>}>
        <Safety />
      </Suspense>
    );
  if (page === "/library")
    return (
      <Suspense fallback={<p role="status">Loading codes…</p>}>
        <Library />
      </Suspense>
    );
  if (page === "/pharmacy")
    return (
      <Suspense fallback={<p>Loading pharmacy…</p>}>
        <Pharmacy />
      </Suspense>
    );
  if (page === "/housekeeping")
    return (
      <Suspense fallback={<p role="status">Loading housekeeping…</p>}>
        <Housekeeping />
      </Suspense>
    );
  if (page === "/roster")
    return (
      <Suspense fallback={<p role="status">Loading the roster…</p>}>
        <Roster />
      </Suspense>
    );
  if (page === "/hospital")
    return (
      <Suspense fallback={<p role="status">Loading hospital services…</p>}>
        <Hospital />
      </Suspense>
    );
  if (page === "/wards")
    return (
      <Suspense fallback={<p role="status">Loading wards…</p>}>
        <Wards />
      </Suspense>
    );
  if (page === "/nursing") return <Nursing />;
  if (page === "/registration") return <Registration />;
  if (page === "/desk/settings") return <DirectorySettings />;
  return page === "/" || page === "/desk" ? <Desk /> : <Workspace />;
}
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
if (base)
  document.querySelector('link[rel="manifest"]').href = site(
    portal ? "/portal.webmanifest" : "/manifest.webmanifest",
  );
if ("serviceWorker" in navigator && page !== "/admin")
  navigator.serviceWorker.register("/sw.js").catch(() => {});
createRoot(document.getElementById("root")).render(
  <>
    <Connection />
    <App />
    <ScreenLock />
  </>,
);
