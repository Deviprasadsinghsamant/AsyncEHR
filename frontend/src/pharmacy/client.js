import { api, uuid } from "../shared/api";

export const ask = (action, data = {}) =>
  api("v2/pharmacy/read", { action, data, request_id: uuid() });

export const exact = (paise) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format((paise || 0) / 100);

/** Packs show a month and a year, so the screens do too. */
export const until = (day) =>
  new Date(day + "T12:00:00+05:30").toLocaleDateString("en-IN", {
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  });

export function download(name, text) {
  const url = URL.createObjectURL(
    new Blob(["\ufeff" + text], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
