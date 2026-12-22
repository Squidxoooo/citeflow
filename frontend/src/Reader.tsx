import { useEffect, useId, useRef, useState } from "react";
import {
  BookOpen,
  ChevronDown,
  ChevronRight,
  FileText,
  Columns2,
  LoaderCircle,
  MessageCircle,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import {
  type Doc,
  type Paper,
  type ReadingLine,
  type Results,
  type View,
  request,
  message,
} from "./api";
import { canExplain, explain } from "./explain";
import { PageViewer } from "./Inspect";

import { Brief, Compare, CitedLine, Papers, type PaperProps } from "./Reading";
const modes = [
  { id: "summary", label: "Summary", icon: FileText },
  { id: "ask", label: "Ask", icon: MessageCircle },
  { id: "search", label: "Search", icon: Search },
  { id: "compare", label: "Compare", icon: Columns2 },
] as const;
type Mode = (typeof modes)[number]["id"];

type Turn = { question: string; lines: ReadingLine[] };

function Reply({
  turn,
  paper,
  inspect,
  device,
}: PaperProps & { turn: Turn; device: boolean }) {
  const { question, lines } = turn;
  const [plain, setPlain] = useState<ReadingLine | null>(null);
  const [status, setStatus] = useState<"idle" | "busy" | "failed">("idle");
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  async function simplify() {
    if (plain) {
      setPlain(null);
      return;
    }
    const job = new AbortController();
    controller.current = job;
    setStatus("busy");
    const timeout = window.setTimeout(() => job.abort(), 20000);
    try {
      const result = await explain(question, lines, job.signal);
      if (!result || job.signal.aborted) throw new Error();
      setPlain(result);
      setStatus("idle");
    } catch {
      setStatus("failed");
    } finally {
      clearTimeout(timeout);
    }
  }

  return (
    <article>
      <h2>{question}</h2>
      <div className="speaker">
        <img src="/mark.svg" width={21} alt="" />
        CiteFlow
      </div>
      {lines.length ? (
        (plain ? [plain] : lines).map((line, j) => (
          <p key={j}>
            <CitedLine line={line} paper={paper} inspect={inspect} />
          </p>
        ))
      ) : (
        <p>
          I couldn’t verify that in this paper. Try a narrower question or look
          up a term in Search.
        </p>
      )}
      {device && !!lines.length && (
        <div className="explain">
          {plain && <span>On-device AI · Check the source</span>}
          {status === "failed" && <span>Couldn't simplify this answer.</span>}
          <button disabled={status === "busy"} onClick={() => void simplify()}>
            {plain
              ? "Show original answer"
              : status === "busy"
                ? "Simplifying…"
                : "Explain simply"}
          </button>
        </div>
      )}
    </article>
  );
}

function Conversation({ paper, inspect }: PaperProps) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [device, setDevice] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    void canExplain().then(setDevice);
  }, []);
  useEffect(() => {
    if (turns.length && form.current?.getClientRects().length) {
      form.current.scrollIntoView({ block: "nearest" });
    }
  }, [turns]);
  const job = useRef<AbortController | null>(null);
  useEffect(() => () => job.current?.abort(), []);
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const previous = turns[turns.length - 1];
  const sample = paper.doc.metadata.paper === "hdbscan";
  const prompts = [...paper.summary.prompts];
  if (sample)
    prompts.push("Which outlier detector does the hdbscan library support?");
  async function ask(input: string) {
    const question = input.trim();
    if (!question || pending) return;
    setPending(question);
    setQuery("");
    setError("");
    const scope = paper.temporary
      ? {
          temporary: {
            filename: paper.doc.filename,
            pages: paper.temporary.pages,
          },
        }
      : { document_id: paper.doc.document_id };
    try {
      job.current = new AbortController();
      const { lines } = await request<{ lines: ReadingLine[] }>("/api/chat", {
        signal: job.current.signal,
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          previous: previous?.lines.length ? previous.question : undefined,
          ...scope,
        }),
      });
      setTurns((old) => [...old, { question, lines }]);
    } catch (e) {
      setQuery(question);
      setError(message(e));
    } finally {
      setPending("");
    }
  }
  return (
    <div className="query chat">
      <div aria-live="polite">
        {turns.map((turn, i) => (
          <Reply
            key={i}
            turn={turn}
            paper={paper}
            inspect={inspect}
            device={device}
          />
        ))}
        {pending && (
          <article>
            <h2>{pending}</h2>
            <p role="status">Checking the paper…</p>
          </article>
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
              disabled={!!pending}
              onClick={() => {
                setTurns([]);
                setError("");
                setQuery("");
              }}
            >
              Clear chat
            </button>
          )}
        </div>
        <div className="query-row">
          <input
            id="ask-paper"
            maxLength={500}
            required
            value={query}
            disabled={!!pending}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={
              turns.length
                ? "Ask another question…"
                : "What would you like to know?"
            }
          />
          <button className="primary" disabled={!!pending || !query.trim()}>
            Ask{pending && <LoaderCircle className="spin" />}
          </button>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
      {!turns.length && !pending && !error && (
        <div className="prompts">
          {prompts.slice(0, 4).map((q) => (
            <button key={q} onClick={() => void ask(q)}>
              {q}
              <ChevronRight size={15} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function preview(value: string, query: string) {
  const text = value.replace(/\s+/g, " ").trim();
  const i = text.toLowerCase().indexOf(query.toLowerCase());
  const first = i < 100 ? 0 : text.lastIndexOf(" ", i - 60) + 1;
  const end = text.indexOf(" ", Math.max(first + 285, i + query.length));
  const stop = end < 0 ? text.length : end;
  return (
    <>
      {first > 0 ? "…" : ""}
      {i >= 0 ? (
        <>
          {text.slice(first, i)}
          <mark>{text.slice(i, i + query.length)}</mark>
          {text.slice(i + query.length, stop)}
        </>
      ) : (
        text.slice(first, stop)
      )}
      {stop < text.length ? "…" : ""}
    </>
  );
}
function QueryPanel({
  paper,
  docs,
  mode,
  inspect,
}: {
  paper?: Paper;
  docs: Doc[];
  mode: "ask" | "search";
  inspect: (view: View) => void;
}) {
  const id = useId();
  const asking = mode === "ask";
  const [query, setQuery] = useState("");
  const [method, setMethod] = useState("hybrid");
  const [last, setLast] = useState("");
  const [results, setResults] = useState<Results | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(input: string) {
    const question = input.trim();
    if (busy || !question) return;
    setBusy(true);
    setError("");
    setQuery(question);
    setLast(question);
    setResults(null);
    const scope = paper?.temporary
      ? {
          temporary: {
            filename: paper.doc.filename,
            pages: paper.temporary.pages,
          },
        }
      : paper
        ? { document_id: paper.doc.document_id }
        : {};
    try {
      const data = await request<Results>("/api/" + mode, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, method, ...scope }),
      });
      setResults(data);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const sample =
    paper?.doc.metadata.paper === "hdbscan" ||
    (!paper && docs.some((d) => d.metadata.paper === "hdbscan"));
  const example = asking
    ? "Which outlier detector does the hdbscan library support?"
    : "cluster stability";
  const scopeName = paper ? "this paper" : "the library";
  return (
    <div className="query">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void run(query);
        }}
      >
        <label htmlFor={id}>
          {asking ? "Ask a question about " : "Find a passage in "}
          {scopeName}
        </label>
        <div className="query-row">
          <input
            id={id}
            maxLength={500}
            required
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={
              asking ? "What would you like to know?" : "Enter a term or topic"
            }
          />
          <button className="primary" disabled={busy || !query.trim()}>
            {asking ? "Ask" : "Search"}
            {busy && <LoaderCircle className="spin" />}
          </button>
        </div>
        <details className="advanced">
          <summary>
            <SlidersHorizontal size={14} />
            Advanced
            <ChevronDown size={14} />
          </summary>
          <label>
            Search method
            <select
              value={method}
              disabled={busy}
              onChange={(e) => {
                setMethod(e.target.value);
                setResults(null);
              }}
            >
              <option value="hybrid">Hybrid · words and meaning</option>
              <option value="bm25">BM25 · words only</option>
              <option value="dense">Semantic · meaning only</option>
            </select>
          </label>
        </details>
      </form>
      {sample && !results && !busy && !error && (
        <button className="example" onClick={() => void run(example)}>
          <span>Try</span> {example}
        </button>
      )}
      <div aria-live="polite">
        {busy && (
          <p className="notice" role="status">
            Reading {scopeName}…
          </p>
        )}
        {error && <p role="alert">{error}</p>}
        {results && (
          <>
            <h2 className="question">{last}</h2>
            {results.abstained && (
              <p>
                I couldn’t find a supported answer in {scopeName}. Try a more
                specific question or search for a phrase.
              </p>
            )}
            {results.hits?.length === 0 && (
              <p>No matching passages. Try another term.</p>
            )}
            {(results.claims ?? results.hits ?? []).map((item) => {
              const p = item.passage;
              const doc =
                paper?.doc ?? docs.find((d) => d.document_id === p.document_id);
              const excerpt = "text" in item ? item : p;
              return (
                <article className="excerpt" key={p.chunk_id}>
                  <p>{preview(excerpt.text, last)}</p>
                  {doc && (
                    <button
                      className="cite"
                      onClick={() =>
                        inspect({
                          doc,
                          number: p.page_number,
                          start: excerpt.char_start,
                          end: excerpt.char_end,
                          temporary: paper?.temporary,
                        })
                      }
                    >
                      <BookOpen size={15} />
                      {!paper && doc.filename + " · "}Page {p.page_number}
                      <ChevronRight size={14} />
                    </button>
                  )}
                </article>
              );
            })}
          </>
        )}
      </div>
    </div>
  );
}

export function Reader({
  paper,
  docs,
  open,
  initialTopic,
}: {
  paper?: Paper;
  docs: Doc[];
  open: (doc: Doc) => void;
  initialTopic?: string;
}) {
  const [mode, setMode] = useState<Mode>("summary");
  const [comparing, setComparing] = useState(false);
  const [view, setView] = useState<View | null>(null);
  return (
    <>
      <div role="group" aria-label="Reading tools" className="tabs">
        {modes
          .filter((m) => m.id !== "compare" || paper)
          .map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              aria-pressed={mode === id}
              onClick={() => {
                setMode(id);
                if (id === "compare") setComparing(true);
              }}
              disabled={!paper && !docs.length && id !== "summary"}
            >
              <Icon size={17} />
              {!paper && id === "summary"
                ? "Papers"
                : !paper && id === "search"
                  ? "Passages"
                  : label}
            </button>
          ))}
      </div>
      <div hidden={mode !== "summary"}>
        {paper ? (
          <section className="summary">
            {paper.summary.sections.length ? (
              <Brief paper={paper} inspect={setView} />
            ) : (
              <p>
                No short overview available. Search the paper or open the
                original PDF.
              </p>
            )}
            {paper.summary.warnings.length > 0 && (
              <details className="notice">
                <summary>Some text couldn’t be read</summary>
                {paper.summary.warnings.map((w) => (
                  <p key={w}>{w}</p>
                ))}
              </details>
            )}
          </section>
        ) : (
          <Papers docs={docs} open={open} initialTopic={initialTopic} />
        )}
      </div>
      {paper && comparing && (
        <div hidden={mode !== "compare"}>
          <Compare docs={docs} paper={paper} inspect={setView} />
        </div>
      )}
      {(["ask", "search"] as const).map((tool) => (
        <div key={tool} hidden={mode !== tool}>
          {tool === "ask" && paper ? (
            <Conversation paper={paper} inspect={setView} />
          ) : (
            <QueryPanel
              paper={paper}
              docs={docs}
              mode={tool}
              inspect={setView}
            />
          )}
        </div>
      ))}
      {view && <PageViewer view={view} close={() => setView(null)} />}
    </>
  );
}
