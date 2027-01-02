import { useState, useEffect } from "react";
import { initializeApp, getApps } from "@firebase/app";
import {
  getMessaging,
  getToken,
  deleteToken,
  isSupported,
} from "@firebase/messaging";
import { api, portal, uuid } from "./api";
import { Button } from "./UI";

import { site, base } from "./paths";
const pref = "clinic.push" + base;
export function useReminderControls(staff) {
  const [config, set] = useState(null),
    [error, fail] = useState(""),
    [on, toggle] = useState(false);
  const [quiet, setQuiet] = useState(
    () => portal && localStorage.getItem(pref + ".quiet") !== "off",
  );
  async function register(config, enabled, silent = quiet) {
    const app = getApps()[0] || initializeApp(config.app);
    const messaging = getMessaging(app);
    const device = localStorage.getItem(pref) || uuid();
    localStorage.setItem(pref, device);
    if (enabled && (await Notification.requestPermission()) !== "granted")
      throw new Error("Allow browser notifications first.");
    const token = enabled
      ? await getToken(messaging, {
          vapidKey: config.key,
          serviceWorkerRegistration: await navigator.serviceWorker.ready,
        })
      : undefined;
    await api("push", { portal, device, enabled, token, quiet: silent });
    if (enabled) localStorage.setItem(pref + ".owner", staff.id);
    else {
      localStorage.removeItem(pref + ".owner");
      await deleteToken(messaging);
    }
    toggle(enabled);
  }
  useEffect(() => {
    if (
      ![
        "Dentist",
        "Doctor",
        "Reception",
        "Cashier",
        "Finance supervisor",
        "Result verifier",
        "Facility admin",
        "Nurse",
        "Pharmacist",
        "Lab operator",
        "Imaging operator",
        "Housekeeping",
      ].includes(staff.role) &&
      staff.scope !== "Patient"
    )
      return;
    isSupported()
      .then(async (yes) => {
        if (!yes) return;
        const c = await api("push");
        if (c.key) {
          set(c);
          if (
            localStorage.getItem(pref + ".owner") === staff.id &&
            Notification.permission === "granted"
          )
            await register(c, true);
        }
      })
      .catch(() => fail("Notifications unavailable."));
  }, [staff.id]);
  if (!config) return null;
  return (
    <>
      <Button
        onClick={() => {
          fail("");
          register(config, !on).catch((e) => fail(e.message));
        }}
      >
        {on ? "Disable reminders" : "Enable reminders"}
      </Button>
      {portal && on && (
        <label className="check">
          <input
            type="checkbox"
            checked={quiet}
            onChange={async (e) => {
              const selected = e.target.checked;
              try {
                await register(config, true, selected);
                localStorage.setItem(pref + ".quiet", selected ? "on" : "off");
                setQuiet(selected);
              } catch (e) {
                fail(e.message);
              }
            }}
          />
          Quiet hours 9 pm to 8 am IST
        </label>
      )}
      {error && <small role="alert">{error}</small>}
    </>
  );
}
export async function logout(everywhere = false) {
  try {
    if (localStorage.getItem(pref + ".owner")) {
      await api("push", {
        portal,
        device: localStorage.getItem(pref),
        enabled: false,
      });
      localStorage.removeItem(pref + ".owner");
    }
  } catch {}
  await api(
    portal ? "portal/logout" : "logout",
    everywhere === true ? { everywhere } : {},
  );
  location.replace(site(portal ? "/portal" : "/"));
}
