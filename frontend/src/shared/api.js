import { cacheName } from "../analytics/reports";
import { site, page, base } from "./paths";
import { deskFor } from "./jobs";
export const portal = page === "/portal";
export const demographics = (person) =>
  person.dob
    ? "Born " + dateText(person.dob)
    : person.age != null
      ? "Age " +
        person.age +
        (person.ageAt ? " · recorded " + dateText(person.ageAt) : "")
      : "Age not recorded";
const channel = window.BroadcastChannel
  ? new BroadcastChannel(base + (portal ? "portal-session" : "staff-session"))
  : null;
function clearReports() {
  if (!portal)
    try {
      sessionStorage.removeItem(cacheName);
    } catch {}
}
window.addEventListener("expired", clearReports);
if (channel)
  channel.onmessage = () => window.dispatchEvent(new Event("expired"));
export const uuid = () => crypto.randomUUID();
// Hosting stops a request after 60 seconds, so a longer wait is a lost connection.
async function reach(url, options) {
  try {
    return await fetch(url, {
      ...options,
      signal: AbortSignal.timeout?.(75000),
    });
  } catch (e) {
    throw Object.assign(
      new Error(
        !navigator.onLine
          ? "You are offline. Reconnect to the internet, then try again."
          : options.method === "GET"
            ? "Unable to connect. Check your internet and try again."
            : "The connection was lost. Refresh to check whether this was saved before trying again.",
      ),
      { cause: e, offline: true },
    );
  }
}
export async function api(path, body, extra = {}) {
  const file = body instanceof File;
  const res = await reach(site("/api/" + path), {
    method: body === undefined ? "GET" : "POST",
    headers: {
      ...(["dictation", "clinical-options"].includes(path)
        ? { "X-Request-ID": uuid() }
        : {}),
      "X-Clinic": "1",
      "X-Clinic-Protocol": "2",
      "X-Clinic-Desk": deskFor(page, path),
      ...extra,
      "Content-Type": file ? body.type : "application/json",
    },
    body: file ? body : JSON.stringify(body),
    cache: "no-store",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.headers.get("X-Feature-Denied")) {
      clearReports();
      window.dispatchEvent(
        new CustomEvent("feature-denied", { detail: data.detail }),
      );
    }
    const target = res.headers.get("X-Workspace");
    if (
      ["diagnostics", "billing", "pharmacy"].includes(target) &&
      page !== "/" + target
    )
      location.replace(site("/" + target));
    if (res.headers.get("X-Workspace") === "nursing" && page !== "/nursing")
      location.replace(site("/nursing"));
    if (
      res.headers.get("X-Workspace") === "desk" &&
      page !== "/desk" &&
      page !== "/"
    )
      location.replace(site("/"));
    if (
      res.headers.get("X-Workspace") === "directory" &&
      page !== "/desk/settings"
    )
      location.replace(site("/desk/settings"));
    if (res.status === 423) window.dispatchEvent(new Event("locked"));
    if (res.status === 401 && !path.endsWith("login"))
      window.dispatchEvent(new Event("expired"));
    throw Object.assign(
      new Error(
        typeof data.detail === "string"
          ? data.detail
          : "Unable to complete request. Refresh to check before retrying.",
      ),
      {
        status: res.status,
        busy: res.headers.get("X-Assistant") === "busy",
      },
    );
  }
  if (
    ["login", "portal/login", "logout", "portal/logout"].includes(path) ||
    (path === "portal/privacy" && body.action === "change-password")
  )
    channel?.postMessage("reset");
  if (path === "login" || path === "logout") clearReports();
  return data;
}
export function act(action, data = {}, patient = "", version = -1) {
  return api(portal ? "portal" : "care", {
    action,
    request_id: uuid(),
    patient,
    version,
    data,
  });
}
export const money = (paise) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
  }).format((paise || 0) / 100);
export const paise = (value) => Math.round(Number(value) * 100);
export const dateText = (day) =>
  new Date(day).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  });
export const clock = (t) =>
  new Date(
    t.length === 5 ? "2020-01-01T" + t + ":00+05:30" : t,
  ).toLocaleTimeString("en-IN", {
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });
