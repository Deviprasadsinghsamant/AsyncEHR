import { useState } from "react";
import { Field, Button, Form, Modal } from "../shared/UI";
import { NewItem } from "./NewItem";

export function TestPicker({ catalog, write, items, add }) {
  const [q, set] = useState(""),
    [show, create] = useState(false);
  const matches = (catalog?.tests || [])
    .filter(
      (t) =>
        t.active &&
        [t.name, t.category, t.alias]
          .join(" ")
          .toLowerCase()
          .includes(q.trim().toLowerCase()),
    )
    .slice(0, 10);
  const added = (name) =>
    items.some((t) => t.toLowerCase() === name.toLowerCase());
  function choose(name) {
    add(name);
    set("");
  }
  return (
    <>
      <Form
        label={null}
        submit={() => {
          if (q.trim() && !added(q.trim())) choose(q.trim());
        }}
      >
        <Field
          name="test"
          type="search"
          label="Find a test or add a one-off order"
          placeholder="Name, abbreviation or scan"
          maxLength={120}
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        {matches.length > 0 && (
          <div className="results">
            {matches.map((t) => (
              <Button
                key={t.id}
                disabled={added(t.name)}
                onClick={() => choose(t.name)}
                icon={added(t.name) ? "done" : "plus"}
              >
                {t.name} · {t.category}
              </Button>
            ))}
          </div>
        )}
        <div className="row">
          <Button type="submit" disabled={!q.trim() || added(q.trim())} primary>
            Add test
          </Button>
          {catalog && (
            <Button icon="plus" onClick={() => create(true)}>
              New catalogue test
            </Button>
          )}
        </div>
      </Form>
      {show && (
        <Modal title="New clinic test" close={() => create(false)}>
          <NewItem
            kind="tests"
            {...{ catalog, write }}
            initial={q}
            done={() => create(false)}
          />
        </Modal>
      )}
    </>
  );
}
