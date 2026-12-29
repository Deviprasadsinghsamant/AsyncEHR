import { useEffect, useRef, useState } from "react";
import { site } from "../shared/paths";
import { announced, freshness } from "./freshness";

export async function request(route, post = false, signal) {
  const response = await fetch(site("/api/v2/" + route), {
    method: post ? "POST" : "GET",
    headers: { "X-Clinic": "1", "X-Clinic-Protocol": "2" },
    cache: "no-store",
    signal,
  });
  if (!response.ok)
    throw Object.assign(Error("Unavailable"), { status: response.status });
  return response.json();
}

// The watchdog has its own clock and never waits for a pending network request.
export function useLiveQueue(tv, onSound) {
  const [view, show] = useState({ mode: "loading" });
  const [cycle, retry] = useState(0);
  const sound = useRef(onSound);
  sound.current = onSound;
  useEffect(() => {
    let stopped = false,
      generation = 0,
      timer,
      controller,
      last,
      errors = 0,
      ended = false;
    function blank(mode) {
      last = null;
      show({ mode });
    }
    function cancel() {
      generation++;
      clearTimeout(timer);
      controller?.abort();
    }
    function watchdog() {
      if (!last || (tv && !last.data.rooms.length)) return;
      const mode = freshness(performance.now() - last.at, last.limit);
      if (mode === "expired") blank(last.data.manual ? "manual" : "expired");
      else if (mode === "stale" && !last.stale) {
        last.stale = true;
        show({ mode, data: last.data });
      }
    }
    async function poll() {
      if (stopped || ended || document.hidden) return;
      cancel();
      const stamp = generation,
        at = performance.now();
      controller = new AbortController();
      const current = controller;
      const deadline = setTimeout(() => current.abort(), 10000);
      try {
        const data = await request(
          tv ? "display/board" : "me/queue",
          false,
          current.signal,
        );
        if (stamp !== generation || stopped || document.hidden) return;
        const limit = tv
          ? Date.parse(data.validUntil) - Date.parse(data.asOf)
          : 60000;
        if (!Number.isFinite(limit) || performance.now() - at >= limit)
          throw Error("Expired");
        if (
          tv &&
          last &&
          !errors &&
          !last.stale &&
          announced(last.data, data)
        ) {
          data.rooms.forEach((row) => {
            row.highlight = announced(last.data, { rooms: [row] });
          });
          try {
            sound.current?.();
          } catch {
            /* Audio is optional. Keep the confirmed board visible. */
          }
        }
        errors = 0;
        last = { at, limit, data };
        show({ data, mode: "live" });
        if (!tv && !data.tickets.length) {
          ended = true;
          last = null;
          return;
        }
        if (!tv && data.manual) return;
        const period = tv
          ? data.rooms.length
            ? 15000
            : Math.min(300000, limit)
          : 25000;
        timer = setTimeout(
          poll,
          Math.max(
            1000,
            period + Math.random() * 1500 - 750 - (performance.now() - at),
          ),
        );
      } catch (error) {
        if (stamp !== generation || stopped) return;
        if ([401, 403].includes(error.status)) {
          ended = true;
          blank(tv ? "pair" : "denied");
          if (!tv) window.dispatchEvent(new Event("expired"));
          return;
        }
        errors++;
        if (!last) blank("expired");
        timer = setTimeout(
          poll,
          Math.min(60000, 5000 * 2 ** Math.min(errors - 1, 4)) +
            Math.random() * 1000,
        );
      } finally {
        clearTimeout(deadline);
      }
    }
    function resume() {
      if (ended) return;
      cancel();
      blank("loading");
      if (!document.hidden && navigator.onLine) poll();
      else if (!document.hidden) blank("expired");
    }
    function hide() {
      if (ended) return;
      cancel();
      blank("loading");
    }
    function offline() {
      cancel();
      errors++;
      if (!ended && !last) blank("expired");
    }
    const watch = setInterval(watchdog, 250);
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", resumePage);
    window.addEventListener("online", resume);
    window.addEventListener("offline", offline);
    function resumePage(e) {
      if (e.persisted) resume();
    }
    resume();
    return () => {
      stopped = true;
      cancel();
      clearInterval(watch);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", resumePage);
      window.removeEventListener("online", resume);
      window.removeEventListener("offline", offline);
    };
  }, [tv, cycle]);
  return { ...view, refresh: () => retry((n) => n + 1) };
}
