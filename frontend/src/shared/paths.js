// Tenant links share one origin and retain their clinic on reload.
const path = globalThis.location?.pathname || "/";
export const base = path.match(/^\/c\/org-[a-f0-9]{12}(?=\/)/)?.[0] || "";
export const page = path.slice(base.length);
export const site = (url) =>
  url?.startsWith("/") && !url.startsWith("/c/") ? base + url : url;
