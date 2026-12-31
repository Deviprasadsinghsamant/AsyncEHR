function mentioned(text, pattern, denial) {
  return [...text.matchAll(new RegExp(pattern, "gi"))].some(
    (m) => !new RegExp(denial, "i").test(text.slice(0, m.index)),
  );
}
/** The same checks the server makes when the order is signed. */
export function orderAlerts(context, name = "", category, draft = {}) {
  if (!context) return { risks: [] };
  const today = context.notes.map((k) => draft[k] || "").join("\n");
  const known = (key) =>
    context.risks[key] ||
    (mentioned(today, context.hints[key], context.denial) && [
      context.labels[key],
      "Mentioned in today's notes",
    ]);
  const wanted = name.trim().toLowerCase();
  const keys =
    category === "Imaging"
      ? context.rules
          .filter(([pattern]) => new RegExp(pattern, "i").test(name))
          .flatMap(([, list]) => list)
      : [];
  return {
    earlier: context.recent.find((r) => r.name.toLowerCase() === wanted),
    risks: [...new Set(keys)].map(known).filter(Boolean),
  };
}
export const unanswered = (context, item, draft) => {
  const { earlier, risks } = orderAlerts(
    context,
    item.name,
    item.category,
    draft,
  );
  return (
    (earlier && !item.repeat) || (risks.length > 0 && !item.precaution?.trim())
  );
};
