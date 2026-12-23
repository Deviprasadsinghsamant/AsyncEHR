const normalize = (text) =>
  text
    .normalize("NFKC")
    .toLowerCase()
    .trim()
    .replace(/\s+/g, " ")
    .replace(/[.]$/, "");
export function matchingRules(assessment, catalog) {
  if (!assessment || !catalog?.protocols) return [];
  const phrase = normalize(assessment);
  return catalog.protocols
    .filter((r) => r.active && normalize(r.phrase) === phrase)
    .map((rule) => ({
      rule,
      medicine: catalog.medicines.find(
        (m) => m.active && m.id === rule.medicine,
      ),
    }))
    .filter(({ rule, medicine }) => medicine || rule.test);
}
