import assert from "node:assert/strict";
import test from "node:test";
import { capture } from "../src/clinical/capture.js";
import { whenFree } from "../src/clinical/retry.js";

function fixture(t, deny = false) {
  const files = [],
    errors = [];
  let active,
    released = false,
    limit;
  const stream = {
    getTracks: () => [
      {
        stop() {
          released = true;
        },
      },
    ],
  };
  class Recorder {
    static isTypeSupported(type) {
      return type === "audio/mp4";
    }
    start() {
      this.state = "recording";
      active = this;
    }
    stop() {
      this.state = "inactive";
      queueMicrotask(() => {
        this.ondataavailable({ data: new Blob(["example"]) });
        this.onstop();
      });
    }
  }
  const mediaDevices = {
    async getUserMedia() {
      if (deny) throw new DOMException("Denied", "NotAllowedError");
      return stream;
    },
  };
  const mock = {
    window: { MediaRecorder: Recorder },
    MediaRecorder: Recorder,
    navigator: { mediaDevices },
  };
  for (const [key, value] of Object.entries(mock)) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, key);
    Object.defineProperty(globalThis, key, { value, configurable: true });
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, key, previous);
      else delete globalThis[key];
    });
  }
  t.mock.method(globalThis, "setTimeout", (stop, ms) => {
    assert.equal(ms, 90000);
    limit = stop;
  });
  const session = capture({
    ready() {},
    submit: (file) => files.push(file),
    fail: (e) => errors.push(e),
  });
  return {
    ...session,
    files,
    errors,
    expired: () => limit(),
    interrupted: () => active.stop(),
    released: () => released,
  };
}
test("Stop with a concurrent time limit sends the final audio once", async (t) => {
  const rec = fixture(t);
  await Promise.resolve();
  rec.stop();
  rec.stop();
  rec.expired();
  await Promise.resolve();
  assert.equal(rec.files.length, 1);
  assert.equal(rec.files[0].type, "audio/mp4");
  assert.equal(await rec.files[0].text(), "example");
  assert.ok(rec.released());
});
test("time limit submits without another click", async (t) => {
  const rec = fixture(t);
  await Promise.resolve();
  rec.expired();
  await Promise.resolve();
  assert.equal(rec.files.length, 1);
  assert.ok(rec.released());
});
for (const when of ["while opening", "while recording", "before final data"]) {
  test("discard " + when + " does not upload", async (t) => {
    const rec = fixture(t);
    if (when !== "while opening") await Promise.resolve();
    if (when === "before final data") rec.stop();
    rec.discard();
    await Promise.resolve();
    assert.ok(rec.released());
    assert.deepEqual(rec.files, []);
    assert.deepEqual(rec.errors, []);
  });
}
test("lost microphone discards interrupted capture", async (t) => {
  const rec = fixture(t);
  await Promise.resolve();
  rec.interrupted();
  await Promise.resolve();
  assert.equal(rec.errors.length, 1);
  assert.equal(rec.files.length, 0);
  assert.ok(rec.released());
});
test("permission denial reports a fallback", async (t) => {
  const rec = fixture(t, true);
  await Promise.resolve();
  assert.match(rec.errors[0], /type a note/);
  assert.equal(rec.files.length, 0);
});

test("a busy assistant is asked again without losing the note", async () => {
  const busy = Object.assign(Error("busy"), { busy: true });
  let calls = 0;
  const later = async () => {
    if (++calls < 3) throw busy;
    return "draft";
  };
  assert.equal(await whenFree(later, undefined, 0), "draft");
  assert.equal(calls, 3);
  calls = 0;
  const never = async () => {
    calls++;
    throw busy;
  };
  await assert.rejects(whenFree(never, undefined, 0), busy);
  assert.equal(calls, 9);
  calls = 0;
  await assert.rejects(
    whenFree(never, () => false, 0),
    busy,
  );
  assert.equal(calls, 1);
  calls = 0;
  const broken = async () => {
    calls++;
    throw Error("Provider failed");
  };
  await assert.rejects(whenFree(broken, undefined, 0), /Provider failed/);
  assert.equal(calls, 1);
});
