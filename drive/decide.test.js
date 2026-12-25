import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { RULES, decide, drive, middle, reading, unpack } from "./decide.js";

const page = readFileSync(new URL("./index.html", import.meta.url), "utf8");
const data = unpack(JSON.parse(gunzipSync(Buffer.from(page.match(/const PACKED="([^"]+)"/)[1], "base64"))));
const cable = { dash: "zero", front: "zero", back: "zero" };
const wrong = (broken, from = 600) => Object.fromEntries(RULES.map(([id]) => [id, drive(data, id, broken, from).wrong]));

test("the middle of a list", () => {
  assert.equal(middle([3, 1, 2]), 2);
  assert.equal(middle([4, null, 1, 2, 3]), 2.5);
  assert.equal(middle([null]), null);
});

test("each way of breaking does what it says", () => {
  const list = [500, 400, -10, 300];
  assert.equal(reading(list, 3, "fine", 0), 30);
  assert.equal(reading(list, 2, "fine", 0), null);
  assert.equal(reading(list, 3, "stuck", 1), 40);
  assert.equal(reading(list, 3, "stuck", 2), 40);
  assert.equal(reading(list, 3, "zero", 0), 0);
  assert.equal(reading(list, 3, "high", 0), 37.5);
  assert.equal(reading(list, 0, "zero", 1), 50);
});

test("one broken reading can't fool the middle one, whatever breaks", () => {
  for (const id of ["dash", "front", "back", "gps", "motion", "engine"]) for (const how of ["stuck", "zero", "high", "jumpy"]) assert.ok(wrong({ [id]: how }).middle < 45, `${id} ${how}`);
});

test("one cut cable beats every rule but one vote per system", () => {
  const w = wrong(cable);
  for (const rule of ["trust", "average", "middle"]) assert.ok(w[rule] > 700, rule);
  assert.ok(w.systems < 90);
});

test("the GPS really did read zero for 53 seconds while the car moved", () => {
  const gone = data.gps.map((v, i) => i > 3100 && i < 3800 && v < 10 && data.dash[i] > 100);
  assert.equal(Math.round(gone.filter(Boolean).length / 10), 53);
});

test("with nothing to go on, a rule says so", () => {
  assert.equal(decide("middle", [null, null, null, null, null, null]), null);
});
