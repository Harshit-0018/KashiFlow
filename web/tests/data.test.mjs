import test from "node:test";
import assert from "node:assert/strict";
import {
  clock,
  pct,
  tone,
  worst,
  nearest,
  segments,
  incidentText,
} from "../src/data.mjs";

test("quarter-hour labels and signed estimates", () => {
  assert.equal(clock(0), "00:00");
  assert.equal(clock(95), "23:45");
  assert.equal(pct(-5.45), "-5.5%");
  assert.equal(pct(22), "+22.0%");
});
test("bands use the unrounded percentage", () => {
  assert.equal(tone(19.99), "teal");
  assert.equal(tone(20), "amber");
  assert.equal(tone(40), "coral");
});
test("do not connect missing quarters", () => {
  assert.deepEqual(segments([[0], [1], [4], [7], [8]]), [
    [[0], [1]],
    [[4]],
    [[7], [8]],
  ]);
  assert.deepEqual(segments([]), []);
});
test("nearest quarter and largest error handle gaps and ties", () => {
  const rows = [
    [0, 1, 2],
    [4, 50, 12],
    [7, 100, 138],
  ];
  assert.equal(nearest(rows, 6), 2);
  assert.equal(nearest(rows, 2), 0);
  assert.equal(worst(rows), 1);
});
test("incident summaries label the simulated outcome", () => {
  const text = incidentText({
    decision: {
      decision_id: "abc",
      at: "18:20",
      pick: null,
      abstention: "Hold",
      ranking: [],
    },
    review: { verdict: "accept", recorded_at: "timestamp" },
    replay: { reports: [] },
    outcome: { result: "Miss", missed: ["son"] },
    places: { son: { name: "Sonarpura Road" } },
  });
  assert.match(text, /Simulated incident/);
  assert.match(text, /Sonarpura Road/);
  assert.match(text, /First check: Hold/);
});
