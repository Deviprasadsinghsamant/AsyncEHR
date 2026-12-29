import { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { request, useLiveQueue } from "./useLiveQueue";
import { pageOf } from "./freshness";
import "./display.css";

const labels = {
  en: [
    "Waiting room",
    "Room",
    "Now serving",
    "Waiting in order",
    "Available",
    "No one waiting",
    "Keep your token. The order may change.",
    "Updated",
    "Update delayed",
    "No sessions open",
    "Connecting…",
    "Queue unavailable. Please ask reception.",
    "Try again",
    "Chime",
    "Full screen",
    "Ask reception about later positions.",
    "On",
    "Off",
    "Exit full screen",
    "Pair this screen",
    "On a separate device, open Team & services → Waiting-room screens. Enter this code and choose the rooms to show.",
    "New code",
    "Code expired",
    "Ask an administrator to enable queue status.",
    "Waiting for approval",
    "Sound unavailable",
  ],
  hi: [
    "प्रतीक्षालय",
    "कक्ष",
    "अभी चल रहा है",
    "प्रतीक्षा क्रम",
    "उपलब्ध",
    "कोई प्रतीक्षा में नहीं",
    "अपना टोकन रखें। क्रम बदल सकता है।",
    "अपडेट",
    "अपडेट में देरी",
    "अभी कोई सत्र नहीं",
    "जुड़ रहा है…",
    "कतार उपलब्ध नहीं। रिसेप्शन से पूछें।",
    "फिर प्रयास करें",
    "ध्वनि",
    "पूर्ण स्क्रीन",
    "आगे के क्रम के लिए रिसेप्शन से पूछें।",
    "चालू",
    "बंद",
    "पूर्ण स्क्रीन से बाहर",
    "स्क्रीन जोड़ें",
    "दूसरे डिवाइस पर Team & services → Waiting-room screens खोलें। यह कोड डालें और कक्ष चुनें।",
    "नया कोड",
    "कोड समाप्त",
    "प्रशासक से कतार की सुविधा चालू करवाएँ।",
    "अनुमति की प्रतीक्षा",
    "ध्वनि उपलब्ध नहीं",
  ],
};
const time = (value) =>
  new Date(value).toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata" });

function Pair({ t, paired }) {
  const [pair, set] = useState({}),
    [attempt, again] = useState(0);
  const done = useRef(paired);
  done.current = paired;
  useEffect(() => {
    let stopped = false,
      timer,
      countdown,
      expires,
      controller;
    function clear() {
      clearTimeout(timer);
      clearInterval(countdown);
      controller?.abort();
    }
    function expired() {
      clear();
      set({ error: 22 });
    }
    async function contact(endpoint) {
      controller = new AbortController();
      const current = controller;
      const timeout = setTimeout(() => current.abort(), 10000);
      try {
        return await request(endpoint, true, current.signal);
      } finally {
        clearTimeout(timeout);
      }
    }
    async function claim() {
      if (stopped || performance.now() >= expires) return;
      if (!document.hidden) {
        try {
          const result = await contact("display-claims");
          if (stopped) return;
          if (result.paired) {
            clear();
            done.current();
            return;
          }
        } catch (e) {
          if (stopped) return;
          if (e.status === 401) {
            expired();
            return;
          }
        }
      }
      timer = setTimeout(claim, 5000);
    }
    async function start() {
      set({});
      try {
        const at = performance.now(),
          data = await contact("display/challenge");
        if (stopped) return;
        expires = at + data.seconds * 1000;
        const tick = () => {
          const left = Math.ceil((expires - performance.now()) / 1000);
          if (left <= 0) {
            expired();
            return;
          }
          set({
            code: data.code,
            remaining:
              Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0"),
          });
        };
        tick();
        countdown = setInterval(tick, 1000);
        timer = setTimeout(claim, 4000);
      } catch (e) {
        if (!stopped) set({ error: e.status === 403 ? 23 : 11 });
      }
    }
    start();
    return () => {
      stopped = true;
      clear();
    };
  }, [attempt]);
  return (
    <section className="pair">
      <h1>{t[19]}</h1>
      {pair.code ? (
        <>
          <p>{t[20]}</p>
          <strong>
            {pair.code.slice(0, 4)} {pair.code.slice(4)}
          </strong>
          <small>
            {t[24]} · {pair.remaining}
          </small>
        </>
      ) : pair.error ? (
        <>
          <p>{t[pair.error]}</p>
          <button onClick={() => again((n) => n + 1)}>{t[21]}</button>
        </>
      ) : (
        <p>{t[10]}</p>
      )}
    </section>
  );
}

function Room({ row, t }) {
  const [turn, set] = useState(0);
  useEffect(() => {
    if (row.waiting.length <= 5) return;
    const timer = setInterval(() => set((n) => n + 1), 8000);
    return () => clearInterval(timer);
  }, [row.waiting.length]);
  const { start, end, slice } = pageOf(row.waiting, turn);
  return (
    <article>
      <div className="number">
        <small>{t[1]}</small>
        <strong>{row.room}</strong>
      </div>
      <div
        key={row.announcement}
        className={
          "serving" +
          (row.current ? "" : " idle") +
          (row.highlight ? " announced" : "")
        }
      >
        <small>{t[2]}</small>
        <strong>{row.current || t[4]}</strong>
      </div>
      <div className="line">
        <small>
          {t[3]}{" "}
          {row.waiting.length > 5 &&
            ` · ${start}–${end} / ${row.waiting.length}`}
        </small>
        <div className="tokens">
          {slice.length ? (
            slice.map((token) => <span key={token}>{token}</span>)
          ) : (
            <em>{t[5]}</em>
          )}
        </div>
      </div>
    </article>
  );
}

function Screen() {
  const [lang, language] = useState("en"),
    [audio, enable] = useState(false),
    [full, expand] = useState(false),
    [soundError, warn] = useState(false);
  const t = labels[lang],
    ctx = useRef(null);
  function ring() {
    if (!audio || !ctx.current) return;
    const ac = ctx.current,
      osc = ac.createOscillator(),
      gain = ac.createGain(),
      now = ac.currentTime;
    osc.frequency.value = 740;
    gain.gain.setValueAtTime(0, now);
    gain.gain.linearRampToValueAtTime(0.12, now + 0.025);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.65);
    osc.connect(gain).connect(ac.destination);
    osc.start(now);
    osc.stop(now + 0.7);
  }
  const { mode, data, refresh } = useLiveQueue(true, ring);
  useEffect(() => {
    const changed = () => expand(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", changed);
    return () => {
      document.removeEventListener("fullscreenchange", changed);
      ctx.current?.close();
    };
  }, []);
  const pair = mode === "pair";
  return (
    <main lang={lang}>
      <header>
        <div className="brand">
          <img src="/static/icon.svg" width="32" height="32" alt="" />
          AsyncEHR
        </div>
        <b>{t[0]}</b>
        <div
          className={mode === "stale" ? "status stale" : "status"}
          role="status"
        >
          {data && (
            <>
              {mode === "stale" ? t[8] : t[7]} · {time(data.asOf)}
            </>
          )}
        </div>
      </header>
      {pair ? (
        <Pair t={t} paired={refresh} />
      ) : data?.rooms.length ? (
        <section className="board">
          {data.rooms.map((r) => (
            <Room row={r} key={r.room} t={t} />
          ))}
        </section>
      ) : (
        <section className="blank" role="status">
          <h1>{mode === "loading" ? t[10] : data ? t[9] : t[11]}</h1>
          {mode !== "loading" && <button onClick={refresh}>{t[12]}</button>}
        </section>
      )}
      <footer>
        <div>
          {!!data?.rooms.length && (
            <>
              {t[6]} {data.preview && t[15]}
            </>
          )}
        </div>
        <div className="tools">
          <button onClick={() => language(lang === "en" ? "hi" : "en")}>
            {lang === "en" ? "हिन्दी" : "English"}
          </button>
          {!pair && (
            <button
              aria-pressed={audio}
              onClick={async () => {
                try {
                  if (!audio) {
                    ctx.current ??= new AudioContext();
                    await ctx.current.resume();
                  }
                  enable(!audio);
                  warn(false);
                } catch {
                  warn(true);
                }
              }}
            >
              {soundError ? t[25] : t[13] + " · " + t[audio ? 16 : 17]}
            </button>
          )}
          {document.fullscreenEnabled && (
            <button
              onClick={() => {
                (full
                  ? document.exitFullscreen()
                  : document.documentElement.requestFullscreen()
                ).catch(() => {});
              }}
            >
              {full ? t[18] : t[14]}
            </button>
          )}
        </div>
      </footer>
    </main>
  );
}
createRoot(document.getElementById("root")).render(<Screen />);
