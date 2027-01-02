import { api, uuid } from "../shared/api";

export const ask = (action, data = {}) =>
  api("v2/roster/read", { action, data, request_id: uuid() });
