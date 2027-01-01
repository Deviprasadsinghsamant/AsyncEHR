// Sums and lookups for the pharmacy screens. The server works out every amount
// again, and tests/pharmacy_bills.json holds examples both sides must match.
export const OPEN = "No prescription needed";

export function lineAmounts(mrp, size, units, percent, rate, registered) {
  const gross = Math.floor((mrp * units) / size),
    discount = Math.floor((gross * percent) / 100),
    net = gross - discount,
    taxable = registered
      ? Math.floor((net * 200 + 100 + rate) / (2 * (100 + rate)))
      : net;
  return { gross, discount, net, taxable, tax: net - taxable };
}

/** Rounded down to a whole rupee, so a bill never passes the MRP. */
export const payable = (total) =>
  total >= 100 ? total - (total % 100) : total;

const plain = (s) => (s || "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** The batch that expires last is usually the newest, with the current MRP. */
export const latestBatch = (item) =>
  Object.values(item.batches)
    .sort((a, b) => a.expiry.localeCompare(b.expiry))
    .at(-1);

/** Batches that may be sold, the earliest expiry first. */
export const sellable = (item, today) =>
  Object.values(item.batches)
    .filter((b) => b.units > 0 && b.expiry >= today)
    .sort((a, b) => a.expiry.localeCompare(b.expiry));

export const unitsLeft = (item, today) =>
  sellable(item, today).reduce((n, b) => n + b.units, 0);

/** Split a quantity over batches. `short` is what the stock cannot cover. */
export function allot(item, units, today, batch = "") {
  const lines = [];
  let left = units;
  for (const b of sellable(item, today)) {
    if (batch && b.id !== batch) continue;
    // A pack that must stay whole is taken from one batch.
    const most = item.loose ? b.units : b.units - (b.units % b.size);
    const take = Math.min(left, most);
    if (take > 0) lines.push({ batch: b, units: take });
    left -= take;
    if (!left) break;
  }
  return { lines, short: left };
}

const code = (s) => s.replace(/^0+/, "");

/** An exact barcode, then names that start with the text, then any other match. */
export function findItems(items, text, limit = 8) {
  const words = text.toLowerCase().trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const scanned = parseScan(text).code;
  const live = items.filter((x) => x.active);
  const exact = scanned
    ? live.filter((x) => x.barcode && code(x.barcode) === code(scanned))
    : [];
  if (exact.length) return exact;
  const found = live.filter((x) => {
    const all = [x.name, x.ingredient, x.maker].join(" ").toLowerCase();
    return words.every((w) => all.includes(w));
  });
  const first = (x) => (x.name.toLowerCase().startsWith(words[0]) ? 0 : 1);
  return found
    .sort((a, b) => first(a) - first(b) || a.name.localeCompare(b.name))
    .slice(0, limit);
}

/**
 * Read what a scanner types. A plain barcode gives the code. A square code on a
 * pack can also hold the lot and the expiry.
 */
export function parseScan(text) {
  let s = text.trim().replace(/^\][A-Za-z]\d/, "");
  if (/^\d{8,14}$/.test(s)) return { code: s };
  const found = {};
  const fixed = { "01": 14, 11: 6, 13: 6, 15: 6, 17: 6 };
  const bracketed = s.startsWith("(");
  while (s) {
    const m = bracketed ? s.match(/^\((\d{2})\)/) : s.match(/^(\d{2})/);
    if (!m) return {};
    s = s.slice(m[0].length);
    let value;
    if (fixed[m[1]]) {
      value = s.slice(0, fixed[m[1]]);
      if (!new RegExp(`^\\d{${fixed[m[1]]}}$`).test(value)) return {};
      s = s.slice(value.length).replace(/^\x1d/, "");
    } else if (m[1] === "10" || m[1] === "21") {
      value = s.split(bracketed ? "(" : "\x1d")[0];
      s = s.slice(value.length).replace(/^\x1d/, "");
    } else return {};
    if (m[1] === "01") found.code = value;
    if (m[1] === "10") found.lot = value;
    if (m[1] === "17")
      found.expiry = `20${value.slice(0, 2)}-${value.slice(2, 4)}`;
  }
  return found.code ? found : {};
}

/** The pharmacy's stock for one prescribed medicine, linked entries first. */
export function matches(items, medicine, today) {
  const live = items.filter((x) => x.active);
  const linked = live.filter((x) => x.medicine === medicine.id);
  const named = live.filter(
    (x) =>
      !linked.includes(x) &&
      (plain(x.name) === plain(medicine.name) ||
        (medicine.ingredient &&
          plain(x.ingredient).includes(plain(medicine.ingredient)))),
  );
  const stocked = (x) => (unitsLeft(x, today) ? 0 : 1);
  return [...linked, ...named].sort(
    (a, b) =>
      linked.includes(b) - linked.includes(a) || stocked(a) - stocked(b),
  );
}

/** The first number in "10 tablets", or nothing. */
export const quantity = (text) =>
  Number(/^\s*(\d{1,4})\b/.exec(text || "")?.[1]) || "";

/** What to order so the shelf is full again. */
export function toOrder(items, today) {
  return items
    .filter((x) => x.active && x.target > 0)
    .map((x) => {
      const left = unitsLeft(x, today);
      return {
        item: x,
        left,
        packs: Math.ceil((x.target - left - x.ordered) / x.size),
      };
    })
    .filter((r) => r.left + r.item.ordered <= r.item.reorder && r.packs > 0)
    .sort((a, b) => a.left - b.left);
}

/** Batches that need attention, the worst first. */
export function expiring(items, today, days = 90) {
  const until = new Date(Date.parse(today) + days * 86400000)
    .toISOString()
    .slice(0, 10);
  return items
    .flatMap((item) =>
      Object.values(item.batches)
        .filter((b) => b.units > 0 && b.expiry <= until)
        .map((batch) => ({ item, batch, expired: batch.expiry < today })),
    )
    .sort((a, b) => a.batch.expiry.localeCompare(b.batch.expiry));
}

// A blank is refused, so a prescription medicine is never listed by accident.
const schedules = {
  no: OPEN,
  otc: OPEN,
  h: "Schedule H",
  h1: "Schedule H1",
};

/** Medicines pasted from a spreadsheet, one per line. */
export function parseMedicines(text) {
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const [name, maker, unit, size, schedule, rate, reorder] = (
        l.includes("\t") ? l.split("\t") : l.split(",")
      ).map((v) => v.trim());
      const level = Number(reorder) || 0;
      return {
        name,
        maker: maker || "",
        unit: unit || "",
        size: Number(size) || 0,
        // An unknown word is kept, so the server refuses it instead of guessing.
        schedule:
          schedules[plain(schedule).replace(/^schedule/, "")] ?? schedule,
        rate: /^\d+%?$/.test(rate || "") ? parseInt(rate, 10) : -1,
        reorder: level,
        target: level * 3,
        loose: true,
        ingredient: "",
        medicine: "",
        hsn: "",
        barcode: "",
        rack: "",
      };
    });
}

/** "1 box" and "2 boxes", for units people type themselves. */
export const count = (n, unit) =>
  n === 1
    ? "1 " + unit
    : `${n} ${unit
        .replace(/([^aeiou])y$/, "$1ie")
        .replace(/(s|x|ch|sh)$/, "$1e")
        .replace(/$/, "s")}`;

/** Rows for a spreadsheet. A leading sign would be read as a formula. */
export const csv = (rows) =>
  rows
    .map((r) =>
      r
        .map((v) => {
          const s = String(v ?? "");
          const safe = /^[=+\-@\t\r]/.test(s) && !/^-?\d/.test(s) ? "'" + s : s;
          return '"' + safe.replaceAll('"', '""') + '"';
        })
        .join(","),
    )
    .join("\r\n");
