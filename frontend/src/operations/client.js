import { api, uuid } from "../shared/api";
import { useRef, useState } from "react";

export function read(action, data = {}) {
  return api("v2/operations/read", { action, data, request_id: uuid() });
}
export function useCommands(facility, endpoint = "v2/operations") {
  const last = useRef(null),
    [busy, set] = useState(false),
    lock = useRef(false);
  async function post(action, fields = {}) {
    if (lock.current) throw Error("A change is already being saved.");
    lock.current = true;
    set(true);
    const data = { ...fields, facility },
      signature = JSON.stringify([action, data]);
    if (last.current?.signature !== signature)
      last.current = { signature, id: uuid() };
    try {
      const result = await api(endpoint, {
        action,
        data,
        request_id: last.current.id,
      });
      last.current = null;
      return result;
    } finally {
      lock.current = false;
      set(false);
    }
  }
  return { post, busy };
}
export const choices = (items) =>
  Object.entries(items).map(([value, label]) => ({ value, label }));
export function rupees(v) {
  if (!/^\d+(\.\d{1,2})?$/.test(v))
    throw Error("Use rupees and up to two decimal places.");
  const [whole, part = ""] = v.split(".");
  return Number(whole) * 100 + Number(part.padEnd(2, "0"));
}
