const normal = (s) => (s || "").normalize("NFKC").toLowerCase().trim();

export const sameDiagnosis = (a, b) =>
  a.code && b.code
    ? a.code === b.code && a.system === b.system
    : normal(a.name) === normal(b.name);

export const diagnosisText = (x) =>
  [
    x.code && `${x.code} (${x.system})`,
    x.name,
    x.certainty === "Suspected" && "Suspected",
    x.main && "Main diagnosis",
  ]
    .filter(Boolean)
    .join(" · ");

/** Codes that start with the text come first, then names holding every word. */
export function searchDiagnoses(list, text, limit = 8) {
  const query = normal(text);
  if (!query) return [];
  const words = query.split(/\s+/);
  const byCode = [],
    byName = [];
  for (const x of list) {
    if (normal(x.code).startsWith(query)) byCode.push(x);
    else {
      const name = normal(x.name);
      if (words.every((w) => name.includes(w))) byName.push(x);
    }
  }
  byCode.sort((a, b) => a.code.localeCompare(b.code));
  byName.sort((a, b) => a.name.length - b.name.length);
  return [...byCode, ...byName].slice(0, limit);
}

/** Which listed diseases a diagnosis falls under. The server decides again on signing. */
export function diseasesFor(rules, item) {
  if (!rules || new RegExp(rules.past, "i").test(item.name)) return [];
  const code = item.system === "ICD-10" ? item.code : "";
  return rules.rules
    .filter(
      ([, words, codes]) =>
        new RegExp(words, "i").test(item.name) ||
        codes.split(" ").some((c) => code === c || code.startsWith(c + ".")),
    )
    .map(([title]) => title);
}

/** Listed diseases the notes mention that are not among the diagnoses yet. */
export function mentionedDiseases(rules, text, items) {
  if (!rules || !text?.trim()) return [];
  const covered = items.flatMap((x) => diseasesFor(rules, x));
  return rules.rules
    .filter(
      ([title, words]) =>
        rules.separate.includes(title) &&
        !covered.includes(title) &&
        [...text.matchAll(new RegExp(words, "gi"))].some((m) => {
          const before = text
            .slice(0, m.index)
            .split(/[.;\n]/)
            .at(-1);
          return !(
            new RegExp(rules.denial, "i").test(before) ||
            new RegExp(rules.past, "i").test(before)
          );
        }),
    )
    .map(([title]) => title);
}

/** One code per line: the code, then its name, then an optional WHO link. */
export function parseCodes(text) {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const m = line.match(/^"?([^",;\t]+)"?\s*[,;\t]\s*(.+)$/);
      if (!m) return { code: line, name: "" };
      let name = m[2].trim(),
        link = "";
      const url = name.match(/^(.*?)["]?\s*[,;\t]\s*"?(https?:\/\/\S+?)"?$/);
      if (url) [, name, link] = url;
      name = name.replace(/^"|"$/g, "").replace(/""/g, '"').trim();
      return { code: m[1].trim(), name, ...(link ? { link } : {}) };
    });
}
