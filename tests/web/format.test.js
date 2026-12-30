// Run with: node --test "tests/web/*.test.js"
import assert from "node:assert/strict";
import { test } from "node:test";
import { money, toCents, toCsv, toDate } from "../../src/bonterra/web_app/format.js";

test("dollars become exact cents", () => {
  for (const [text, cents] of [["300", 30000], ["300.5", 30050], [" $1,200.05 ", 120005], ["0.01", 1], ["1.10", 110], ["8.29", 829], ["90071992547409.91", 9007199254740991]]) {
    assert.equal(toCents(text), cents, text);
  }
});

test("anything else is refused, not guessed", () => {
  for (const text of ["", "0", "0.00", "-5", "1.005", "1,20", "12,00.00", "1e3", "abc", "NaN", "Infinity", "٣", "90071992547409.92"]) {
    assert.equal(toCents(text), null, text);
  }
});

test("money and time are shown for people", () => {
  assert.equal(money(970000), "$9,700.00");
  assert.equal(toDate("2026-12-20 03:47:03").toISOString(), "2026-12-20T03:47:03.000Z");
});

test("a spreadsheet file cannot break out of its cell or run a formula", () => {
  assert.equal(toCsv([["a,b", 'say "hi"', null, 5], ["=1+1", "@x", "two\nlines", "fine"]]),
    `"a,b","say ""hi""",,5\r\n'=1+1,'@x,"two\nlines",fine`);
});
