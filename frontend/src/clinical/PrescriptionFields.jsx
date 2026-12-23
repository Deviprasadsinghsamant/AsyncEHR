import { useState } from "react";
import { Field } from "../shared/UI";
import { routes } from "./medicineFields";

const labels = {
  dose: "Dose",
  route: "Route",
  timing: "Timing",
  duration: "Duration",
  quantity: "Quantity",
  directions: "Directions",
};
const choices = {
  dose: [
    "½ tablet",
    "1 tablet",
    "2 tablets",
    "1 capsule",
    "2 capsules",
    "2.5 mL",
    "5 mL",
    "10 mL",
    "15 mL",
    "1 application",
    "1 spray",
    "250 mg",
    "400 mg",
    "500 mg",
  ],
  route: routes.slice(1),
  timing: [
    "Once daily",
    "Twice daily",
    "Three times daily",
    "Four times daily",
    "Every 6 hours",
    "Every 8 hours",
    "Every 12 hours",
    "In the morning",
    "At bedtime",
    "Single dose",
  ],
  duration: [
    "One dose",
    "1 day",
    "2 days",
    "3 days",
    "5 days",
    "7 days",
    "10 days",
    "14 days",
    "4 weeks",
  ],
  quantity: [
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
    "12",
    "14",
    "15",
    "20",
    "21",
    "28",
    "30",
    "1 bottle",
    "1 tube",
  ],
  directions: [
    "After food",
    "With food",
    "Before food",
    "With water",
    "Swallow whole with water",
    "Apply a thin layer to the affected area",
    "Rinse and spit out. Do not swallow.",
    "Use at bedtime",
  ],
};

function Choice({ name, route, initial }) {
  const [selected, set] = useState(
    initial ?? (name === "route" ? route || "" : ""),
  );
  const custom = selected === "__custom";
  const list = [...choices[name]];
  if (name === "route" && route && !list.includes(route)) list.unshift(route);
  if (initial && !list.includes(initial)) list.unshift(initial);
  return (
    <div className="stack">
      <Field
        name={custom ? undefined : name}
        label={labels[name]}
        optional
        value={selected}
        options={[
          { value: "", label: "Select " + labels[name].toLowerCase() },
          ...list,
          { value: "__custom", label: "Add custom" },
        ]}
        onChange={(e) => set(e.target.value)}
      />
      {custom && (
        <Field
          label={"Custom " + labels[name].toLowerCase()}
          name={name}
          autoFocus
          maxLength={300}
          pattern={".*\\S.*"}
          title="Enter the custom value"
        />
      )}
    </div>
  );
}
export function PrescriptionFields({ medicine, values, omitRoute = false }) {
  return (
    <div className="grid">
      {Object.keys(choices)
        .filter((name) => !omitRoute || name !== "route")
        .map((name) => (
          <Choice
            key={name}
            name={name}
            route={medicine.route}
            initial={values?.[name]}
          />
        ))}
    </div>
  );
}
