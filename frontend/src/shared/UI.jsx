import { useEffect, useState, useRef } from "react";
import { DutyForDate } from "../scheduling/Duty";
import { site } from "./paths";
import { Icon } from "./Icon";
export function Button({ icon, children, primary, href, ...props }) {
  const Tag = href ? "a" : "button";
  return (
    <Tag
      className={primary ? "btn primary" : "btn"}
      {...(href ? { href: site(href) } : { type: "button" })}
      {...props}
    >
      {icon && <Icon name={icon} />}
      {children}
    </Tag>
  );
}
export function Form({
  submit,
  children,
  label = "Save",
  className = "stack",
  ...props
}) {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  async function send(e) {
    e.preventDefault();
    if (busy) return;
    const target = e.currentTarget,
      form = new FormData(target);
    set(true);
    fail("");
    try {
      await submit(Object.fromEntries(form), form, target);
    } catch (err) {
      fail(err.message);
    } finally {
      set(false);
    }
  }
  return (
    <form className={className} onSubmit={send} {...props}>
      {children}
      {error && (
        <div className="error" role="alert">
          {error}
        </div>
      )}
      {label && (
        <Button type="submit" primary disabled={busy}>
          {busy ? "Saving…" : label}
        </Button>
      )}
    </form>
  );
}
export function Field({ label, name, options, multi, optional, ...props }) {
  const Tag = options ? "select" : multi ? "textarea" : "input";
  return (
    <label>
      {label ?? name}
      <Tag name={name} required={!optional} {...props}>
        {options?.map((o) => (
          <option value={o.value ?? o} key={o.value ?? o}>
            {o.label ?? o}
          </option>
        ))}
      </Tag>
    </label>
  );
}
export function Check({ name, children, ...props }) {
  return (
    <label className="check">
      <input type="checkbox" name={name} required {...props} />
      {children}
    </label>
  );
}
export function Modal({ title, close, children, className }) {
  const ref = useRef();
  useEffect(() => {
    const d = ref.current;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={className}
      onCancel={(e) => {
        e.preventDefault();
        close?.();
      }}
      aria-label={title}
    >
      <header>
        <h2>{title}</h2>
        {close && <Button aria-label="Close" icon="close" onClick={close} />}
      </header>
      {children}
    </dialog>
  );
}
export function Slot({ day, today, item, visit, multi, preferred }) {
  const [chosen, select] = useState(day),
    [time, setTime] = useState(item?.time || "");
  return (
    <div className="grid">
      <Field
        name="day"
        label="Visit date"
        type="date"
        min={today}
        defaultValue={day}
        onChange={(e) => select(e.target.value)}
      />
      <Field
        name="time"
        label="Start time · IST"
        type="time"
        step="900"
        value={time}
        onChange={(e) => setTime(e.target.value)}
      />
      {multi ? (
        <DutyForDate
          chooseTime={setTime}
          day={chosen}
          preferred={preferred || item?.assignment}
        />
      ) : (
        <Field
          name="duration"
          label="Duration (minutes)"
          options={[15, 30, 45, 60, 90]}
          defaultValue={item?.duration || 30}
        />
      )}
      {!item && (
        <Field
          name="visit"
          label="Visit type"
          defaultValue={visit || "Consultation"}
          maxLength={60}
        />
      )}
    </div>
  );
}
export function Brand() {
  return (
    <span className="brand">
      <img src="/static/icon.svg" alt="" width="34" height="34" />
      <span>
        Async<span className="wordmarkAccent">EHR</span>
      </span>
    </span>
  );
}
// frontend/build.mjs repeats this markup in the page, so it shows before the app loads.
export function Opening({ children }) {
  return (
    <div className="opening" role="status">
      <Brand />
      <p>{children}</p>
      <small>Starting up. This can take a few seconds.</small>
    </div>
  );
}
export function Tabs({ choices, value, change }) {
  const bar = useRef();
  // On a phone the chosen tab may be outside the strip.
  useEffect(() => {
    const strip = bar.current,
      tab = strip.querySelector("[aria-pressed=true]");
    if (!tab || strip.scrollWidth <= strip.clientWidth) return;
    const box = strip.getBoundingClientRect(),
      at = tab.getBoundingClientRect();
    if (at.left < box.left || at.right > box.right)
      strip.scrollLeft += at.left - box.left - (box.width - at.width) / 2;
  }, [value]);
  return (
    <nav className="tabs" ref={bar}>
      {choices.filter(Boolean).map((x) => (
        <button
          type="button"
          key={x}
          aria-pressed={value === x}
          onClick={() => change(x)}
        >
          {x}
        </button>
      ))}
    </nav>
  );
}
export function Empty({ children }) {
  return <div className="empty">{children}</div>;
}
