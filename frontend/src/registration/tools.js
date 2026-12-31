import Papa from "papaparse";
import jsQR from "jsqr";

export async function scan(file) {
  if (!file || file.size > 12 * 1024 * 1024)
    throw Error("Choose an image up to 12 MB.");
  const img = await createImageBitmap(file);
  const scale = Math.min(1, 1400 / Math.max(img.width, img.height));
  const canvas = document.createElement("canvas");
  canvas.width = img.width * scale;
  canvas.height = img.height * scale;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  img.close();
  return decode(ctx);
}
export function decode(ctx) {
  const canvas = ctx.canvas;
  const { data, width, height } = ctx.getImageData(
    0,
    0,
    canvas.width,
    canvas.height,
  );
  const value = jsQR(data, width, height)?.data;
  if (!/^AE-[A-F0-9]{16}$/i.test(value || ""))
    throw Error(
      "No patient QR found. Try a clearer image or enter the card code.",
    );
  return value;
}
const columns = [
  "external_id",
  "name",
  "phone",
  "dob",
  "age",
  "summary",
  "visit_date",
];
export function template(fields) {
  return Papa.unparse([[...columns, ...fields.map((f) => f.label)]], {
    escapeFormulae: true,
  });
}
export async function parseFile(file, { revision, fields }) {
  if (!file || file.size > 1024 * 1024)
    throw Error("Use a CSV file up to 1 MB.");
  const { data, errors, meta } = Papa.parse(await file.text(), {
    header: true,
    skipEmptyLines: "greedy",
    transformHeader: (h) => h.trim(),
    delimiter: ",",
  });
  if (
    errors.length ||
    !data.length ||
    data.length > 500 ||
    meta.renamedHeaders ||
    !columns.slice(0, 3).every((k) => meta.fields.includes(k))
  )
    throw Error(
      "Check the template headers and column counts. Include 1–500 rows.",
    );
  const unknown = meta.fields.filter(
    (k) => ![...columns, ...fields.map((f) => f.label)].includes(k),
  );
  if (unknown.length)
    throw Error(
      "Unrecognised column " + unknown[0] + ". Use the current template.",
    );
  return data.map((r) => ({
    ...Object.fromEntries(columns.map((k) => [k, r[k]?.trim() || ""])),
    revision,
    fields: fields.map((f) => r[f.label]?.trim() || ""),
  }));
}
