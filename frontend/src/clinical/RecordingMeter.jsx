import { Icon } from "../shared/Icon";
import { limitSeconds } from "./capture";
import { useEffect, useRef, useState } from "react";

// Start on the record gesture, including on mobile browsers that suspend Web Audio.
export function openMeter() {
  try {
    const Audio = window.AudioContext || window.webkitAudioContext;
    const context = new Audio();
    context.resume().catch(() => {});
    return context;
  } catch {
    return null;
  }
}
export function RecordingMeter({ stream, context, started }) {
  const canvas = useRef();
  const [seconds, tick] = useState(0);
  const [level, describe] = useState("Listening");
  useEffect(() => {
    const elapsed = () => Math.max(0, (performance.now() - started) / 1000);
    const timer = setInterval(() => {
      tick(Math.min(limitSeconds, Math.floor(elapsed())));
      // Speaking counts as using the screen.
      window.dispatchEvent(new Event("clinic-active"));
    }, 250);
    let frame,
      source,
      analyser,
      last = 0,
      heard = 0;
    try {
      const ctx = canvas.current.getContext("2d");
      source = context.createMediaStreamSource(stream);
      analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      const values = new Float32Array(48);
      const reduce = window.matchMedia(
        "(prefers-reduced-motion: reduce)",
      ).matches;
      function paint(now) {
        frame = requestAnimationFrame(paint);
        if (now - last < (reduce ? 175 : 40)) return;
        last = now;
        analyser.getFloatTimeDomainData(samples);
        let sum = 0;
        for (const v of samples) sum += v * v;
        const rms = Math.sqrt(sum / samples.length);
        const t = elapsed();
        if (rms > 0.008) heard = t;
        describe(
          context.state !== "running"
            ? "Level meter unavailable"
            : t - heard > 3
              ? "Low input · check the microphone"
              : rms > 0.008
                ? "Sound detected"
                : "Listening",
        );
        values.copyWithin(0, 1);
        values[values.length - 1] = Math.min(1, Math.sqrt(rms * 6));
        ctx.clearRect(0, 0, 576, 100);
        for (let i = 0; i < values.length; i++) {
          const h = Math.max(4, values[i] * 94);
          ctx.fillStyle = values[i] > 0.1 ? "#068678" : "#9bcfc7";
          ctx.fillRect(i * 12 + 2, (100 - h) / 2, 7, h);
        }
      }
      frame = requestAnimationFrame(paint);
    } catch {
      describe("Level meter unavailable");
    }
    return () => {
      clearInterval(timer);
      cancelAnimationFrame(frame);
      source?.disconnect();
      analyser?.disconnect();
    };
  }, [stream, context, started]);
  return (
    <div className="micMeter">
      <span className="micRipple">
        <Icon name="mic" />
      </span>
      <strong role="status">Recording</strong>
      <span role="timer">
        {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")} /
        1:30
      </span>
      <canvas aria-hidden="true" ref={canvas} width="576" height="100" />
      <small>{level}</small>
    </div>
  );
}
