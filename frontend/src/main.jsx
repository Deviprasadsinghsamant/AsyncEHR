import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { api, portal } from "./shared/api";
import { Brand, Form, Field, Button } from "./shared/UI";
import { Desk } from "./desk/Desk";
import { Workspace } from "./clinical/Workspace";
import "./shared/theme.css";
import "./desk/desk.css";
import "./clinical/clinical.css";
import "./clinical/records.css";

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
      <section className="card stack">
        <Brand />
        <h1>{portal ? "My care" : "Staff sign in"}</h1>
        <p>
          {portal
            ? "Open your personal health record."
            : "Sign in with your clinic account."}
        </p>
        <Form
          submit={async (d) => {
            await api(portal ? "portal/login" : "login", d);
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
  if (expired) return <Login />;
  return location.pathname === "/" ? <Desk /> : <Workspace />;
}
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
if ("serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js").catch(() => {});
createRoot(document.getElementById("root")).render(<App />);
