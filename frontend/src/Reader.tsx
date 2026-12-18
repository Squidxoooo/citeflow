import { useId, useState } from "react";
import {
  BookOpen,
  ChevronDown,
  ChevronRight,
  FileText,
  LoaderCircle,
  MessageCircle,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import {
  type Doc,
  type Paper,
  type Results,
  type View,
  request,
  message,
} from "./api";
import { PageViewer } from "./Inspect";

const modes = [
  { id: "summary", label: "Summary", icon: FileText },
  { id: "ask", label: "Ask", icon: MessageCircle },
  { id: "search", label: "Search", icon: Search },
] as const;
type Mode = (typeof modes)[number]["id"];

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
                  <p>{excerpt.text}</p>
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
}: {
  paper?: Paper;
  docs: Doc[];
  open: (doc: Doc) => void;
}) {
  const [mode, setMode] = useState<Mode>("summary");
  const [view, setView] = useState<View | null>(null);
  return (
    <>
      <div role="group" aria-label="Reading tools" className="tabs">
        {modes.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            aria-pressed={mode === id}
            onClick={() => setMode(id)}
            disabled={!paper && !docs.length && id !== "summary"}
          >
            <Icon size={17} />
            {!paper && id === "summary" ? "Papers" : label}
          </button>
        ))}
      </div>
      <div hidden={mode !== "summary"}>
        {paper ? (
          <section className="summary">
            <h2>Key passages</h2>
            <p className="hint">
              Selected from the paper. Open a page to see the original context.
            </p>
            {paper.summary.excerpts.length === 0 && (
              <p>
                No complete sentences found. Try searching for a phrase from the
                paper.
              </p>
            )}
            {paper.summary.excerpts.map((excerpt, i) => (
              <article className="excerpt" key={i}>
                <p>{excerpt.text}</p>
                <button
                  className="cite"
                  onClick={() =>
                    setView({
                      doc: paper.doc,
                      temporary: paper.temporary,
                      number: excerpt.page_number,
                      start: excerpt.char_start,
                      end: excerpt.char_end,
                    })
                  }
                >
                  <BookOpen size={15} />
                  Page {excerpt.page_number}
                  <ChevronRight size={14} />
                </button>
              </article>
            ))}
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
          <section className="shelf">
            {!docs.length && (
              <p>Your library is empty. Open a PDF to get started.</p>
            )}
            {docs.map((doc) => (
              <button
                className="paper-row"
                key={doc.document_id}
                onClick={() => open(doc)}
              >
                <FileText size={21} />
                <span>
                  {doc.metadata.title || doc.filename}
                  <small>
                    {[
                      doc.metadata.authors,
                      doc.metadata.year,
                      doc.pages + (doc.pages === 1 ? " page" : " pages"),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </span>
                <ChevronRight size={18} />
              </button>
            ))}
          </section>
        )}
      </div>
      {(["ask", "search"] as const).map((tool) => (
        <div key={tool} hidden={mode !== tool}>
          <QueryPanel paper={paper} docs={docs} mode={tool} inspect={setView} />
        </div>
      ))}
      {view && (
        <PageViewer view={view} change={setView} close={() => setView(null)} />
      )}
    </>
  );
}
