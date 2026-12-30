import { useEffect, useRef, useState } from "react";
import { Icon } from "../shared/Icon";
import { stages, TourDialog, Wave } from "./Tour";

const links = [
  ["Platform", "platform"],
  ["Solutions", "solutions"],
  ["Voice & AI", "voice"],
  ["FAQ", "faq"],
];
const entrances = [
  ["Staff desk", "/desk", "dashboard"],
  ["Doctor workspace", "/care", "file"],
  ["Patient portal", "/portal", "patients"],
  ["Organisation admin", "/admin", "lock"],
];

function Brand() {
  return (
    <a className="brand" href="#top" aria-label="AsyncEHR home">
      <img src="/static/icon.svg" alt="" width="40" height="40" />
      Async<span>EHR</span>
    </a>
  );
}

function Header() {
  const [open, change] = useState("");
  const bar = useRef(null);
  const buttons = useRef({});
  useEffect(() => {
    if (!open) return;
    const outside = (e) => {
      if (!bar.current.contains(e.target)) change("");
    };
    const escape = (e) => {
      if (e.key === "Escape") {
        change("");
        buttons.current[open]?.focus();
      }
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  const props = (key) => ({
    "aria-expanded": open === key,
    "aria-controls": key,
    ref: (el) => {
      buttons.current[key] = el;
    },
    onClick: () => change(open === key ? "" : key),
  });
  return (
    <header
      className="mast"
      ref={bar}
      onClick={(e) => {
        if (e.target.closest("a")) change("");
      }}
    >
      <div className="bound topBar">
        <Brand />
        <nav
          id="sections"
          aria-label="Website"
          className={open === "sections" ? "open" : ""}
        >
          {links.map(([name, id]) => (
            <a key={id} href={"#" + id}>
              {name}
            </a>
          ))}
        </nav>
        <div className="access">
          <a className="portalLink" href="/portal">
            Patient portal <Icon name="arrow" />
          </a>
          <button className="pill solid" {...props("signins")}>
            Sign in <Icon name="down" />
          </button>
          <button
            className="mobileMenu"
            aria-label="Navigation"
            {...props("sections")}
          >
            <Icon name={open === "sections" ? "close" : "menu"} />
          </button>
          <div id="signins" hidden={open !== "signins"}>
            {entrances.map(([name, url, icon]) => (
              <a href={url} key={url}>
                <Icon name={icon} />
                {name}
                <Icon name="arrow" />
              </a>
            ))}
          </div>
        </div>
      </div>
    </header>
  );
}

function Hero({ tour }) {
  return (
    <section className="hero bound" aria-labelledby="title">
      <div className="intro">
        <div className="overline">
          <span />
          Healthcare management software
        </div>
        <h1 id="title">
          Healthcare,
          <br />
          <em>connected.</em>
        </h1>
        <p>
          Connect reception, nursing, doctors and billing in one hospital
          workspace. Follow each patient from check-in to their next visit.
        </p>
        <div className="heroActions">
          <button className="pill solid" onClick={() => tour(0)}>
            <svg
              aria-hidden="true"
              width="21"
              height="21"
              viewBox="0 0 24 24"
              fill="none"
            >
              <circle
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="1.6"
              />
              <path d="M10 7.8v8.4l6.4-4.2Z" fill="currentColor" />
            </svg>
            Take a product tour
          </button>
          <a className="textLink" href="#platform">
            Explore features <Icon name="arrow" />
          </a>
        </div>
      </div>
      <div className="art">
        <img
          className="consultation"
          src="/static/consultation.webp"
          width="1402"
          height="1122"
          fetchPriority="high"
          alt="A physician listening to a patient during a consultation"
        />
        <a
          className="voiceBadge"
          href="#voice"
          aria-label="Explore AI voice notes"
        >
          <span>
            <Icon name="mic" />
          </span>
          <div>
            <strong>AI voice notes</strong>
            <Wave />
          </div>
        </a>
      </div>
    </section>
  );
}

const settings = [
  [
    "calendar",
    "Independent clinics",
    "Manage scheduled visits and walk-ins in one queue. Open a patient’s history as soon as their visit starts.",
  ],
  [
    "patients",
    "Multispecialty hospitals",
    "Run parallel queues by doctor and room. Carry the same patient history through nursing, diagnostics and specialist consultations.",
  ],
  [
    "dashboard",
    "Clinic networks",
    "Set up locations, invite teams and manage subscriptions from one console. Each clinic keeps its own catalogue and records.",
  ],
];

function Voice() {
  const [draft, set] = useState(false);
  return (
    <section className="voiceArea" id="voice">
      <div className="bound voiceGrid">
        <div>
          <div className="overline">Voice &amp; AI</div>
          <h2>
            Speak naturally.
            <br />
            <em>Review the draft.</em>
          </h2>
          <p>
            With patient permission, clinicians can dictate a note. AI turns it
            into a draft and can use written history to suggest medicines, lab
            tests and imaging for review.
          </p>
          <p>
            Existing entries stay in place. The clinician chooses what to add
            and signs the record.
          </p>
        </div>
        <div className="voiceDemo">
          <div className="demoTop">
            <Icon name="mic" />
            Voice notes <small>Fictional example</small>
          </div>
          <div className="voiceSample" aria-live="polite">
            {draft ? (
              <dl>
                {[
                  ["Chief complaint", "Cough for three days"],
                  ["History", "No fever reported"],
                  ["Follow-up", "Review in one week"],
                ].map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <>
                <Wave />
                <blockquote>
                  “Cough for three days. No fever reported. Review in one week.”
                </blockquote>
              </>
            )}
          </div>
          <button className="textLink" onClick={() => set(!draft)}>
            {draft ? "Show transcript" : "See the sample draft"}
            <Icon name="arrow" />
          </button>
        </div>
      </div>
    </section>
  );
}

const answers = [
  [
    "What happens when a patient sees a different doctor?",
    "A treating doctor can open the same hospital chart to review prior consultations, prescriptions, results and discharge summaries. Separate clinic accounts keep separate charts. Restricted notes stay private.",
  ],
  [
    "How does the team keep track of follow-ups?",
    "Pending actions shows each team member the work they can act on. A doctor can offer a result handover and see whether the covering clinician accepted it. Patients see released information and requested uploads.",
  ],
  [
    "Which healthcare settings does AsyncEHR support?",
    "Clinics can schedule several doctors and specialties, collect vitals, manage orders, and reconcile patient accounts. Ward admissions, bedside care, pharmacy, theatre and discharge workflows are available to approved hospital pilots. Availability depends on your facility’s configuration.",
  ],
  [
    "How do patients access their records?",
    "After the clinic verifies a patient’s identity, it can issue an invitation to the patient portal. Patients can see released records, book available slots, follow a shared treatment plan and respond to requests for reports.",
  ],
  [
    "Does the AI prescribe medicines?",
    "No. Suggestions are optional and may be incomplete. A clinician reviews the note and selects each medicine or investigation before signing. Voice processing requires permission and can be withdrawn.",
  ],
  [
    "Can I use it on my phone?",
    "Yes. Open your clinic’s sign-in link in a mobile browser. You can add the app to your home screen on supported devices. Viewing and updating clinical records requires an internet connection.",
  ],
];

export function Site() {
  const [tour, start] = useState(null);
  return (
    <div id="top">
      <a href="#platform" className="skip">
        Skip to the platform
      </a>
      <Header />
      <main>
        <Hero tour={start} />
        <div
          className="bound featureStrip"
          role="group"
          aria-label="Explore features in the tour"
        >
          {stages.map(({ title, icon }, i) => (
            <button key={title} onClick={() => start(i)}>
              <Icon name={icon} />
              {title}
            </button>
          ))}
        </div>
        <section className="bound section platform" id="platform">
          <div className="overline">The platform</div>
          <h2>
            From check-in to <em>follow-up.</em>
          </h2>
          <div className="featureList">
            {stages.map(({ title, heading, detail, icon }, i) => (
              <article key={title}>
                <div className="featureName">
                  <Icon name={icon} />
                  {title}
                </div>
                <div>
                  <h3>{heading}</h3>
                  <p>{detail}</p>
                </div>
                <button
                  className="round"
                  aria-label={"Preview " + title}
                  onClick={() => start(i)}
                >
                  <Icon name="arrow" />
                </button>
              </article>
            ))}
          </div>
        </section>
        <Voice />
        <section className="section bound" id="solutions">
          <div className="overline">Solutions</div>
          <h2>
            For the way your <em>team works.</em>
          </h2>
          <div className="settings">
            {settings.map(([icon, title, desc], i) => (
              <article key={title}>
                <Icon name={icon} />
                <h3>{title}</h3>
                <p>{desc}</p>
                <button
                  className="textLink"
                  onClick={() => start([0, 2, 5][i])}
                >
                  {
                    [
                      "Tour scheduling",
                      "Tour the chart",
                      "Tour pending actions",
                    ][i]
                  }{" "}
                  <Icon name="arrow" />
                </button>
              </article>
            ))}
          </div>
        </section>
        <section className="bound section faq" id="faq">
          <div>
            <div className="overline">FAQ</div>
            <h2>
              Common <em>questions.</em>
            </h2>
          </div>
          <div>
            {answers.map(([q, a]) => (
              <details key={q}>
                <summary>
                  {q}
                  <Icon name="plus" />
                </summary>
                <p>{a}</p>
              </details>
            ))}
          </div>
        </section>
      </main>
      <footer>
        <div className="bound footerRow">
          <Brand />
          <nav aria-label="Workspace access">
            {entrances.map(([name, url]) => (
              <a key={url} href={url}>
                {name}
              </a>
            ))}
          </nav>
          <a className="up" href="#top" aria-label="Back to top">
            <Icon name="arrow" />
          </a>
        </div>
      </footer>
      {tour !== null && <TourDialog initial={tour} close={() => start(null)} />}
    </div>
  );
}
