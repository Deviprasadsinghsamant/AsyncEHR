import { chooseDesk } from "../shared/jobs";
import { site } from "../shared/paths";

// Carry only opaque references between screens. The destination reauthorises every read.
export function goToWork(row) {
  const { kind, id, lane, ward, module, facility, dental, tab, job } = row;
  if (kind === "order") chooseDesk(job);
  const pages = {
    order: "/diagnostics",
    booking: "/bookings",
    transfer: "/transfers",
    safety: "/safety",
    shift: "/billing",
    tariff: "/billing",
    account: "/billing",
    ward: "/wards",
    wardFollow: "/wards",
    wardSetup: "/wards",
    pharmacy: "/pharmacy",
    counter: "/pharmacy",
    housekeeping: "/housekeeping",
    roster: "/roster",
    hospital: "/hospital",
    intake: "/nursing",
    referral: "/desk",
    queue: "/desk",
    appointment: "/desk",
    draft: "/desk",
    settings: "/desk/settings",
    inbox: "/care",
  };
  const token = [
    kind,
    id,
    tab || lane || ward || module || facility || "",
  ].join(".");
  const path = site(pages[kind]);
  const hash =
    kind === "draft" && dental
      ? "#draft-" + id
      : kind === "inbox"
        ? "#inbox"
        : "#work-" + token;
  const url = (kind === "draft" && dental ? site("/care") : path) + hash;
  if (url.split("#")[0] === location.pathname) {
    history.replaceState(null, "", url);
    location.reload();
  } else location.assign(url);
}

export function takeTarget() {
  const match = location.hash.match(
    /^#work-([a-zA-Z]+)\.([a-f0-9]{32}|setup)\.([a-z0-9-]{0,40})$/,
  );
  if (!match) return {};
  history.replaceState(null, "", location.pathname);
  return { kind: match[1], id: match[2], context: match[3] };
}
