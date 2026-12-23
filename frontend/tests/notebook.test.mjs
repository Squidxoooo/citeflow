import test from "node:test";
import assert from "node:assert/strict";
import {
  createNote,
  readNotes,
  markdown,
  sameEvidence,
  filterNotes,
  prefix,
  splitTags,
} from "../src/notebook.ts";

const doc = {
  filename: "paper.pdf",
  document_id: "a".repeat(64),
  metadata: {
    title: "A study",
    authors: "Lee",
    year: 2020,
    doi: "10.1000/test",
  },
  pages: 90,
};
const first = {
  doc,
  kind: "Answer",
  quote: "The score was 72%.",
  answer: "It scored 72%.",
  page: 7,
  question: "What score?",
};

test("an entry contains the evidence and attribution without the PDF or other pages", () => {
  const saved = createNote({
    ...first,
    temporary: { pages: ["other secret text"], url: "blob:old" },
    doc: {
      ...doc,
      warnings: ["unrelated"],
      metadata: { ...doc.metadata, untrusted: "private text" },
    },
  });
  const data = JSON.stringify(saved);
  assert.doesNotMatch(data, /secret|blob:|unrelated|private/);
  assert.equal(saved.quote, first.quote);
  assert.equal(saved.answer, first.answer);
  assert.match(markdown([saved]), /Lee.*2020.*A study.*p. 7.*10.1000\/test/);
  assert.ok(sameEvidence(saved, { ...first, quote: "The score\nwas 72%." }));
  for (const change of [
    { page: 8 },
    { question: "Why?" },
    { doc: { ...doc, document_id: "b".repeat(64) } },
  ]) {
    assert.ok(!sameEvidence(saved, { ...first, ...change }));
  }
});
test("saved notes survive malformed neighbors and support tags and search", () => {
  const note = createNote(first);
  note.memo = "Compare across papers";
  note.tags = splitTags("Methods, #model , methods,");
  const values = {
    [prefix + note.id]: JSON.stringify(note),
    [prefix + "corrupt"]: "bad",
    other: "{}",
  };
  const { notes, damaged } = readNotes({
    length: 3,
    key: (i) => Object.keys(values)[i],
    getItem: (k) => values[k],
  });
  assert.ok(damaged);
  assert.equal(notes.length, 1);
  assert.deepEqual(notes[0].tags, ["methods", "model"]);
  assert.deepEqual(filterNotes(notes, "LEE #model compare"), notes);
  assert.equal(filterNotes(notes, "#mode").length, 0);
  assert.equal(notes[0].memo, note.memo);
});
test("Markdown export escapes raw HTML and remote images", () => {
  const value = markdown([
    createNote({ ...first, quote: "<b> ![a](https://localhost) \n## hi" }),
  ]);
  assert.ok(!value.includes("![a]"));
  assert.ok(!value.includes("\n## hi"));
  assert.ok(value.includes("\\<b\\>"));
});
