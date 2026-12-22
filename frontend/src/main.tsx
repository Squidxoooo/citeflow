import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  ExternalLink,
  Github,
  LibraryBig,
  LoaderCircle,
  LockKeyhole,
  Upload,
} from "lucide-react";
import {
  type Doc,
  type Paper,
  type Summary,
  message,
  nameOf,
  request,
} from "./api";
import { ThemeSwitch } from "./ThemeSwitch";
import { Dialog, Evaluation } from "./Inspect";
import { Reader } from "./Reader";
import "@fontsource/dm-sans/latin-400.css";
import "@fontsource/dm-sans/latin-500.css";
import "@fontsource/dm-sans/latin-600.css";
import "@fontsource/dm-sans/latin-700.css";
import "@fontsource/source-serif-4/latin-400.css";
import "./style.css";

type Library = { documents: Doc[]; uploads_enabled: boolean };
type Screen = "home" | "library" | "paper";

function App() {
  const [screen, setScreen] = useState<Screen>("home");
  const [library, setLibrary] = useState<Library>();
  const [paper, setPaper] = useState<Paper>();
  const [dialog, setDialog] = useState<"help" | "evaluation">();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState("");
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const docs = library?.documents ?? [];
  const sample =
    docs.find((d) => d.metadata.paper === "hdbscan") ??
    docs.find((d) => d.metadata.paper);
  const saves = library?.uploads_enabled;
  const locked = !!loading || !library;

  async function refresh() {
    setError("");
    try {
      const data = await request<Library>("/api/library");
      setLibrary(data);
      return data.documents;
    } catch (e) {
      setError(message(e));
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(
    () => () => {
      if (paper?.temporary) URL.revokeObjectURL(paper.temporary.url);
    },
    [paper],
  );
  useEffect(() => {
    window.scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, [screen]);
  useEffect(() => {
    function stop(e: DragEvent) {
      e.preventDefault();
    }
    window.addEventListener("dragover", stop);
    window.addEventListener("drop", stop);
    return () => {
      window.removeEventListener("dragover", stop);
      window.removeEventListener("drop", stop);
    };
  }, []);
  function navigate(next: Screen) {
    if (loading || !library) return;
    if (next === "home") setPaper(undefined);
    setDragging(false);
    setError("");
    setScreen(next);
  }
  async function openSaved(doc: Doc) {
    const summary = await request<Summary>(
      "/api/library/" + doc.document_id + "/summary",
    );
    setPaper({ doc, summary });
    setScreen("paper");
  }
  async function open(doc: Doc) {
    if (locked) return;
    setError("");
    setLoading("Opening paper…");
    try {
      await openSaved(doc);
    } catch (e) {
      setError(message(e));
    } finally {
      setLoading("");
    }
  }
  async function upload(files: FileList | null) {
    if (locked || !files?.length) return;
    const file = files[0];
    if (
      files.length > 1 ||
      !file.name.toLowerCase().endsWith(".pdf") ||
      !file.size ||
      file.size > 8 * 1024 * 1024
    ) {
      setError("Choose one non-empty PDF up to 8 MB.");
      return;
    }
    setError("");
    setLoading("Reading your paper…");
    try {
      const form = new FormData();
      form.append("file", file);
      const init = { method: "POST", body: form };
      if (saves) {
        const saved = await request<{ document_id: string }>(
          "/api/library",
          init,
        );
        const updated = await refresh();
        const doc = updated?.find((d) => d.document_id === saved.document_id);
        if (!doc)
          throw new Error("The paper was saved. Reopen it from your library.");
        await openSaved(doc);
      } else {
        const { pages, ...summary } = await request<
          Summary & { pages: string[] }
        >("/api/summarize?include_pages=true", init);
        if (!pages.some((text) => text.trim()))
          throw new Error(
            "No selectable text found. Try a text-based PDF instead of a scan.",
          );
        const doc = {
          document_id: "temporary",
          filename: file.name,
          pages: pages.length,
          metadata: {},
          passages: 0,
          warnings: summary.warnings,
        };
        setPaper({
          doc,
          summary,
          temporary: {
            pages,
            url: URL.createObjectURL(
              file.slice(0, file.size, "application/pdf"),
            ),
          },
        });
        setScreen("paper");
      }
    } catch (e) {
      setError(message(e));
    } finally {
      setLoading("");
    }
  }

  return (
    <div className="app">
      <header>
        <div className="bar">
          <button
            className="brand"
            onClick={() => navigate("home")}
            aria-label="CiteFlow home"
          >
            <img src="/mark.svg" width="36" height="36" alt="" />
            CiteFlow
          </button>
          <nav aria-label="Main">
            <button
              disabled={locked}
              onClick={() => navigate("library")}
              aria-current={screen === "library" ? "page" : undefined}
            >
              <LibraryBig size={17} />
              Library
            </button>
            <button onClick={() => setDialog("help")}>How it works</button>
            <span className="divider" />
            <ThemeSwitch />
          </nav>
        </div>
      </header>
      <main className={screen === "home" ? "home" : "workspace"}>
        {screen === "home" && (
          <section className="landing">
            <h1 tabIndex={-1} ref={title}>
              Understand your <span className="focus-word">paper.</span>
            </h1>
            <p className="subtitle">
              Summarize a PDF, ask questions, and jump straight to the source.
            </p>
            <input
              hidden
              ref={picker}
              type="file"
              accept=".pdf,application/pdf"
              aria-label="Upload PDF"
              onChange={(e) => {
                void upload(e.target.files);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              className={"drop" + (dragging ? " dragging" : "")}
              disabled={locked}
              aria-label="Choose PDF"
              aria-describedby="limits"
              onClick={() => picker.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                e.dataTransfer.dropEffect = "copy";
                setDragging(true);
              }}
              onDragLeave={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget as Node | null))
                  setDragging(false);
              }}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                void upload(e.dataTransfer.files);
              }}
            >
              <img
                src="/papers.svg"
                width="158"
                height="113"
                alt=""
                draggable={false}
              />
              <strong>
                {dragging ? "Release to open" : "Drop your PDF here"}
              </strong>
              <span id="limits">Text-based PDF · Up to 8 MB</span>
              <span className="primary">
                {locked ? <LoaderCircle className="spin" /> : <Upload />}
                {loading ||
                  (!library
                    ? error
                      ? "Unavailable"
                      : "Connecting…"
                    : "Choose PDF")}
              </span>
            </button>
            {sample && (
              <p className="sample">
                No PDF handy?{" "}
                <button disabled={locked} onClick={() => void open(sample)}>
                  Try a sample paper
                </button>
              </p>
            )}
          </section>
        )}
        {screen !== "home" && (
          <div className="workspace-head">
            <button
              className="back"
              disabled={locked}
              onClick={() =>
                navigate(screen === "library" && paper ? "paper" : "home")
              }
            >
              {screen === "library" && paper ? (
                <BookOpen size={16} />
              ) : (
                <Upload size={16} />
              )}
              {screen === "library" && paper
                ? "Back to paper"
                : "Open another PDF"}
            </button>
            {loading && <span role="status">{loading}</span>}
            {screen === "paper" && paper ? (
              <>
                <h1 ref={title} tabIndex={-1}>
                  {nameOf(paper.doc)}
                </h1>
                <div className="byline">
                  <span>
                    {[
                      paper.doc.metadata.authors,
                      paper.doc.metadata.year,
                      paper.doc.pages +
                        (paper.doc.pages === 1 ? " page" : " pages"),
                      paper.temporary
                        ? "Temporary upload"
                        : paper.doc.metadata.paper
                          ? "Sample paper"
                          : "Saved in library",
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  <a
                    href={
                      paper.temporary?.url ||
                      "/api/library/" + paper.doc.document_id + "/pdf"
                    }
                    target="_blank"
                    rel="noreferrer"
                  >
                    Original PDF <ExternalLink size={15} />
                  </a>
                </div>
              </>
            ) : (
              <>
                <h1 ref={title} tabIndex={-1}>
                  Library
                </h1>
                <p className="hint">
                  Open a paper, or ask and search across the whole collection.
                </p>
              </>
            )}
          </div>
        )}
        {error && (
          <div role="alert">
            {error}{" "}
            {!library && <button onClick={() => void refresh()}>Retry</button>}
          </div>
        )}
        {paper && (
          <div hidden={screen !== "paper"}>
            <Reader
              key={paper.temporary?.url ?? paper.doc.document_id}
              paper={paper}
              docs={docs}
              open={open}
            />
          </div>
        )}
        {screen === "library" && <Reader docs={docs} open={open} />}
      </main>
      <footer>
        <div className="bar">
          <span className="privacy">
            <LockKeyhole size={14} />
            {!library
              ? "PDF processing runs on the server."
              : saves
                ? "Uploads are saved to this workspace’s library."
                : "The server deletes your PDF after processing."}
          </span>
          <div className="foot-links">
            <button onClick={() => setDialog("evaluation")}>Evaluation</button>
            <a
              href="https://github.com/Squidxoooo/citeflow"
              target="_blank"
              rel="noreferrer"
            >
              <Github size={15} />
              GitHub
            </a>
          </div>
        </div>
      </footer>
      {dialog === "help" && (
        <Dialog title="How CiteFlow works" close={() => setDialog(undefined)}>
          <div className="instructions">
            <h3>Choose a paper</h3>
            <p>
              Drop in a PDF with selectable text, or try a sample from the
              library. Scanned images need text recognition first.
            </p>
            <h3>Read the summary</h3>
            <p>
              Start with the main idea and a few key points. Select a page
              number to see the original wording, then expand for more context.
            </p>
            <h3>Ask or search</h3>
            <p>
              Ask for an overview or a detail, then follow up. Answers use the
              open PDF and can be wrong. Check the page links. Use Search to
              find passages or open Library to compare papers.
            </p>
            <h3>What happens to my PDF?</h3>
            <p>
              {saves
                ? "This workspace saves PDFs and extracted text in its shared library."
                : "The server extracts text and deletes the temporary file. Your tab holds the pages and sends their text back for each question or search. Closing or refreshing clears the paper. Temporary files can contain up to 500 pages and 500,000 characters."}{" "}
              Avoid sensitive documents.
            </p>
            <a
              href="/citeflow-field-guide.pdf"
              target="_blank"
              rel="noreferrer"
            >
              Read the technical guide <ExternalLink size={15} />
            </a>
          </div>
        </Dialog>
      )}
      {dialog === "evaluation" && (
        <Dialog title="Evaluation" close={() => setDialog(undefined)}>
          <Evaluation />
        </Dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
