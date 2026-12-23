import test from "node:test";
import assert from "node:assert/strict";
import { clauseGuide, paperContext, percentageChange } from "../src/context.ts";
import {
  escapeSource,
  asMarkdown,
  newDraft,
  readWriting,
  writingKey,
} from "../src/drafts.ts";

test("explicit definitions outrank examples and keep the source page", () => {
  const p = [
    "We define travel burden as time spent on the road.",
    "Travel burden varied across counties.",
  ];
  assert.deepEqual(paperContext("travel burden", 2, p[1], p), {
    page: 1,
    text: p[0],
    explicit: true,
  });
  assert.equal(paperContext("travel burden", 2, p[1]).explicit, false);
  assert.equal(
    paperContext("travel burden", 1, "Some other study."),
    undefined,
  );
  assert.equal(paperContext("C++", 2, p[1]), undefined);
});
test("only matching initials count as acronyms", () => {
  const s = "The new Route Usage Index (RUI) varied across counties.";
  assert.equal(paperContext("RUI", 2, s).text, "Route Usage Index (RUI)");
  assert.equal(
    paperContext("RUI", 2, "Report (RUI) on adoption.").explicit,
    false,
  );
});
test("percentage points are differences and need an explicit, unambiguous comparison", () => {
  assert.match(
    percentageChange("40% of employees say yes, up from 20% in 2023."),
    /increase of 20 percentage points/,
  );
  assert.match(
    percentageChange("The share fell from 7.6% to 6.5%."),
    /decrease of 1.1 percentage points/,
  );
  for (const q of [
    "A 30% share versus 20%.",
    "It might rise from 5% to 8%.",
    "It went from 3% to 8% or 12%.",
    "Ranges from 3% to 5%.",
    "It was 15% of all work, up from 20%.",
  ])
    assert.equal(percentageChange(q), undefined);
});
test("notes can be standalone or paper-specific and never overwrite bookmarks", () => {
  const a = { ...newDraft(), title: "Pinned idea", pinned: true, updated: 1 };
  const b = {
    ...newDraft("paper", "Survey"),
    title: "Notes",
    body: "- first\n- second",
    updated: 12,
  };
  const entries = new Map([
    ["citeflow:note:v1:bookmark", "old data"],
    [writingKey + b.id, JSON.stringify(b)],
    [writingKey + a.id, JSON.stringify(a)],
    [writingKey + "broken", "{"],
  ]);
  const storage = {
    length: entries.size,
    key: (i) => Array.from(entries.keys())[i],
    getItem: (k) => entries.get(k),
  };
  assert.deepEqual(
    readWriting(storage).drafts.map((x) => x.id),
    [a.id, b.id],
  );
  assert.equal(readWriting(storage).damaged, true);
  assert.deepEqual(readWriting(storage, "paper").drafts, [b]);
  assert.equal(asMarkdown(b), "# Notes\n\n*Survey*\n\n- first\n- second\n");
  assert.equal(entries.get("citeflow:note:v1:bookmark"), "old data");
});

test("the passage guide separates clauses without removing the qualification", () => {
  assert.deepEqual(
    clauseGuide(
      "Response times fell for new users, but errors did not decline.",
    ),
    {
      left: "Response times fell for new users",
      right: "errors did not decline.",
      label: "What qualifies it",
    },
  );
  assert.equal(
    clauseGuide("It did not fall because the weather suddenly changed."),
    undefined,
  );
  assert.equal(
    clauseGuide(
      "Retention increased for children, but decreased in older patients, so we investigated a new method.",
    ),
    undefined,
  );
  assert.equal(escapeSource("![](url)"), "\\!\\[\\](url)");
});
