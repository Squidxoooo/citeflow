import assert from "node:assert/strict";
import test from "node:test";
import {
  canExplain,
  explain,
  supportedRewrite,
  hasDownload,
  weights,
  cacheName,
} from "../src/explain.ts";

const source = {
  text: "The system monitors temperature every 10 minutes.",
  page_number: 4,
  char_start: 0,
  char_end: 49,
};
const lines = [{ text: source.text, source }];
const question = "How often does it check?";

test("never initiates a model download", async (t) => {
  t.after(() => {
    delete globalThis.LanguageModel;
  });
  globalThis.LanguageModel = {
    availability: async () => "downloadable",
    create: () => assert.fail(),
  };
  assert.equal(await canExplain(), false);
  assert.equal(
    await explain(question, lines, new AbortController().signal),
    null,
  );
});

test("on-device answers keep the server citation or revert to the original", async (t) => {
  t.after(() => {
    delete globalThis.LanguageModel;
  });
  let result,
    closed = 0;
  globalThis.LanguageModel = {
    availability: async () => "available",
    create: async () => ({
      prompt: async (input) => {
        assert.deepEqual(JSON.parse(input), {
          question,
          excerpts: [{ number: 1, text: source.text }],
        });
        return JSON.stringify(result);
      },
      destroy: () => closed++,
    }),
  };
  const run = () => explain(question, lines, new AbortController().signal);
  result = { answer: "It checks every 10 minutes.", source: 1 };
  assert.deepEqual(await run(), { text: result.answer, source });
  for (const bad of [
    { answer: "No source.", source: 0 },
    { answer: "Invented page.", source: 9 },
    { answer: "Every 5 minutes.", source: 1 },
    { answer: "", source: 1 },
    { answer: "https://example.org/", source: 1 },
  ]) {
    result = bad;
    assert.equal(await run(), null);
  }
  assert.equal(closed, 6);
});

test("a rewrite must preserve quantities, uncertainty and negation", () => {
  const original = {
    text: "The system may check temperature every 10 minutes.",
    source,
  };
  for (const bad of [
    "It may check temperature every 10 days.",
    "It may check temperature every 15 minutes.",
    "It checks temperature every 10 minutes.",
    "It may never check temperature every 10 minutes.",
    "It may check temperature.",
    "UNKNOWN.",
  ]) {
    assert.equal(supportedRewrite(bad, original), null);
  }
  const answer = "It may take a temperature reading every 10 minutes.";
  assert.deepEqual(supportedRewrite(answer, original), {
    text: answer,
    source,
  });
});

test("a cancelled download or unavailable storage never counts as a cached model", async (t) => {
  const saved = globalThis.caches;
  t.after(() => {
    if (saved) globalThis.caches = saved;
    else delete globalThis.caches;
  });
  globalThis.caches = { match: async () => undefined };
  assert.equal(await hasDownload(), false);
  globalThis.caches = {
    match: async () => {
      throw new Error("storage blocked");
    },
  };
  assert.equal(await hasDownload(), false);
  globalThis.caches = {
    match: async (url, options) =>
      url === weights && options.cacheName === cacheName ? {} : undefined,
  };
  assert.equal(await hasDownload(), true);
});
