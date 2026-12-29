import { api } from "../shared/api";

export const labels = {
  assignment: "Assignment",
  practitioner: "Doctor",
  service: "Service",
  room: "Room",
  department: "Department",
  specialty: "Specialty",
  facility: "Facility",
};
export const tabs = {
  assignment: "Assignments",
  practitioner: "Doctors",
  service: "Services",
  room: "Rooms",
  department: "Departments",
  specialty: "Specialties",
  facility: "Facilities",
};
export const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export async function loadDirectory() {
  const data = await api("v2/directory");
  let offset = data.nextOffset;
  while (offset != null) {
    const more = await api(
      "v2/directory?offset=" + offset + "&token=" + data.token,
    );
    data.items.push(...more.items);
    offset = more.nextOffset;
  }
  return data;
}

export function directoryIndex(data, facility) {
  const byId = new Map(data.items.map((row) => [row.id, row]));
  const name = (id) => byId.get(id)?.name || "Unavailable";
  const group = (kind) =>
    data.items.filter(
      (r) => r.kind === kind && (!r.facility || r.facility === facility),
    );
  const options = (kind, selected) =>
    group(kind)
      .filter((r) => r.id === selected || (r.active && r.enabled !== false))
      .map((r) => ({
        value: r.id,
        label:
          r.name +
          (kind === "practitioner"
            ? " · " + r.role + " · " + r.id.slice(-5)
            : ""),
      }));
  const duties = group("assignment");
  const uncovered = group("service").filter(
    (r) =>
      r.active &&
      !duties.some((a) => a.service === r.id && a.state === "Active"),
  );
  return { byId, name, group, options, uncovered };
}

export function itemPayload(kind, row, fields, form, facility) {
  const base = { kind, id: row?.id || null, active: row?.active ?? true };
  if (["room", "department", "assignment", "service"].includes(kind))
    base.facility = facility;
  if (kind === "assignment") {
    const weekdays = form.getAll("weekday").map(Number);
    if (!weekdays.length) throw Error("Choose at least one weekday.");
    if (fields.opens >= fields.closes)
      throw Error("The shift must end after it starts.");
    if (fields.end && fields.end < fields.start)
      throw Error("Check the end date.");
    if (
      !!fields.leaveFrom !== !!fields.leaveThrough ||
      fields.leaveFrom > fields.leaveThrough ||
      (fields.leaveFrom &&
        (fields.leaveFrom < fields.start ||
          (fields.end && fields.leaveThrough > fields.end)))
    )
      throw Error("Set both leave dates inside this assignment.");
    const {
      practitioner,
      service,
      room,
      start,
      end,
      opens,
      closes,
      leaveFrom,
      leaveThrough,
    } = fields;
    return {
      ...base,
      practitioner,
      service,
      room,
      start,
      end: end || null,
      opens,
      closes,
      weekdays,
      leaveFrom: leaveFrom || null,
      leaveThrough: leaveThrough || null,
    };
  }
  if (kind === "practitioner") {
    if (
      !!fields.registration.trim() !== !!fields.authority.trim() ||
      (fields.validThrough && !fields.registration.trim())
    )
      throw Error("Enter both the issuing body and registration number.");
    return {
      ...base,
      account: row.account,
      registration: fields.registration.trim() || null,
      authority: fields.authority.trim() || null,
      validThrough: fields.validThrough || null,
    };
  }
  base.name = fields.name.trim();
  if (!base.name) throw Error("Enter a name.");
  if (kind === "room") base.resource = fields.resource;
  if (kind === "service")
    Object.assign(base, {
      department: fields.department,
      specialty: fields.specialty,
      duration: Number(fields.duration),
      setup: Number(fields.setup || 0),
      cleanup: Number(fields.cleanup || 0),
      equipment: form.getAll("equipment"),
      fee: fields.fee === "" ? null : Math.round(Number(fields.fee) * 100),
      intake: form.has("intake"),
    });
  return base;
}

export function togglePayload(row) {
  const item = { ...row, active: !row.active };
  delete item.state;
  if (item.kind === "practitioner")
    for (const field of ["name", "role", "enabled"]) delete item[field];
  return item;
}
