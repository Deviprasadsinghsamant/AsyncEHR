import { Field } from "../shared/UI";
import { orderAlerts } from "./order-rules";
import "./bookings.css";

export function OrderAlerts({ context, name, category, value, change, draft }) {
  const { earlier, risks } = orderAlerts(context, name, category, draft);
  // A ward form reads its own fields. The visit keeps them in the draft.
  const bound = (key) =>
    change
      ? {
          value: value?.[key] || "",
          onChange: (e) => change(key, e.target.value),
        }
      : {};
  if (!earlier && !risks.length) return null;
  return (
    <div className="notice stack orderAlert" role="alert">
      {earlier && (
        <>
          <p>
            <b>Already ordered</b> on {earlier.on} by {earlier.by}.
          </p>
          <Field
            name="repeat"
            label="Why is it needed again"
            options={[
              { value: "", label: "Choose a reason" },
              ...context.reasons,
            ]}
            {...bound("repeat")}
          />
        </>
      )}
      {risks.length > 0 && (
        <>
          {risks.map(([label, source]) => (
            <p key={label}>
              <b>{label}</b> · {source}
            </p>
          ))}
          <Field
            name="precaution"
            label="Why it should still go ahead"
            maxLength={300}
            {...bound("precaution")}
          />
        </>
      )}
    </div>
  );
}
