import assert from "node:assert/strict";
import test from "node:test";
import { announced, freshness, pageOf } from "../src/display/freshness.js";

test("stall cutoff and session expiry", () => {
  assert.equal(freshness(29999, 60000), "live");
  assert.equal(freshness(30000, 60000), "stale");
  assert.equal(freshness(60000, 60000), "expired");
  assert.equal(freshness(9000, 9000), "expired");
});
test("only a new call or recall in an already visible room announces", () => {
  const board = (announcement, current = "A14") => ({
    rooms: [{ room: "01", current, announcement }],
  });
  assert.equal(announced({ rooms: [] }, board(1)), false);
  assert.equal(announced(board(1), board(1)), false);
  assert.equal(announced(board(1), board(2)), true);
  assert.equal(announced(board(1), board(2, null)), false);
  const line = Array.from(
    { length: 119 },
    (_, i) => "B" + String(i + 1).padStart(2, "0"),
  );
  assert.deepEqual(
    Array.from({ length: 24 }, (_, i) => pageOf(line, i).slice).flat(),
    line,
  );
  assert.equal(pageOf(line, 24).start, 1);
});
