import { useEffect, useRef, useState } from "react";
import { BookText, MessageCircle, Lightbulb, X } from "lucide-react";
import {
  type Doc,
  type Rewrite,
  type ReadingLine,
  request,
  message,
} from "./api";
import { type Evidence, citation } from "./notebook";
import { clauseGuide, paperContext, percentageChange } from "./context";
import { CopyText, Save } from "./Saved";

type ReadingAid = {
  simple: string;
  local?: boolean;
  terms: { term: string; definition: string }[];
};
type PassageAnswer = Pick<ReadingLine, "text" | "glossary">;
type Mode = "define" | "explain" | "ask";

export function PassageTools({
  doc,
  page,
  pageText,
  pages,
  quote,
  clear,
  rewrite,
}: {
  doc: Doc;
  rewrite?: Rewrite;
  page: number;
  pageText: string;
  pages?: string[];
  quote: string;
  clear?: () => void;
}) {
  const [context, setContext] = useState<ReturnType<typeof paperContext>>();
  const change = percentageChange(quote);
  const guide = clauseGuide(quote);
  const [mode, show] = useState<Mode>();
  const [aid, setAid] = useState<ReadingAid>();
  const [pending, setPending] = useState(false);
  const [question, setQuestion] = useState("");
  const [reply, setReply] = useState<{
    question: string;
    lines: PassageAnswer[];
  }>();
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  function start(next?: Mode) {
    active.current?.abort();
    setError("");
    setPending(false);
    show(next);
  }
  async function run(next: Mode, q?: string) {
    start(next);
    const controller = new AbortController();
    active.current = controller;
    const asking = next === "ask";
    if (asking && !q) return;
    if (!asking && !context)
      setContext(paperContext(quote, page, pageText, pages));
    if (!asking && aid && (next === "define" || aid.simple || !rewrite)) return;
    setPending(true);
    if (asking) setReply(undefined);
    const init = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({ text: quote, question: q }),
    };
    try {
      if (asking) {
        const { lines } = await request<{ lines: PassageAnswer[] }>(
          "/api/passage",
          init,
        );
        controller.signal.throwIfAborted();
        setReply({ question: q!, lines });
      } else {
        const result = aid ?? (await request<ReadingAid>("/api/passage", init));
        controller.signal.throwIfAborted();
        if (
          next === "explain" &&
          rewrite &&
          !result.simple &&
          !change &&
          quote.length <= 1200
        ) {
          const source = {
            text: quote,
            page_number: page,
            char_start: 0,
            char_end: Array.from(quote).length,
          };
          const local = new AbortController();
          const cancel = () => local.abort();
          controller.signal.addEventListener("abort", cancel, { once: true });
          const timer = setTimeout(cancel, 25000);
          try {
            const line = await rewrite(
              "Explain this passage in simple words.",
              { text: quote, source },
              local.signal,
            );
            if (!local.signal.aborted && line && line.text !== quote) {
              setAid({ ...result, simple: line.text, local: true });
              return;
            }
          } catch {
            /* Glossary definitions remain available if the model declines. */
          } finally {
            clearTimeout(timer);
            controller.signal.removeEventListener("abort", cancel);
          }
        }
        controller.signal.throwIfAborted();
        setAid(result);
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(message(e));
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }
  const item: Evidence = { doc, page, quote, kind: "Passage" };
  const close = () => (mode ? start() : clear?.());
  if (!quote)
    return (
      <p className="selection-hint">
        Select text on the page to explain it or save a passage.
      </p>
    );
  if (Array.from(quote).length > 3000)
    return (
      <p className="selection-hint">
        Select a shorter passage of up to 3,000 characters.
      </p>
    );
  return (
    <div className="passage-tools">
      <div className="note-actions">
        <button
          aria-pressed={mode === "explain"}
          onClick={() => void run("explain")}
        >
          <Lightbulb size={16} />
          Explain simply
        </button>
        <button
          aria-pressed={mode === "define"}
          onClick={() => void run("define")}
        >
          <BookText size={16} />
          Define terms
        </button>
        <button
          aria-pressed={mode === "ask"}
          onClick={() => start("ask")}
          title="Ask about this passage"
        >
          <MessageCircle size={16} />
          Ask
        </button>
        <Save item={item} />
        <CopyText label="Copy citation" text={citation(item)} />
        {(mode || clear) && (
          <button
            className="delete"
            aria-label={mode ? "Close explanation" : "Clear selection"}
            onClick={close}
          >
            <X size={16} />
          </button>
        )}
      </div>
      {mode && (
        <div className="aid">
          {clear && (
            <details className="selected-quote">
              <summary>Selected text · p. {page}</summary>
              <p className="preview-quote">{quote}</p>
            </details>
          )}
          {mode === "ask" && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (question.trim()) void run("ask", question.trim());
              }}
            >
              <input
                autoFocus
                aria-label="Ask about this passage"
                maxLength={500}
                placeholder="Ask about this passage…"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
              />
              <button
                className="primary"
                disabled={!question.trim() || pending}
              >
                Ask
              </button>
            </form>
          )}
          {pending ? (
            <p role="status">Reading this passage…</p>
          ) : error ? (
            <p role="alert">{error}</p>
          ) : mode === "ask" ? (
            reply && (
              <div role="status">
                {!reply.lines.length ? (
                  <p>
                    I can’t verify that from this passage. Try selecting more
                    context or use Ask for the whole paper.
                  </p>
                ) : (
                  <>
                    <p className="origin">{reply.question}</p>
                    {reply.lines.map((line, i) => (
                      <p key={i}>
                        {line.glossary && <strong>Glossary · </strong>}
                        {line.text}{" "}
                        <Save
                          compact
                          item={{
                            ...item,
                            kind: line.glossary ? "Glossary" : "Answer",
                            question: reply.question,
                            answer: line.text,
                          }}
                        />
                      </p>
                    ))}
                  </>
                )}
              </div>
            )
          ) : (
            aid && (
              <div role="status">
                {mode === "explain" && aid.simple && (
                  <>
                    <p className="origin">
                      {aid.local
                        ? "On-device AI · Check the source"
                        : "In simpler words"}
                    </p>
                    <p>
                      {aid.simple}{" "}
                      <Save
                        compact
                        item={{
                          ...item,
                          kind: "Explanation",
                          answer: aid.simple,
                        }}
                      />
                    </p>
                  </>
                )}
                {mode === "explain" && change && (
                  <p>
                    <strong>In numbers</strong> · {change}
                  </p>
                )}
                {mode === "explain" && !aid.simple && guide && (
                  <>
                    <p>
                      <strong>First point</strong> · {guide.left}
                    </p>
                    <p>
                      <strong>{guide.label}</strong> · {guide.right}
                    </p>
                  </>
                )}
                {context?.explicit &&
                  (mode === "define" || (!aid.simple && !change)) && (
                    <p>
                      <strong>From the paper · p. {context.page}</strong> —{" "}
                      {context.text}{" "}
                      <Save
                        compact
                        item={{
                          doc,
                          page: context.page,
                          kind: "Passage",
                          quote: context.text,
                        }}
                      />
                    </p>
                  )}
                {aid.terms.length > 0 &&
                  (mode === "define" ||
                    (!aid.simple && !change && !context?.explicit)) && (
                    <>
                      <p className="origin">General glossary</p>
                      {aid.terms
                        .slice(0, mode === "explain" ? 2 : 5)
                        .map((t) => (
                          <p key={t.term}>
                            <strong>{t.term}</strong> — {t.definition}{" "}
                            <Save
                              compact
                              item={{
                                ...item,
                                kind: "Glossary",
                                answer: t.term + " — " + t.definition,
                              }}
                            />
                          </p>
                        ))}
                    </>
                  )}
                {!context?.explicit &&
                  !aid.terms.length &&
                  (mode === "define" || (!aid.simple && !change && !guide)) && (
                    <>
                      {context ? (
                        <p>
                          <strong>How it’s used · p. {context.page}</strong> —{" "}
                          {context.text}
                        </p>
                      ) : (
                        <p>
                          {mode === "define"
                            ? "No matching definition. Select a single term or abbreviation to check how the paper uses it."
                            : "I can’t simplify this without guessing. Select a full sentence or ask about a specific claim."}
                        </p>
                      )}
                    </>
                  )}
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
