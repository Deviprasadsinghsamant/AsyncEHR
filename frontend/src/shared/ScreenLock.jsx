import { useEffect, useRef, useState } from "react";
import { api, portal } from "./api";
import { logout } from "./Push";
import { Button, Field, Form } from "./UI";
import { base, page } from "./paths";
import "./screen-lock.css";

const IDLE = 15 * 60000;
const STEP = 15000;
const used = base + "last-active",
  opened = base + "unlocked";
const covered = !portal && !["/admin", "/activate"].includes(page);

export function stamp() {
  try {
    localStorage.setItem(used, String(Date.now()));
  } catch {}
}
function lastUsed() {
  try {
    return Number(localStorage.getItem(used)) || 0;
  } catch {
    return 0;
  }
}
export const lockScreen = () => window.dispatchEvent(new Event("lock-now"));

/** Covers the screen after 15 idle minutes. Open work stays in place behind it. */
export function ScreenLock() {
  const [locked, set] = useState(false);
  const dialog = useRef(),
    state = useRef(false),
    ready = useRef(false);
  function show(on) {
    state.current = on;
    set(on);
  }
  function resume() {
    // A page that opened while locked has nothing loaded yet.
    if (ready.current) show(false);
    else location.reload();
  }
  useEffect(() => {
    if (!covered) return;
    // Only a page that has loaded clinic data has something to protect.
    const loaded = () => {
      ready.current = true;
      if (lastUsed() && Date.now() - lastUsed() >= IDLE) pause();
      else stamp();
    };
    async function pause() {
      if (state.current || !ready.current) return;
      show(true);
      try {
        await api("lock", {});
      } catch {
        // The cover stays. The next request asks the server again.
      }
    }
    const refused = () => show(true);
    let last = 0;
    const touch = () => {
      const now = Date.now();
      if (state.current || now - last < STEP) return;
      // Returning after a long gap must lock first, not count as activity.
      const before = lastUsed();
      if (ready.current && before && now - before >= IDLE) return pause();
      last = now;
      stamp();
    };
    const look = () => {
      if (ready.current && lastUsed() && Date.now() - lastUsed() >= IDLE)
        pause();
    };
    const elsewhere = (e) => {
      // Another tab of the same clinic was unlocked.
      if (e.key === opened && state.current) resume();
    };
    const expired = () => show(false);
    const events = ["pointerdown", "keydown", "wheel", "clinic-active"];
    for (const name of events)
      window.addEventListener(name, touch, { passive: true, capture: true });
    window.addEventListener("clinic-loaded", loaded);
    window.addEventListener("locked", refused);
    window.addEventListener("lock-now", pause);
    window.addEventListener("storage", elsewhere);
    window.addEventListener("expired", expired);
    document.addEventListener("visibilitychange", look);
    const timer = setInterval(look, STEP);
    return () => {
      for (const name of events)
        window.removeEventListener(name, touch, { capture: true });
      window.removeEventListener("clinic-loaded", loaded);
      window.removeEventListener("locked", refused);
      window.removeEventListener("lock-now", pause);
      window.removeEventListener("storage", elsewhere);
      window.removeEventListener("expired", expired);
      document.removeEventListener("visibilitychange", look);
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    if (locked) dialog.current?.showModal();
  }, [locked]);
  if (!locked) return null;
  return (
    <dialog
      ref={dialog}
      className="screenLock"
      aria-labelledby="lock-title"
      onCancel={(e) => e.preventDefault()}
      onClose={() => state.current && dialog.current?.showModal()}
    >
      <div className="stack">
        <h2 id="lock-title">Screen locked</h2>
        <p>Enter your password to continue. Your open work is still here.</p>
        <Form
          label="Unlock"
          submit={async (d) => {
            await api("unlock", { password: d.password });
            stamp();
            try {
              localStorage.setItem(opened, String(Date.now()));
            } catch {}
            resume();
          }}
        >
          <Field
            autoFocus
            name="password"
            label="Password"
            type="password"
            autoComplete="current-password"
            maxLength={128}
          />
        </Form>
        <Button
          icon="logout"
          onClick={() =>
            confirm("Sign out? Unsaved work on this screen will be lost.") &&
            logout()
          }
        >
          Sign out
        </Button>
      </div>
    </dialog>
  );
}
