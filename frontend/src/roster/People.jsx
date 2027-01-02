import { useState } from "react";
import { Check, Field, Form, Modal } from "../shared/UI";
import { roleName } from "../shared/jobs";
import { weekdays } from "./model";

const pick = (rows, none) => [
  ...(none === undefined ? [] : [{ value: "", label: none }]),
  ...rows.map((x) => ({ value: x.id, label: x.name })),
];
const lines = (text = "") =>
  text
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);

export function AddPeople({ data, teams, close, save }) {
  const [members, set] = useState([]),
    [helpers, take] = useState([]);
  const flip = (list, change, id) => (e) =>
    change(e.target.checked ? [...list, id] : list.filter((x) => x !== id));
  return (
    <Modal title="Add people" close={close}>
      <Form
        label="Add"
        submit={async (d) => {
          const names = [...helpers, ...lines(d.names)];
          if (!members.length && !names.length)
            throw Error("Choose someone or type a name.");
          await save("add", {
            team: d.team,
            members,
            names,
            post: d.post || "",
          });
          close();
        }}
      >
        <Field name="team" label="Team" options={pick(teams)} />
        {data.spare.length > 0 && (
          <fieldset className="pickList">
            <legend>Staff with a login</legend>
            {data.spare.map((x) => (
              <label className="check" key={x.id}>
                <input
                  type="checkbox"
                  checked={members.includes(x.id)}
                  onChange={flip(members, set, x.id)}
                />
                <span>
                  {x.name} <small>{roleName(x.role)}</small>
                </span>
              </label>
            ))}
          </fieldset>
        )}
        {data.helpers.length > 0 && (
          <fieldset className="pickList">
            <legend>From the housekeeping list</legend>
            {data.helpers.map((x) => (
              <label className="check" key={x}>
                <input
                  type="checkbox"
                  checked={helpers.includes(x)}
                  onChange={flip(helpers, take, x)}
                />
                {x}
              </label>
            ))}
          </fieldset>
        )}
        <Field
          name="names"
          label="People without a login, one name on each line · optional"
          multi
          rows={3}
          optional
        />
        <Field
          name="post"
          label="Their work, such as Ward attendant · optional"
          maxLength={60}
          optional
        />
      </Form>
    </Modal>
  );
}

export function Person({ row, shifts, teams, today, close, save }) {
  const [off, set] = useState(row.off);
  return (
    <Modal title={row.name} close={close}>
      <Form
        submit={async (d) => {
          await save("person", {
            id: row.id,
            name: d.name,
            team: d.team,
            post: d.post,
            code: d.code,
            phone: d.phone,
            usual: d.usual,
            off,
            evenings: d.evenings !== "on",
            consent: d.consent || "",
            retire: d.retire === "on",
          });
          close();
        }}
      >
        <div className="grid">
          {!row.login && (
            <Field
              name="name"
              label="Name"
              maxLength={60}
              defaultValue={row.name}
            />
          )}
          <Field
            name="team"
            label="Team"
            options={pick(teams)}
            defaultValue={row.team}
          />
          <Field
            name="post"
            label="Work · optional"
            maxLength={60}
            optional
            defaultValue={row.post}
          />
          <Field
            name="code"
            label="Staff number · optional"
            maxLength={20}
            optional
            autoComplete="off"
            defaultValue={row.code}
          />
          <Field
            name="usual"
            label="Usual shift"
            optional
            options={pick(shifts, "Changes every week")}
            defaultValue={row.usual}
          />
          <Field
            name="phone"
            type="tel"
            label="Phone that all staff can see · optional"
            maxLength={20}
            optional
            autoComplete="off"
            defaultValue={row.phone}
          />
        </div>
        <fieldset className="weekPick">
          <legend>Weekly day off</legend>
          {weekdays.map((w, i) => (
            <label className="check" key={w}>
              <input
                type="checkbox"
                checked={off.includes(i)}
                onChange={(e) =>
                  set(
                    e.target.checked ? [...off, i] : off.filter((x) => x !== i),
                  )
                }
              />
              {w}
            </label>
          ))}
        </fieldset>
        <Check name="evenings" required={false} defaultChecked={!row.evenings}>
          No duty between 7 pm and 6 am
        </Check>
        <Field
          name="consent"
          type="date"
          label="Agreed in writing to night duty on · optional"
          optional
          max={today}
          defaultValue={row.consent}
        />
        <Check name="retire" required={false} defaultChecked={!row.active}>
          No longer works here
        </Check>
      </Form>
    </Modal>
  );
}

export function Lead({ row, data, teams, today, close, save }) {
  const [chosen, set] = useState(row?.teams || []);
  return (
    <Modal title={row ? row.name : "Add a roster lead"} close={close}>
      <Form
        submit={async (d) => {
          await save("lead", {
            member: row?.id || d.member,
            teams: chosen,
            through: d.stop === "on" ? "" : d.through,
          });
          close();
        }}
      >
        {!row && (
          <Field
            name="member"
            label="Person"
            options={[
              { value: "", label: "Choose" },
              ...data.eligible.map((x) => ({
                value: x.id,
                label: `${x.name} · ${roleName(x.role)}`,
              })),
            ]}
          />
        )}
        <fieldset className="pickList">
          <legend>Teams · leave empty for all teams</legend>
          {teams.map((t) => (
            <label className="check" key={t.id}>
              <input
                type="checkbox"
                checked={chosen.includes(t.id)}
                onChange={(e) =>
                  set(
                    e.target.checked
                      ? [...chosen, t.id]
                      : chosen.filter((x) => x !== t.id),
                  )
                }
              />
              {t.name}
            </label>
          ))}
        </fieldset>
        <Field
          name="through"
          type="date"
          label="Until"
          min={today}
          defaultValue={
            row?.through ||
            `${Number(today.slice(0, 4)) + 1}${today.slice(4, 8)}28`
          }
        />
        {row && (
          <Check name="stop" required={false}>
            Remove access now
          </Check>
        )}
      </Form>
    </Modal>
  );
}
