import { useEffect, useState } from "react";
import { BookOpen, Download, Pencil, Search, Trash2 } from "lucide-react";
import {
  type Doc,
  type Paper,
  type View,
  nameOf,
  validPaper,
  fingerprint,
} from "./api";
import { Dialog, PageViewer } from "./Inspect";
import {
  type Note,
  citation,
  filterNotes,
  markdown,
  splitTags,
} from "./notebook";
import { Writing } from "./Writing";
import { CopyText, useNotes } from "./Saved";

function download(notes: Note[]) {
  const url = URL.createObjectURL(
    new Blob([markdown(notes)], { type: "text/markdown;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "citeflow-notebook.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

function Entry({
  note,
  open,
  available,
}: {
  note: Note;
  open: () => void;
  available: boolean;
}) {
  const { commit } = useNotes();
  const [mode, setMode] = useState<"edit" | "delete">();
  const [warning, warn] = useState("");
  const { doc, page, quote, question, answer, tags, memo } = note;
  function update(next: Note, remove = false) {
    if (!commit(next, remove))
      return warn(
        "Couldn’t update your notebook. Check browser storage and free space.",
      );
    warn("");
    setMode(undefined);
  }
  return (
    <article className="note">
      <div className="origin">
        {note.kind} · p. {page}
      </div>
      <h3>{nameOf(doc)}</h3>
      <p className="byline">
        {[doc.metadata.authors, doc.metadata.year, doc.metadata.doi]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {question && <h4>{question}</h4>}
      {answer && <p>{answer}</p>}
      {answer ? (
        <details>
          <summary>Original passage</summary>
          <blockquote>{quote}</blockquote>
        </details>
      ) : (
        <blockquote>{quote}</blockquote>
      )}
      {mode === "edit" ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            update({
              ...note,
              memo: String(f.get("memo")).trim(),
              tags: splitTags(String(f.get("tags"))),
            });
          }}
        >
          <label>
            My note
            <textarea
              name="memo"
              rows={3}
              defaultValue={memo}
              maxLength={10000}
              autoFocus
              placeholder="What makes this useful for your research?"
            />
          </label>
          <label>
            Tags
            <input
              name="tags"
              defaultValue={tags.join(", ")}
              maxLength={300}
              placeholder="Methods, limitations, project name"
            />
          </label>
          <div className="note-actions">
            <button className="primary">Save changes</button>
            <button type="button" onClick={() => setMode(undefined)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          {memo && <p className="memo">{memo}</p>}
          {tags.length > 0 && (
            <p className="note-tags">{tags.map((t) => "#" + t).join("  ")}</p>
          )}
          {mode === "delete" ? (
            <div className="note-actions">
              Remove this entry and its note?
              <button className="remove" onClick={() => update(note, true)}>
                Remove
              </button>
              <button onClick={() => setMode(undefined)}>Cancel</button>
            </div>
          ) : (
            <div className="note-actions">
              <button onClick={() => setMode("edit")}>
                <Pencil size={15} />
                {memo || tags.length ? "Edit note" : "Add note"}
              </button>
              <button onClick={() => open()}>
                <BookOpen size={15} />
                {available ? "View page" : "Reopen PDF"}
              </button>
              <CopyText label="Copy citation" text={citation(note)} />
              <button
                className="delete"
                title="Delete entry"
                aria-label="Delete entry"
                onClick={() => setMode("delete")}
              >
                <Trash2 size={16} />
              </button>
            </div>
          )}
        </>
      )}
      {warning && <p role="alert">{warning}</p>}
    </article>
  );
}

export function Notebook({
  docs,
  paper,
  close,
}: {
  docs: Doc[];
  paper?: Paper;
  close: () => void;
}) {
  const { notes, warning } = useNotes();
  const [writing, write] = useState(!notes.length);
  const [query, setQuery] = useState("");
  const [view, setView] = useState<View>();
  const [attach, setAttach] = useState<Note>();
  const [problem, setProblem] = useState("");
  const filtered = filterNotes(notes, query);
  const localUrl = view?.localUrl;
  useEffect(
    () => () => {
      if (localUrl) URL.revokeObjectURL(localUrl);
    },
    [localUrl],
  );
  async function reopen(note: Note, file: File) {
    try {
      if (
        !validPaper(file) ||
        (await fingerprint(await file.arrayBuffer())) !== note.doc.document_id
      )
        return setProblem(
          "This file doesn’t match the saved paper. Choose the same version you originally opened.",
        );
      setAttach(undefined);
      setView({
        doc: note.doc,
        number: note.page,
        quote: note.quote,
        localUrl: URL.createObjectURL(
          file.slice(0, file.size, "application/pdf"),
        ),
      });
    } catch {
      setProblem("Couldn’t verify this PDF in your browser. Please try again.");
    }
  }
  return (
    <>
      <Dialog title="Research notebook" close={close}>
        <section className="notebook">
          <p className="byline">
            Saved in this browser only. Export your notes before clearing site
            data.
          </p>
          {warning && <p role="alert">{warning}</p>}
          <div
            className="summary-mode"
            role="group"
            aria-label="Notebook sections"
          >
            <button aria-pressed={writing} onClick={() => write(true)}>
              My notes
            </button>
            <button aria-pressed={!writing} onClick={() => write(false)}>
              Saved passages <span>{notes.length}</span>
            </button>
          </div>
          {writing ? (
            <>
              <Writing />
              <p className="byline export-help">
                Use the .md file in an Obsidian vault or import it into Notion
                as Markdown.
              </p>
            </>
          ) : notes.length === 0 ? (
            <div className="empty-notes">
              <BookOpen size={28} />
              <h3>Keep evidence from your reading</h3>
              <p>
                Use the bookmark beside a finding or an answer, or select text
                on a PDF page and choose Save. The original passage and page
                stay with your notes.
              </p>
            </div>
          ) : (
            <>
              <div className="note-tools">
                <label>
                  <Search size={17} />
                  <input
                    type="search"
                    aria-label="Search notes"
                    placeholder="Search papers, notes or #tags"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </label>
                <button
                  disabled={!filtered.length}
                  onClick={() => download(filtered)}
                  title="Export visible notes as Markdown"
                >
                  <Download size={16} /> Export ({filtered.length})
                </button>
              </div>
              {!filtered.length && (
                <p role="status">
                  No entries match. Try a title, phrase or tag.
                </p>
              )}
              {filtered.map((n) => {
                const current =
                  paper?.doc.document_id === n.doc.document_id
                    ? paper
                    : undefined;
                const available =
                  !!current ||
                  docs.some((d) => d.document_id === n.doc.document_id);
                return (
                  <Entry
                    key={n.id}
                    note={n}
                    available={available}
                    open={() => {
                      if (available)
                        setView({
                          doc: n.doc,
                          number: n.page,
                          quote: n.quote,
                          temporary: current?.temporary,
                        });
                      else {
                        setProblem("");
                        setAttach(n);
                      }
                    }}
                  />
                );
              })}
            </>
          )}
        </section>
      </Dialog>
      {attach && (
        <Dialog
          title="Reopen the original PDF"
          close={() => setAttach(undefined)}
        >
          <div className="attach">
            <p>
              Choose <strong>{attach.doc.filename}</strong> to open page{" "}
              {attach.page}. CiteFlow checks the file in this browser. Your
              notebook retains only saved excerpts and notes.
            </p>
            <input
              type="file"
              aria-label="Choose original PDF"
              accept=".pdf,application/pdf"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void reopen(attach, file);
                event.target.value = "";
              }}
            />
            {problem && <p role="alert">{problem}</p>}
          </div>
        </Dialog>
      )}
      {view && <PageViewer view={view} close={() => setView(undefined)} />}
    </>
  );
}
