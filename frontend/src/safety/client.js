import { api, uuid } from "../shared/api";

export const readSafety = (action, data = {}) =>
  api("v2/safety/read", { action, data, request_id: uuid() });
