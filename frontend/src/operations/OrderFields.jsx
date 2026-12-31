import { Button, Field } from "../shared/UI";
import { OrderAlerts } from "./OrderAlerts";
export const sides = [
  "Unspecified",
  "Left",
  "Right",
  "Bilateral",
  "Midline",
  "Not applicable",
];
function internal(capabilities, category) {
  return (
    capabilities?.[
      category === "Imaging" ? "diagnostics.imaging" : "diagnostics.lab"
    ] !== false
  );
}
export function ordered(draft, services, catalog, capabilities) {
  return (draft.tests || []).map((name) => {
    const service = services.find(
      (s) => s.name.toLowerCase() === name.toLowerCase(),
    );
    const match = catalog?.tests?.find(
      (s) => s.name.toLowerCase() === name.toLowerCase() && s.active,
    );
    const prior = draft.orderDetails?.find((x) => x.name === name);
    const category =
      service?.category ||
      (match?.category === "Imaging" ? "Imaging" : "Laboratory");
    return {
      name,
      category,
      destination: internal(capabilities, category) ? "In-house" : "External",
      priority: "Routine",
      side: "Unspecified",
      instructions: "",
      site: "",
      ...prior,
    };
  });
}
export function OrderFields({
  draft,
  services,
  update,
  catalog,
  capabilities,
  alerts,
}) {
  const items = ordered(draft, services, catalog, capabilities);
  return (
    <>
      {items.map((item) => {
        const service = services.find(
          (x) => x.name.toLowerCase() === item.name.toLowerCase(),
        );
        function set(k, v) {
          update(
            "orderDetails",
            items.map((x) =>
              x === item
                ? {
                    ...item,
                    [k]: v,
                    ...(k === "category"
                      ? {
                          site: "",
                          side: "Unspecified",
                          ...(!internal(capabilities, v)
                            ? { destination: "External" }
                            : {}),
                        }
                      : {}),
                  }
                : x,
            ),
          );
        }
        const field = (k, label, options) => (
          <Field
            name={k}
            label={label}
            value={item[k]}
            onChange={(e) => set(k, e.target.value)}
            optional
            options={options}
            maxLength={k === "instructions" ? 500 : 100}
          />
        );
        return (
          <article key={item.name} className="orderSpec stack">
            <header>
              <strong>{item.name}</strong>
              <Button
                onClick={() =>
                  update(
                    "tests",
                    draft.tests.filter((t) => t !== item.name),
                  )
                }
              >
                Remove
              </Button>
            </header>
            <small>
              {service
                ? [service.code, service.department, service.requirements]
                    .filter(Boolean)
                    .join(" · ")
                : "Custom request · in-house work requires price review"}
            </small>
            <OrderAlerts
              context={alerts}
              name={item.name}
              category={item.category}
              value={item}
              change={set}
              draft={draft}
            />
            <div className="grid">
              {service ? (
                <strong>{service.category}</strong>
              ) : (
                field("category", "Type", ["Laboratory", "Imaging"])
              )}
              {field("priority", "Priority", ["Routine", "Urgent"])}
              {field(
                "destination",
                "Destination",
                internal(capabilities, item.category) ||
                  item.destination === "In-house"
                  ? ["In-house", "External"]
                  : ["External"],
              )}
              {!internal(capabilities, item.category) && (
                <small>
                  In-house service unavailable. Review external referral before
                  signing.
                </small>
              )}
              {field("instructions", "Instructions")}
              {item.category === "Imaging" && (
                <>
                  {field("site", "Anatomical site")}
                  {field("side", "Side", sides)}
                </>
              )}
            </div>
          </article>
        );
      })}
    </>
  );
}
