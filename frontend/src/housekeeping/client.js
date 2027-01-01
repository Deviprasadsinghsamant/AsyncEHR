import { api, uuid } from "../shared/api";

export const ask = (action, data = {}) =>
  api("v2/housekeeping/read", { action, data, request_id: uuid() });
