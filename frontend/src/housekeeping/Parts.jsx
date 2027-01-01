import { Field } from "../shared/UI";

/** Cleaning staff often have no login, so the person recording names them. */
export const Worker = ({ workers, label = "Cleaned by" }) =>
  workers.length > 0 && (
    <Field
      name="worker"
      label={label}
      optional
      options={[
        { value: "", label: "Me" },
        ...workers.map((w) => ({ value: w.id, label: w.name })),
      ]}
    />
  );

export const Note = ({ label = "Note · optional", optional = true }) => (
  <Field
    name="note"
    label={label}
    maxLength={300}
    optional={optional}
    autoComplete="off"
  />
);

export function Table({ caption, head, rows }) {
  return (
    <div
      className="tableScroll"
      tabIndex={0}
      role="region"
      aria-label={caption}
    >
      <table className="houseTable">
        <caption>{caption}</caption>
        <thead>
          <tr>
            {head.map((h) => (
              <th scope="col" key={h}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, ...cells], i) => (
            <tr key={i}>
              <th scope="row">{name}</th>
              {cells.map((c, n) => (
                <td key={n}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
