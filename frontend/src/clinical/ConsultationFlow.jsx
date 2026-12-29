import { useState, useRef, useLayoutEffect } from "react";
import { Button } from "../shared/UI";
import { Icon } from "../shared/Icon";
import { sectionAtViewport, visitSections } from "./visitSections";
import "./consultation.css";

export function useConsultationFlow({ clinicLayout, catalog, form }) {
  const [layout, setLayout] = useState(clinicLayout);
  const [selected, select] = useState("notes");
  const steps = layout === "steps";
  const menu = useRef(null);
  const jump = useRef(null);
  const available = visitSections(!!catalog);
  const pages = form
    ? form.pages.map((id) => available.find((x) => x.id === id)).filter(Boolean)
    : available;
  const index = Math.max(
    0,
    pages.findIndex((x) => x.id === selected),
  );
  const current = pages[index];
  const [direction, slide] = useState("forward");
  const topFor = (id) =>
    document.getElementById("pane-" + id)?.getBoundingClientRect().top ??
    Infinity;
  function navigate(id, focus) {
    if (!pages.some((page) => page.id === id)) return;
    slide(pages.findIndex((x) => x.id === id) < index ? "backward" : "forward");
    jump.current = { id, focus };
    select(id);
    if (id === current.id) reveal();
  }
  function reveal() {
    if (!jump.current) return;
    const { id, focus } = jump.current;
    jump.current = null;
    const page = document.getElementById("pane-" + id);
    if (!page) return;
    const navHeight = menu.current?.offsetHeight || 0;
    const top = page.getBoundingClientRect().top;
    if (!steps || top < navHeight || top > window.innerHeight * 0.5)
      window.scrollBy({ top: top - navHeight - 8, behavior: "instant" });
    const field = focus && document.getElementById(focus);
    (field || page).focus({ preventScroll: true });
  }
  useLayoutEffect(reveal, [selected, layout]);
  function toggle(mode) {
    if (mode === layout) return;
    const id = steps
      ? current.id
      : sectionAtViewport(
          pages,
          topFor,
          (menu.current?.offsetHeight || 0) + 60,
          current.id,
        );
    // Keep the layout controls and the clinic default action in view.
    select(id);
    setLayout(mode);
  }
  return {
    layout,
    steps,
    menu,
    index,
    current,
    pages,
    navigate,
    toggle,
    direction,
    previous: pages[index - 1],
    next: pages[index + 1],
  };
}

export function ConsultationTools({
  flow,
  clinicLayout,
  saveLayout,
  voice,
  historyCount,
  panel,
  onPanel,
  blocked,
}) {
  const [saving, set] = useState(false);
  const [error, fail] = useState("");
  const { layout, toggle } = flow;
  async function makeDefault() {
    if (saving) return;
    set(true);
    fail("");
    try {
      await saveLayout(layout);
    } catch (e) {
      fail(e.message);
    } finally {
      set(false);
    }
  }
  return (
    <div className="consultTools">
      <div className="row">
        <div
          role="group"
          aria-label="Consultation layout"
          className="layoutSwitch"
        >
          {[
            ["steps", "Sections", "book"],
            ["scroll", "Scroll", "file"],
          ].map(([value, label, icon]) => (
            <button
              type="button"
              key={value}
              aria-pressed={layout === value}
              disabled={blocked || saving}
              onClick={() => {
                fail("");
                toggle(value);
              }}
            >
              <Icon name={icon} />
              {label}
            </button>
          ))}
        </div>
        {layout !== clinicLayout && !saveLayout ? null : layout ===
          clinicLayout ? (
          <small className="layoutDefault">
            <Icon name="check" />
            Clinic default
          </small>
        ) : (
          <button
            type="button"
            disabled={saving || blocked}
            className="makeDefault"
            onClick={makeDefault}
          >
            {saving ? "Saving…" : "Set clinic default"}
          </button>
        )}
      </div>
      <div className="row consultToolsActions">
        <Button
          icon="history"
          aria-expanded={panel === "history"}
          disabled={blocked}
          onClick={() => onPanel("history")}
        >
          History ({historyCount})
        </Button>
        {!voice && (
          <Button icon="mic" onClick={() => onPanel("voiceInfo")}>
            Voice &amp; AI · Off
          </Button>
        )}
        {voice && (
          <div className="voiceLaunch">
            <Button
              icon="mic"
              aria-haspopup="dialog"
              disabled={blocked}
              onClick={() => onPanel("voice")}
            >
              Voice &amp; AI
            </Button>
            <Button
              icon="down"
              aria-haspopup="dialog"
              disabled={blocked}
              aria-label="Type a note or manage voice permission"
              title="Type a note or manage voice permission"
              onClick={() => onPanel("voiceOptions")}
            />
          </div>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function SectionMenu({ flow, blocked }) {
  const { menu, pages, steps, current, index, navigate, previous, next } = flow;
  return (
    <nav
      aria-label="Consultation sections"
      className={"sectionMenu " + (steps ? "paged" : "scrolling")}
      ref={menu}
    >
      {steps && (
        <Button
          aria-label="Previous section"
          disabled={blocked || !previous}
          onClick={() => navigate(previous.id)}
          icon="back"
        />
      )}
      <div className="sectionLinks">
        {pages.map(({ id, label }, i) => (
          <button
            type="button"
            disabled={blocked}
            key={id}
            aria-current={steps && current.id === id ? "step" : undefined}
            onClick={() => navigate(id)}
          >
            <span>{i + 1}</span>
            {label}
          </button>
        ))}
      </div>
      <select
        className="sectionSelect"
        disabled={blocked}
        aria-label={steps ? "Current section" : "Jump to section"}
        value={steps ? current.id : ""}
        onChange={(e) => navigate(e.target.value)}
      >
        {!steps && (
          <option value="" disabled>
            Jump to section…
          </option>
        )}
        {pages.map(({ id, label }, i) => (
          <option key={id} value={id}>
            {i + 1} of {pages.length} · {label}
          </option>
        ))}
      </select>
      {steps && (
        <Button
          aria-label="Next section"
          disabled={blocked || !next}
          onClick={() => navigate(next.id)}
          icon="next"
        />
      )}
      {steps && (
        <span className="srOnly" aria-live="polite">
          Section {index + 1} of {pages.length}, {current.label}
        </span>
      )}
    </nav>
  );
}

// Keep in-progress forms and the chart mounted while moving between sections.
export function VisitPage({ id, flow, children }) {
  const page = flow.pages.find((p) => p.id === id);
  if (!page) return null;
  return (
    <div
      id={"pane-" + id}
      className="visitPage stack"
      hidden={flow.steps && flow.current.id !== id}
      tabIndex={-1}
      role="group"
      aria-label={page.label}
      data-direction={flow.steps ? flow.direction : "none"}
    >
      {children}
    </div>
  );
}
