/** Small rules for the roster screens, kept apart so they can be tested. */

export const OFF = "off";
export const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const fullDays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export const parts = (cell) => (!cell || cell === OFF ? [] : cell.split("+"));

const noon = (day) => new Date(day + "T12:00:00Z");
export function addDays(day, n) {
  const d = noon(day);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
export const mondayOf = (day) =>
  addDays(day, -((noon(day).getUTCDay() + 6) % 7));

const say = (day, options) =>
  noon(day).toLocaleDateString("en-IN", { ...options, timeZone: "UTC" });
/** "Mon, 4 Jan" */
export const shortDay = (day) =>
  say(day, { weekday: "short", day: "numeric", month: "short" });
export const plainDay = (day) => say(day, { day: "numeric", month: "short" });
export function weekText(days) {
  const last = say(days[6], {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return `${plainDay(days[0])} – ${last}`;
}
export const range = (from, through) =>
  from === through
    ? shortDay(from)
    : `${shortDay(from)} – ${shortDay(through)}`;

export function hours(n) {
  const whole = Math.floor(n / 60),
    rest = n % 60;
  return rest ? `${whole} h ${rest} min` : `${whole} h`;
}
/** Hours as a decimal number, for spreadsheets and payroll. */
export const decimal = (n) => Math.round((n / 60) * 100) / 100;

export const dayCount = (n) => `${n} ${n === 1 ? "day" : "days"}`;

/** What one tap does to a day: set the shift, add it, or take it away again. */
export function tap(cell, brush, also) {
  if (brush === OFF || brush === "") return cell === brush ? "" : brush;
  const now = parts(cell);
  if (now.includes(brush)) return now.filter((x) => x !== brush).join("+");
  return also && now.length ? [...now, brush].join("+") : brush;
}

/** People at work for each shift of one day. Full days of leave do not count. */
export const staffed = (rows, day, shift) =>
  rows.filter(
    (r) =>
      // "s1~1" is shift s1 with the times it had before a change.
      parts(r.cells[day]).some((k) => k.split("~")[0] === shift) &&
      (!r.leave[day] || r.leave[day].endsWith("half)")),
  ).length;

export const words = (cell, shifts) =>
  cell === OFF
    ? "day off"
    : parts(cell)
        .map((k) => shifts.find((s) => s.id === k)?.name || "earlier shift")
        .join(" and ") || "nothing planned";

const two = (n) => String(n).padStart(2, "0");
const stamp = (day, time) =>
  day.replaceAll("-", "") + "T" + time.replace(":", "") + "00";
const clean = (text) =>
  text.replace(/([\\;,])/g, "\\$1").replace(/\r?\n/g, " ");

/** A calendar file with someone's own shifts, for the calendar on their phone. */
export function calendar(days, clinic, made = new Date()) {
  const now = made.toISOString().replace(/[-:]|\.\d+/g, "");
  const events = days
    .filter((d) => !d.whole)
    .flatMap((d) =>
      d.shifts.map((s) => [
        "BEGIN:VEVENT",
        `UID:${d.date}-${s.id}-${two(s.starts.slice(0, 2))}@roster`,
        "DTSTAMP:" + now,
        "DTSTART;TZID=Asia/Kolkata:" + stamp(d.date, s.starts),
        "DTEND;TZID=Asia/Kolkata:" +
          stamp(s.ends <= s.starts ? addDays(d.date, 1) : d.date, s.ends),
        "SUMMARY:" + clean(s.name),
        "LOCATION:" + clean(clinic),
        "END:VEVENT",
      ]),
    );
  return [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Duty roster//EN",
    "BEGIN:VTIMEZONE",
    "TZID:Asia/Kolkata",
    "BEGIN:STANDARD",
    "DTSTART:19700101T000000",
    "TZOFFSETFROM:+0530",
    "TZOFFSETTO:+0530",
    "END:STANDARD",
    "END:VTIMEZONE",
    ...events.flat(),
    "END:VCALENDAR",
    "",
  ].join("\r\n");
}

/** Shifts of a colleague that someone could take in exchange. */
export const takeable = (person, today) =>
  Object.entries(person?.days || {})
    .filter(([day]) => day >= today)
    .sort(([a], [b]) => a.localeCompare(b))
    .flatMap(([day, shifts]) =>
      shifts.map((s) => ({
        value: day + "|" + s.id,
        label: `${shortDay(day)} · ${s.name} ${s.starts}–${s.ends}`,
      })),
    );

/** Hours and minutes typed as a number of hours, such as 7.5. */
export function toMinutes(text) {
  const n = Number(text);
  if (!Number.isFinite(n) || n < 0)
    throw Error("Enter hours, such as 8 or 7.5.");
  return Math.round(n * 60);
}

export const signed = (n) => (n > 0 ? "+" : "") + n;
