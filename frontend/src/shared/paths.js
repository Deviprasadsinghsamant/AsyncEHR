// Tenant links share one origin and retain their clinic on reload.
const path = globalThis.location?.pathname || "/";
export const base = path.match(/^\/c\/org-[a-f0-9]{12}(?=\/)/)?.[0] || "";
export const page = path.slice(base.length);
// A tenant's root is still its desk. The shared root is the product website.
export const deskPath = (prefix) => (prefix ? prefix + "/" : "/desk");
export const site = (url) => {
  if (url === "/" || url?.startsWith("/#"))
    return deskPath(base) + url.slice(1);
  return url?.startsWith("/") && !url.startsWith("/c/") ? base + url : url;
};
