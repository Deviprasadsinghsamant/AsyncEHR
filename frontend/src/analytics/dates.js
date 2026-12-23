export const presets = [
  "Today",
  "Yesterday",
  "Last 7 days",
  "This month",
  "Last month",
  "Custom date",
  "Custom range",
];
export function shift(day, by) {
  const d = new Date(day + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + by);
  return d.toISOString().slice(0, 10);
}
export function period(today, preset) {
  const first = today.slice(0, 8) + "01";
  let start = today,
    end = today;
  if (preset === "Yesterday") start = end = shift(today, -1);
  if (preset === "Last 7 days") start = shift(today, -6);
  if (preset === "This month") start = first;
  if (preset === "Last month") {
    end = shift(first, -1);
    start = end.slice(0, 8) + "01";
  }
  return { start, end };
}
