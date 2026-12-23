import { useEffect, useId, useState, useRef } from "react";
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
  type Rewrite,
  type Results,
  type View,
  request,
  message,
} from "./api";
import { Conversation, ScholarLink } from "./Conversation";
import { Save } from "./Saved";
import { PageViewer } from "./Inspect";

import { Brief, Compare, Papers } from "./Reading";
const modes = [
  { id: "summary", label: "Summary", icon: FileText },
  { id: "ask", label: "Ask", icon: MessageCircle },
  { id: "search", label: "Search", icon: Search },
  { id: "compare", label: "Compare", icon: Columns2 },
] as const;
type Mode = (typeof modes)[number]["id"];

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
                  {doc && (
                    <Save
                      compact
                      item={{
                        doc,
                        page: p.page_number,
                        quote: excerpt.text,
                        kind: asking ? "Answer" : "Passage",
                        question: asking ? last : undefined,
                      }}
                    />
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
  const localRewrite = useRef<Rewrite | null>(null);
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
                original PDF.{" "}
                <button
                  className="page-link"
                  onClick={() =>
                    setView({
                      doc: paper.doc,
                      number: 1,
                      temporary: paper.temporary,
                    })
                  }
                >
                  Read &amp; highlight
                </button>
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
            <Conversation
              localRewrite={localRewrite}
              paper={paper}
              inspect={setView}
            />
          ) : (
            <>
              <QueryPanel
                paper={paper}
                docs={docs}
                mode={tool}
                inspect={setView}
              />
              {tool === "ask" && <ScholarLink />}
            </>
          )}
        </div>
      ))}
      {view && (
        <PageViewer
          rewrite={localRewrite.current ?? undefined}
          view={view}
          close={() => setView(null)}
        />
      )}
    </>
  );
}
