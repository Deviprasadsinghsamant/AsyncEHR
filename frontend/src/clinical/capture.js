// A capture owns one microphone request. Only Stop or the time limit may submit it.
export const limitSeconds = 90;

export function capture({ ready, submit, fail }) {
  let stream,
    recorder,
    timer,
    done = false,
    sending = false;
  function release() {
    clearTimeout(timer);
    stream?.getTracks().forEach((track) => track.stop());
  }
  function discard() {
    if (done) return;
    done = true;
    if (recorder?.state === "recording") recorder.stop();
    release();
  }
  function interrupted() {
    if (done) return;
    discard();
    fail("Recording interrupted. Try again or type your note.");
  }
  function stop() {
    if (done || sending || recorder?.state !== "recording") return;
    sending = true;
    recorder.stop();
    release();
  }
  async function start() {
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
        throw Error(
          "Microphone unavailable. Use HTTPS and a browser with recording support.",
        );
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ].find((type) => MediaRecorder.isTypeSupported(type));
      if (!mimeType) throw Error("Recording is unavailable in this browser.");
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (done) return release();
      recorder = new MediaRecorder(stream, {
        mimeType,
        audioBitsPerSecond: 64000,
      });
      const chunks = [];
      recorder.ondataavailable = (e) => {
        if (!done) chunks.push(e.data);
      };
      recorder.onerror = interrupted;
      recorder.onstop = () => {
        if (done) return;
        if (!sending) return interrupted();
        done = true;
        submit(new File(chunks, "dictation", { type: mimeType.split(";")[0] }));
      };
      recorder.start();
      timer = setTimeout(stop, limitSeconds * 1000);
      ready(stream);
    } catch (error) {
      if (done) return;
      discard();
      fail(
        error.name === "NotAllowedError"
          ? "Microphone access is blocked. Allow it in your browser or type a note."
          : error.message,
      );
    }
  }
  start();
  return { stop, discard };
}
