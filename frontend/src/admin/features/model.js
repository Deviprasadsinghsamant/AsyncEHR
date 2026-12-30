export const plans = {
  "clinic@1": "Clinic",
  "multispecialty@1": "Multispecialty",
  "hospital@1": "Hospital",
  "legacy@1": "Existing access",
};
export const limits = {
  doctors: "Active doctors",
  facilities: "Active facilities",
  aiMonthly: "AI requests this month",
};
export const label = (k) => plans[k] + " · v" + k.split("@")[1];
export function ist(ts) {
  if (!ts) return "";
  return new Date(Date.parse(ts) + 19800000).toISOString().slice(0, 16);
}
export const instant = (v) =>
  v ? new Date(v + ":00+05:30").toISOString() : "";
export const stamp = (v) =>
  v ? ist(v).replace("T", " ") + " IST" : "Immediately";
export function editable(cfg, now) {
  return {
    ...cfg,
    overrides: Object.fromEntries(
      Object.entries(cfg.overrides).filter(
        ([, v]) => !v.until || Date.parse(v.until) > Date.parse(now),
      ),
    ),
  };
}
export function reason(info, cfg, key, site = "", role = "") {
  const row = info.registry.find((r) => r.key === key);
  if (cfg.freeze) return "New work paused";
  if (
    [
      "Subscription restricted",
      "Platform stop",
      "Policy needs repair",
    ].includes(info.reasons[key])
  )
    return info.reasons[key];
  if (role && !row.roles.includes(role)) return "Outside this role";
  if (cfg.facilities[site]?.includes(key)) return "Excluded at this facility";
  const mode = cfg.overrides[key]?.mode;
  if (mode === "deny") return "Clinic override";
  if (!mode && !info.plans[cfg.plan].includes(key)) return "Outside package";
  const dep = row.requires.find((k) => reason(info, cfg, k, site));
  return dep
    ? "Requires " + info.registry.find((r) => r.key === dep).title
    : "";
}
export function changes(info, cfg) {
  const old = info.config,
    rows = [];
  function row(name, before, after) {
    if (before !== after) rows.push({ name, before, after });
  }
  row("Package", label(old.plan), label(cfg.plan));
  row(
    "New work",
    old.freeze ? "Paused" : "Allowed",
    cfg.freeze ? "Paused" : "Allowed",
  );
  for (const [key, name] of Object.entries(limits))
    row(
      name,
      old.limits[key] ?? "No package cap",
      cfg.limits[key] ?? "No package cap",
    );
  for (const r of info.registry) {
    const describe = (c) => {
      const v = c.overrides[r.key];
      return v
        ? v.mode + (v.until ? " until " + stamp(v.until) : "")
        : "Inherit";
    };
    row(r.title, describe(old), describe(cfg));
    for (const [id, site] of Object.entries(info.sites)) {
      const desc = (c) =>
        c.facilities[id]?.includes(r.key) ? "Excluded" : "Inherited";
      row(site + " · " + r.title, desc(old), desc(cfg));
    }
  }
  return rows;
}
