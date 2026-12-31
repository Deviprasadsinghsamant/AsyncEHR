import { useEffect, useState } from "react";
import { Button } from "./UI";
import { page } from "./paths";
import "./connection.css";

const HOUR = 3600000;

export function Connection() {
  const [offline, set] = useState(!navigator.onLine),
    [updated, announce] = useState(false);
  useEffect(() => {
    const change = () => set(!navigator.onLine);
    window.addEventListener("online", change);
    window.addEventListener("offline", change);
    return () => {
      window.removeEventListener("online", change);
      window.removeEventListener("offline", change);
    };
  }, []);
  useEffect(() => {
    if (!("serviceWorker" in navigator) || page === "/admin") return;
    const worker = navigator.serviceWorker;
    // The first install also takes control, but nothing has changed for the user.
    let running = worker.controller;
    let checked = Date.now();
    const replaced = () => {
      if (running) announce(true);
      running = worker.controller;
    };
    // Clinics leave the desk open for days, so look for a release when they return.
    const look = async () => {
      if (document.hidden || !navigator.onLine || Date.now() - checked < HOUR)
        return;
      checked = Date.now();
      (await worker.getRegistration())?.update().catch(() => {});
    };
    worker.addEventListener("controllerchange", replaced);
    document.addEventListener("visibilitychange", look);
    const timer = setInterval(look, HOUR);
    return () => {
      worker.removeEventListener("controllerchange", replaced);
      document.removeEventListener("visibilitychange", look);
      clearInterval(timer);
    };
  }, []);
  if (!offline && !updated) return null;
  return (
    <div className="connection" role="status">
      {offline ? (
        <span>
          <strong>You are offline.</strong> Changes cannot be saved until the
          internet returns. Keep this screen open.
        </span>
      ) : (
        <>
          <span>
            <strong>A new version is ready.</strong> Save your work, then
            refresh.
          </span>
          <Button onClick={() => location.reload()}>Refresh</Button>
          <Button onClick={() => announce(false)}>Later</Button>
        </>
      )}
    </div>
  );
}
