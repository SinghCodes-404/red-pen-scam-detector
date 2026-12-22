import test from "node:test";
import assert from "node:assert/strict";
import { cut, dissect, stroke, toUnits } from "./text.js";

test("positions survive emoji", () => {
  const text = "🎉🎉 won";
  assert.equal(text.slice(...toUnits(text, [3, 6])), "won");
});
test("overlapping marks keep every character once", () => {
  const pieces = cut("block your account", [{ number: 1, start: 0, end: 10 }, { number: 2, start: 6, end: 18 }]);
  assert.equal(pieces.map((p) => p.text).join(""), "block your account");
  assert.deepEqual(pieces.map((p) => p.marks), [[1], [1, 2], [2]]);
});
test("the owner is found in a misleading link", () => {
  assert.deepEqual(dissect("https://hdfcbank.com.secure-login.top/a?b", "secure-login.top"),
    { before: "https://hdfcbank.com.", owner: "secure-login.top", after: "/a?b" });
  assert.equal(dissect("https://раураl.com", "xn--x.com").owner, "xn--x.com");
});
test("a stroke is repeatable", () => {
  const box = { x: 0, y: 0, width: 80, height: 20 };
  assert.equal(stroke("circle", box, 3), stroke("circle", box, 3));
  assert.ok(!stroke("circle", box, 3).includes("NaN"));
});
