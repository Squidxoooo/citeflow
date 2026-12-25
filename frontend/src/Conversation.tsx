import { type RefObject, useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  BookOpen,
  ChevronRight,
  LoaderCircle,
  Settings2,
} from "lucide-react";
import { type ReadingLine, type Rewrite, request, message } from "./api";
import { cacheName, canExplain, explain, hasDownload } from "./explain";
import { type PaperProps, CitedLine } from "./Reading";
import type { loadChatModel } from "./chatModel";

type LocalModel = Awaited<ReturnType<typeof loadChatModel>>;
type Turn = {
  question: string;
  lines: ReadingLine[];
  tablePage?: number;
  context?: "source" | "next";
  simpler?: ReadingLine[];
  rewrite?: ReadingLine;
};

export function ScholarLink() {
  return (
    <div className="scholar-link">
      <span>Looking for other papers?</span>
      <a
        href="https://scholar.google.com/scholar_labs/search"
        target="_blank"
        rel="noopener noreferrer"
        referrerPolicy="no-referrer"
      >
        Open Google Scholar Labs <ArrowUpRight size={15} aria-hidden="true" />
      </a>
    </div>
  );
}

function scopeFor(paper: PaperProps["paper"]) {
  return paper.temporary
    ? {
        temporary: {
          filename: paper.doc.filename,
          pages: paper.temporary.pages,
        },
      }
    : { document_id: paper.doc.document_id };
}

// Further reading is separate from the answer and never enters follow-up history.
function Evidence({
  paper,
  question,
  inspect,
}: PaperProps & { question: string }) {
  const [lines, setLines] = useState<ReadingLine[]>();
  const [shown, setShown] = useState(false);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");
  const job = useRef<AbortController | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => () => job.current?.abort(), []);

  async function toggle() {
    if (searching) {
      job.current?.abort();
      setSearching(false);
      return;
    }
    if (lines) {
      setShown(!shown);
      return;
    }
    const controller = new AbortController();
    job.current = controller;
    setSearching(true);
    setError("");
    try {
      const results = await request<{ lines: ReadingLine[] }>("/api/evidence", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...scopeFor(paper), question }),
        signal: controller.signal,
      });
      controller.signal.throwIfAborted();
      setLines(results.lines);
      setShown(true);
    } catch (e) {
      if (!controller.signal.aborted) setError(message(e));
    } finally {
      if (job.current === controller && !controller.signal.aborted)
        setSearching(false);
    }
  }

  useEffect(() => {
    if (shown) panel.current?.scrollIntoView({ block: "nearest" });
  }, [shown]);

  return (
    <div className="evidence" ref={panel}>
      <button
        className="evidence-toggle"
        aria-expanded={shown}
        onClick={() => void toggle()}
      >
        {searching ? <LoaderCircle className="spin" /> : <BookOpen />}
        {searching
          ? "Searching the paper… Stop"
          : shown
            ? "Hide related passages"
            : lines
              ? "Show related passages"
              : "Find related passages"}
      </button>
      {error && <p role="alert">{error}</p>}
      {shown && lines && (
        <div className="evidence-list">
          <div role="status">
            {lines.length
              ? "Open a passage to read it in context, highlight it or take a note."
              : "No close matches. Try the paper’s own wording in Search."}
          </div>
          {lines.map(({ source, text }) => (
            <button
              key={source.page_number + "-" + source.char_start}
              onClick={() =>
                inspect({
                  doc: paper.doc,
                  temporary: paper.temporary,
                  number: source.page_number,
                  start: source.char_start,
                  end: source.char_end,
                })
              }
            >
              <span className="evidence-page">p. {source.page_number}</span>
              <span className="evidence-preview">{text}</span>
              <ChevronRight aria-hidden="true" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Reply({ turn, paper, inspect }: PaperProps & { turn: Turn }) {
  const [useOriginal, setOriginal] = useState(false);
  const source = turn.context === "source";
  return (
    <article>
      <h2>{turn.question}</h2>
      <div className="speaker">
        <img src="/mark.svg" width={21} alt="" />
        {source
          ? "CiteFlow · Original text"
          : turn.context === "next"
            ? "CiteFlow · Nearby context"
            : turn.lines.some((line) => !line.glossary)
              ? "CiteFlow · Suggested evidence"
              : "CiteFlow"}
      </div>
      {turn.lines.length ? (
        turn.lines.map((line, j) => (
          <p
            key={j}
            className={turn.lines.length > 1 ? "answer-point" : undefined}
          >
            {line.glossary && (
              <span className="term-tag">
                Glossary · Page shows where the term appears
              </span>
            )}
            <CitedLine
              question={turn.question}
              line={
                j === 0 && turn.rewrite && !useOriginal ? turn.rewrite : line
              }
              paper={paper}
              inspect={inspect}
            />
          </p>
        ))
      ) : source ? (
        <p>I need an earlier answer with a citation to show its source.</p>
      ) : turn.context === "next" ? (
        <p>
          I couldn’t find another connected sentence there. Ask about a
          specific term or open the last citation to read the full page.
        </p>
      ) : turn.tablePage ? (
        <p>
          I found the scores in a table, but I can’t reliably match each score
          to its column.{" "}
          <button
            className="page-link"
            onClick={() =>
              inspect({
                doc: paper.doc,
                number: turn.tablePage!,
                temporary: paper.temporary,
              })
            }
          >
            Check the table on p. {turn.tablePage}
          </button>
        </p>
      ) : (
        <p>
          I couldn’t find a clear answer in the text. Try naming the method or
          dataset, or check the original page for tables and figures.
        </p>
      )}
      {turn.rewrite && (
        <div className="explain">
          <span>On-device AI · Check the source</span>
          <button onClick={() => setOriginal(!useOriginal)}>
            {useOriginal ? "Show AI wording" : "Show original answer"}
          </button>
        </div>
      )}
      {!turn.context &&
        !/^(?:explain that more simply|tell me more|more|go on)$/i.test(
          turn.question,
        ) && (
          <Evidence question={turn.question} paper={paper} inspect={inspect} />
        )}
    </article>
  );
}

export function Conversation({
  paper,
  inspect,
  localRewrite,
}: PaperProps & { localRewrite: RefObject<Rewrite | null> }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [device, setDevice] = useState(false);
  const [enabled, setEnabled] = useState(false);
  const [cached, setCached] = useState(false);
  const [status, setStatus] = useState("");
  const [loadError, setLoadError] = useState("");
  const [writing, setWriting] = useState(false);
  const [settings, setSettings] = useState(false);
  const model = useRef<LocalModel | null>(null);
  const download = useRef<AbortController | null>(null);
  const job = useRef<AbortController | null>(null);
  const rewrite = useRef<AbortController | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const input = useRef<HTMLInputElement>(null);
  // A reader can reuse an already enabled model. Selecting text never downloads one.
  useEffect(() => {
    if (!enabled || pending || writing) return;
    localRewrite.current = (q, line, signal) =>
      model.current
        ? model.current.reply(q, line, signal)
        : explain(q, [line], signal);
    return () => {
      localRewrite.current = null;
    };
  }, [enabled, localRewrite, pending, writing]);
  useEffect(() => {
    let active = true;
    void canExplain().then((ok) => {
      if (active) setDevice(ok);
    });
    void hasDownload().then((ok) => {
      if (active) setCached(ok);
    });
    return () => {
      active = false;
      download.current?.abort();
      job.current?.abort();
      rewrite.current?.abort();
      void model.current?.close();
    };
  }, []);
  useEffect(() => {
    // The sticky composer is already in view, even when it covers a new reply.
    // Scroll the reply itself, leaving space for the composer and the keyboard.
    const composer = form.current;
    const latest = composer?.previousElementSibling?.querySelector(
      "article:last-of-type",
    );
    if (
      !turns.length ||
      !composer ||
      !latest ||
      !composer.getClientRects().length
    )
      return;
    const { top, bottom } = latest.getBoundingClientRect();
    const space =
      (window.visualViewport?.height ?? window.innerHeight) -
      composer.offsetHeight -
      24;
    if (bottom > space) window.scrollBy(0, Math.min(top - 12, bottom - space));
  }, [turns]);
  async function toggle() {
    setLoadError("");
    if (enabled) {
      rewrite.current?.abort();
      setEnabled(false);
      const old = model.current;
      model.current = null;
      await old?.close();
      return;
    }
    if (device) {
      setEnabled(true);
      setSettings(false);
      return;
    }
    const controller = new AbortController();
    download.current = controller;
    setStatus("Loading…");
    try {
      const { loadChatModel } = await import("./chatModel");
      controller.signal.throwIfAborted();
      const engine = await loadChatModel(controller.signal, setStatus, !cached);
      const saved = await hasDownload();
      if (controller.signal.aborted) {
        void engine.close();
        return;
      }
      model.current = engine;
      setCached(saved);
      setEnabled(true);
      setSettings(false);
    } catch {
      const saved = await hasDownload();
      setCached(saved);
      if (!controller.signal.aborted)
        setLoadError(
          cached && !saved
            ? "The saved model is no longer available. Download it again to use local AI."
            : "Couldn’t start local AI. You can still ask questions.",
        );
    } finally {
      download.current = null;
      setStatus("");
    }
  }
  const prompts = [...paper.summary.prompts];
  if (paper.doc.metadata.paper === "hdbscan")
    prompts.push("Which outlier detector does the hdbscan library support?");
  async function ask(raw: string) {
    const question = raw.trim();
    if (!question || pending || writing) return;
    const controller = new AbortController();
    job.current = controller;
    setPending(question);
    setQuery("");
    setError("");
    const previous = turns.at(-1);
    let turn: Turn;
    try {
      const { lines, simpler, tablePage, context } = await request<
        Pick<Turn, "lines" | "simpler" | "tablePage" | "context">
      >("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          ...scopeFor(paper),
          question,
          previous: previous?.lines.length ? previous.question : undefined,
          anchors: previous?.lines
            .slice(0, 3)
            .map(({ source: { page_number, char_start, char_end } }) => ({
              page_number,
              char_start,
              char_end,
            })),
        }),
      });
      controller.signal.throwIfAborted();
      turn = { question, lines, simpler, tablePage, context };
      setTurns((old) => [...old, turn]);
    } catch (e) {
      setQuery((draft) => draft || question);
      if (!controller.signal.aborted) setError(message(e));
      return;
    } finally {
      setPending("");
    }
    const first = turn.lines[0];
    // Brief, factual replies and glossary entries are already direct. Avoid
    // lengthening them or asking a small model to choose a different option.
    if (
      enabled &&
      !turn.context &&
      first &&
      !first.glossary &&
      !first.focus &&
      first.text.length > 48
    ) {
      const ac = new AbortController();
      rewrite.current = ac;
      setWriting(true);
      const timer = window.setTimeout(() => ac.abort(), 30000);
      try {
        const reply = model.current
          ? await model.current.reply(question, first, ac.signal)
          : await explain(question, [first], ac.signal);
        if (reply && !ac.signal.aborted && reply.text !== first.text) {
          setTurns((old) =>
            old.map((t) => (t === turn ? { ...t, rewrite: reply } : t)),
          );
        }
      } catch {
        /* The cited answer remains available if a rewrite fails. */
      } finally {
        clearTimeout(timer);
        setWriting(false);
      }
    }
    if (
      form.current?.contains(document.activeElement) ||
      document.activeElement === document.body
    )
      input.current?.focus({ preventScroll: true });
  }
  const busy = !!pending || writing;
  const lastTurn = turns.at(-1);
  const simpler = lastTurn?.simpler;
  return (
    <div className="query chat">
      <div aria-live="polite">
        {turns.map((turn, i) => (
          <Reply key={i} turn={turn} paper={paper} inspect={inspect} />
        ))}
        {pending && (
          <article>
            <h2>{pending}</h2>
            <p role="status">Checking the paper…</p>
          </article>
        )}
        {writing && (
          <p className="device-note" role="status">
            Simplifying on this device…
          </p>
        )}
      </div>
      <form
        className="compose"
        ref={form}
        onSubmit={(e) => {
          e.preventDefault();
          void ask(query);
        }}
      >
        <div className="chat-label">
          <label htmlFor="ask-paper">
            {turns.length || pending ? "Follow up" : "Ask about this paper"}
          </label>
          {!!turns.length && (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setTurns([]);
                setError("");
                setQuery("");
                input.current?.focus();
              }}
            >
              Clear chat
            </button>
          )}
        </div>
        <div className="query-row">
          <input
            type="text"
            ref={input}
            id="ask-paper"
            maxLength={500}
            required
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={turns.length ? "Ask a follow-up…" : "Type a question…"}
          />
          {busy ? (
            <button
              type="button"
              className="primary"
              onClick={() => {
                if (pending) job.current?.abort();
                else rewrite.current?.abort();
              }}
            >
              <LoaderCircle className="spin" />
              Stop
            </button>
          ) : (
            <button className="primary" disabled={!query.trim()}>
              Ask
            </button>
          )}
        </div>
        <div className="chat-tools">
          <button
            type="button"
            aria-expanded={settings}
            onClick={() => setSettings((v) => !v)}
          >
            <Settings2 size={15} />
            {status || (enabled ? "Local AI on" : "Local AI")}
          </button>
          {!busy && lastTurn?.lines.length && lastTurn.context !== "source" ? (
            <button
              type="button"
              onClick={() => void ask("Where does it say that?")}
            >
              Show source text
            </button>
          ) : null}
          {simpler?.length && !busy ? (
            <button
              type="button"
              onClick={() => {
                setError("");
                setTurns((old) => [
                  ...old,
                  { question: "Explain that more simply", lines: simpler },
                ]);
                input.current?.focus({ preventScroll: true });
              }}
            >
              Explain more simply
            </button>
          ) : null}
        </div>
        {settings && (
          <div className="model-choice">
            <p>
              {device
                ? "Use the AI already installed in this browser to rephrase answers."
                : cached
                  ? "Use Qwen3 0.6B from this browser’s storage to rephrase answers."
                  : enabled
                    ? "Qwen3 0.6B is running for this session. The browser couldn’t save it for later."
                    : "Optional download of about 407 MB, including Qwen3 0.6B from Hugging Face. The browser can cache the model for later."}{" "}
              Only the rewrite runs on this device. CiteFlow’s server still
              processes the question and paper. Check the cited page for errors.
            </p>
            {status ? (
              <button type="button" onClick={() => download.current?.abort()}>
                Cancel
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void toggle()}
                disabled={busy}
              >
                {enabled
                  ? "Turn off"
                  : device || cached
                    ? "Turn on local AI"
                    : "Download and enable"}
              </button>
            )}
            {cached && !status && !enabled && (
              <button
                type="button"
                onClick={async () => {
                  try {
                    await caches.delete(cacheName);
                    setCached(false);
                  } catch {
                    setLoadError(
                      "Couldn’t remove the model. Clear this site’s data in browser settings.",
                    );
                  }
                }}
              >
                Remove download
              </button>
            )}
            {loadError && <p role="alert">{loadError}</p>}
          </div>
        )}
      </form>
      {error && <p role="alert">{error}</p>}
      {!turns.length && !pending && !error && (
        <div className="prompts">
          <p className="device-note">
            Ask works best with a specific term or measurement. Open the cited
            page to check the answer, especially for comparisons and tables.
          </p>
          {prompts.slice(0, 4).map((q) => (
            <button key={q} onClick={() => void ask(q)}>
              {q}
              <ChevronRight size={15} />
            </button>
          ))}
        </div>
      )}
      <ScholarLink />
    </div>
  );
}
