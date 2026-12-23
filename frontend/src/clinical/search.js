// Deliberately pure: no storage, requests, analytics or patient context.
const normalize = (text) => text.normalize("NFKC").toLowerCase().trim();
export function medicineIndex(items) {
  return items
    .filter((item) => item.active)
    .map((item) => ({
      item,
      tokens: normalize(
        [
          item.name,
          item.ingredient,
          item.strength,
          item.form,
          item.route,
          item.alias,
        ].join(" "),
      ),
      name: normalize(item.name),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export function searchMedicines(index, value, limit = 15) {
  const query = normalize(value),
    parts = query.split(/\s+/);
  const prefix = [],
    other = [];
  for (const row of index) {
    if (row.name.startsWith(query)) {
      prefix.push(row.item);
      if (prefix.length === limit) break;
    } else if (
      other.length < limit &&
      parts.every((term) => row.tokens.includes(term))
    ) {
      other.push(row.item);
    }
  }
  return prefix.concat(other).slice(0, limit);
}
