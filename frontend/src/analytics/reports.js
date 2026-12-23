import { period } from "./dates.js";

export const types = {
  overview: "Clinic overview",
  finance: "Financial activity",
  flow: "Patient flow",
  appointments: "Appointments",
  clinical: "Clinical activity",
};
export const cacheName = "clinic.reports.v1";
export function requestFor(today, selection) {
  const { kind, preset, start, end } = selection;
  if (!kind || !preset) return null;
  const range = preset.startsWith("Custom")
    ? { start, end: preset === "Custom date" ? start : end }
    : period(today, preset);
  if (
    !range.start ||
    !range.end ||
    range.end < range.start ||
    Date.parse(range.end) - Date.parse(range.start) > 91 * 86400000 ||
    range.end > today
  )
    return null;
  return { kind, ...range };
}
export function matches(data, query) {
  return (
    !!query &&
    data.kind === query.kind &&
    data.start === query.start &&
    data.end === query.end
  );
}
export function remember(history, data, preset) {
  return [
    { data, preset },
    ...history.filter((x) => !matches(x.data, data)),
  ].slice(0, 8);
}
export function readHistory(session) {
  try {
    const saved = JSON.parse(sessionStorage.getItem(cacheName));
    if (session && saved?.session === session && Array.isArray(saved.history))
      return saved.history;
    sessionStorage.removeItem(cacheName);
  } catch {}
  return [];
}
export function saveHistory(session, history) {
  try {
    sessionStorage.setItem(cacheName, JSON.stringify({ session, history }));
  } catch {}
}
export function restore(today, saved) {
  if (!saved) return { kind: "", preset: "", start: "", end: "" };
  const { kind, start, end } = saved.data;
  const selected = { kind, start, end, preset: saved.preset };
  if (!matches(saved.data, requestFor(today, selected)))
    selected.preset = start === end ? "Custom date" : "Custom range";
  return selected;
}
