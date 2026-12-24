import { hydrateRoot } from "react-dom/client";
import { Site } from "./Site";
import "./site.css";

// Migrate old desk bookmarks and installed shortcuts without intercepting the tour.
if (
  /^#(overview|queue|appointments|history)$/i.test(location.hash) ||
  ((matchMedia("(display-mode: standalone)").matches || navigator.standalone) &&
    !location.hash)
) {
  location.replace("/desk" + location.search + location.hash);
} else {
  hydrateRoot(document.getElementById("site"), <Site />);
}
