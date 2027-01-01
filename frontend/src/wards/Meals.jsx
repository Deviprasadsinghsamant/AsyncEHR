import { useEffect, useState } from "react";
import { Button, Check, Field, Form } from "../shared/UI";
import { dateText } from "../shared/api";
import { query } from "./Forms";
import { stamp } from "./Ledger";
import { ist } from "./time";

const NIL = "Nil by mouth";
export const dietText = (d) =>
  d &&
  [
    d.type,
    d.type !== NIL && d.food,
    ...d.needs,
    d.fluid && `Up to ${d.fluid} mL fluid a day`,
    d.nilFrom && "Nil by mouth from " + stamp(d.nilFrom),
    d.note,
  ]
    .filter(Boolean)
    .join(" · ");

export function Diet({ r, save, canEdit }) {
  const { choices, meals, allergies } = r.care;
  const [type, choose] = useState(r.diet?.type || choices.diets[0]);
  return (
    <div className="stack">
      <section className="wardBox stack">
        <strong>{r.diet ? r.diet.type : "No diet order yet"}</strong>
        {r.diet ? (
          <>
            <p>{dietText(r.diet)}</p>
            <p>
              <b>Food allergies</b> · {r.diet.allergies}
            </p>
            <small>
              {r.diet.by} · {stamp(r.diet.at)}
            </small>
          </>
        ) : (
          <p>The kitchen list shows this patient as not to be served.</p>
        )}
      </section>
      {meals.map((x) => (
        <p key={x.meal}>
          {x.meal} today · {x.status} · {x.by}
          {x.note && " · " + x.note}
        </p>
      ))}
      {canEdit && (
        <details className="wardBox" open={!r.diet}>
          <summary>{r.diet ? "Change the diet" : "Order a diet"}</summary>
          <Form
            label="Save diet"
            submit={(d) =>
              save("diet", {
                type,
                food: d.food,
                needs: choices.needs.filter((_, i) => d["need-" + i]),
                allergies: d.allergies,
                fluid: d.fluid ? Number(d.fluid) : 0,
                nilFrom: d.nilFrom ? ist(d.nilFrom) : "",
                note: d.note || "",
              })
            }
          >
            <div className="grid">
              <Field
                name="type"
                label="Diet"
                options={choices.diets}
                value={type}
                onChange={(e) => choose(e.target.value)}
              />
              <Field
                name="food"
                label="Food"
                options={choices.food}
                defaultValue={r.diet?.food}
              />
            </div>
            {type !== NIL && (
              <fieldset className="dietNeeds">
                <legend>Needs</legend>
                {choices.needs.map((x, i) => (
                  <Check
                    key={x}
                    name={"need-" + i}
                    required={false}
                    defaultChecked={r.diet?.needs.includes(x)}
                  >
                    {x}
                  </Check>
                ))}
              </fieldset>
            )}
            <Field
              name="allergies"
              label="Food allergies · write None if there are none"
              maxLength={200}
              defaultValue={r.diet?.allergies || allergies.slice(0, 200)}
            />
            <Field
              name="fluid"
              label="Fluid limit in mL a day · optional"
              type="number"
              min={100}
              max={10000}
              optional
              defaultValue={r.diet?.fluid || ""}
            />
            {type !== NIL && (
              <Field
                name="nilFrom"
                label="Nil by mouth from · IST · optional"
                type="datetime-local"
                optional
                defaultValue={r.diet?.nilFrom?.slice(0, 16)}
              />
            )}
            <Field
              name="note"
              label={
                type === NIL ? "Reason" : "Note for the kitchen · optional"
              }
              optional={type !== NIL}
              maxLength={300}
              defaultValue={r.diet?.note}
            />
          </Form>
        </details>
      )}
    </div>
  );
}

const outcomes = ["Served", "Refused", "Not served"];
const nextMeal = (hour) =>
  hour < 9
    ? "Breakfast"
    : hour < 14
      ? "Lunch"
      : hour < 17
        ? "Evening snack"
        : "Dinner";

/** The list for the kitchen, and the round that records what was eaten. */
export function Meals({ ward, home, post }) {
  const now = new Date(Date.now() + 19800000).toISOString();
  const [day, setDay] = useState(now.slice(0, 10)),
    [meal, setMeal] = useState(nextMeal(Number(now.slice(11, 13)))),
    [all, widen] = useState(false),
    [data, set] = useState(),
    [marks, mark] = useState({}),
    [error, fail] = useState(""),
    [message, note] = useState("");
  async function load() {
    fail("");
    try {
      set(await query("meals", { ward, day, meal, all }));
      mark({});
    } catch (e) {
      fail(e.message);
    }
  }
  useEffect(() => {
    set();
    load();
  }, [day, meal, all]);
  const rows = data?.wards.flatMap((w) => w.rows) || [];
  const totals = {};
  for (const x of rows) {
    const name = x.stop || [x.diet.type, x.diet.food].join(", ");
    totals[name] = (totals[name] || 0) + 1;
  }
  return (
    <div className="stack mealSheet">
      <div className="grid noPrint">
        <Field
          name="day"
          label="Day"
          type="date"
          value={day}
          onChange={(e) => e.target.value && setDay(e.target.value)}
        />
        <Field
          name="meal"
          label="Meal"
          options={["Breakfast", "Lunch", "Evening snack", "Dinner"]}
          value={meal}
          onChange={(e) => setMeal(e.target.value)}
        />
        {home.visible.length > 1 && (
          <Field
            name="scope"
            label="Wards"
            options={[
              { value: "", label: home.wards[ward] },
              { value: "all", label: "All my wards" },
            ]}
            value={all ? "all" : ""}
            onChange={(e) => widen(!!e.target.value)}
          />
        )}
      </div>
      <strong>
        {meal} · {dateText(day)}
      </strong>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {!data && !error && <p role="status">Loading…</p>}
      {data && !rows.length && <p>No patients in a bed.</p>}
      {rows.length > 0 && (
        <p>
          {Object.entries(totals)
            .map(([k, n]) => `${n} × ${k}`)
            .join(" · ")}
        </p>
      )}
      {data?.wards
        .filter((w) => w.rows.length)
        .map((w) => (
          <section key={w.ward} className="stack">
            <h3>{w.name}</h3>
            <div className="wardTable">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Bed</th>
                    <th scope="col">Patient</th>
                    <th scope="col">Meal</th>
                    <th scope="col">Food allergies</th>
                    <th scope="col">Result</th>
                  </tr>
                </thead>
                <tbody>
                  {w.rows.map((x) => (
                    <tr key={x.id}>
                      <th scope="row">{x.bed}</th>
                      <td>
                        {x.label} · {x.suffix}
                        {x.isolation && <small>{x.isolation} isolation</small>}
                      </td>
                      <td>
                        {x.stop ? (
                          <strong className="doNotServe">
                            Do not serve · {x.stop}
                          </strong>
                        ) : (
                          dietText(x.diet)
                        )}
                      </td>
                      <td>{x.diet?.allergies || "—"}</td>
                      <td>
                        {w.ward === ward && day <= now.slice(0, 10) && (
                          <select
                            className="noPrint"
                            aria-label={"Result for " + x.label}
                            value={marks[x.id] ?? x.status ?? ""}
                            onChange={(e) =>
                              mark({ ...marks, [x.id]: e.target.value })
                            }
                          >
                            <option value="">Not recorded</option>
                            {outcomes
                              .filter((o) => o !== "Served" || !x.stop)
                              .map((o) => (
                                <option key={o}>{o}</option>
                              ))}
                          </select>
                        )}
                        {w.ward !== ward && x.status}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}
      <div className="row noPrint">
        {day <= now.slice(0, 10) && (
          <>
            <Button
              disabled={!rows.length}
              onClick={() =>
                mark(
                  Object.fromEntries(
                    data.wards
                      .find((w) => w.ward === ward)
                      ?.rows.filter((x) => !x.status)
                      .map((x) => [x.id, x.stop ? "Not served" : "Served"]) ||
                      [],
                  ),
                )
              }
            >
              Mark the rest as served
            </Button>
            <Button
              primary
              disabled={!Object.values(marks).some(Boolean)}
              onClick={async () => {
                fail("");
                try {
                  const r = await post("meals", {
                    ward,
                    day,
                    meal,
                    entries: Object.fromEntries(
                      Object.entries(marks)
                        .filter(([, v]) => v)
                        .map(([k, status]) => [k, { status }]),
                    ),
                  });
                  note(`${r.recorded} saved.`);
                  await load();
                } catch (e) {
                  fail(e.message);
                }
              }}
            >
              Save results
            </Button>
          </>
        )}
        <Button onClick={() => window.print()}>Print for the kitchen</Button>
      </div>
    </div>
  );
}
