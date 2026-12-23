export function visitSections(hasCatalogue) {
  return [
    ["notes", "Notes"],
    ["assessment", "Assessment"],
    ...(hasCatalogue ? [["treatment", "Plan"]] : []),
    ["teeth", "Dental chart"],
    ...(hasCatalogue ? [["prescription", "Prescription"]] : []),
    ["investigations", "Tests"],
  ].map(([id, label]) => ({ id, label }));
}
export function sectionAtViewport(
  sections,
  topFor,
  edge,
  fallback = sections[0].id,
) {
  return (
    sections.filter((item) => topFor(item.id) <= edge).at(-1)?.id || fallback
  );
}
