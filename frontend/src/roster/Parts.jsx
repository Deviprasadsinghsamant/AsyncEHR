import { useEffect, useState } from "react";
import { errorBox } from "../operations/Parts";
import { Button, Field, Modal } from "../shared/UI";
import { ask } from "./client";
import { addDays, weekText } from "./model";

export const time = (s) => `${s.starts}–${s.ends}`;

/** Each shift keeps one colour on every page, and always shows its short name too. */
export function Code({ shift }) {
  const tone = (parseInt(shift.id.slice(1)) - 1) % 6;
  return (
    <b className="shiftCode" data-tone={shift.call ? "call" : tone}>
      {shift.code}
    </b>
  );
}

export function WeekBar({ days, change, children }) {
  return (
    <div className="weekBar">
      <Button
        aria-label="Week before"
        icon="back"
        onClick={() => change(addDays(days[0], -7))}
      />
      <h2>{weekText(days.slice(0, 7))}</h2>
      <Button
        aria-label="Week after"
        icon="next"
        onClick={() => change(addDays(days[0], 7))}
      />
      {children}
    </div>
  );
}

/** Load something when a window opens, and show the window at once. */
export function useLoaded(action, data) {
  const [found, set] = useState(),
    [error, fail] = useState("");
  const load = () => {
    fail("");
    return ask(action, data)
      .then(set)
      .catch((e) => fail(e.message));
  };
  useEffect(() => {
    load();
  }, []);
  return [found, errorBox(error), load];
}

export function Ask({ title, text, label, close, go, children }) {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  return (
    <Modal title={title} close={close}>
      <div className="stack">
        {text && <p>{text}</p>}
        {children}
        {errorBox(error)}
        <Button
          primary
          disabled={busy}
          onClick={async () => {
            set(true);
            fail("");
            try {
              await go();
              close();
            } catch (e) {
              fail(e.message);
              set(false);
            }
          }}
        >
          {busy ? "Saving…" : label}
        </Button>
      </div>
    </Modal>
  );
}

export const Note = ({
  label = "Note · optional",
  optional = true,
  ...props
}) => (
  <Field
    name="note"
    label={label}
    maxLength={120}
    optional={optional}
    autoComplete="off"
    {...props}
  />
);
