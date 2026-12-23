export const forms = [
  { value: "", label: "Select form (optional)" },
  "Tablet",
  "Capsule",
  "Suspension",
  "Syrup",
  "Solution",
  "Mouthwash",
  "Gel",
  "Ointment",
  "Cream",
  "Paste",
  "Spray",
  "Drops",
  "Powder",
  "Injection",
  "Lozenge",
  "Other",
];
export const routes = [
  { value: "", label: "Select route (optional)" },
  "Oral",
  "Topical",
  "Buccal",
  "Sublingual",
  "Oromucosal",
  "Dental",
  "Inhaled",
  "Intramuscular",
  "Intravenous",
  "Subcutaneous",
  "Local infiltration",
  "Other",
];
export const variant = (m) =>
  [m.name, m.strength, m.form, m.ingredient, m.route]
    .filter(Boolean)
    .join(" · ");
