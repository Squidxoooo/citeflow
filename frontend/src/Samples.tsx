import { ArrowRight, ArrowUpRight } from "lucide-react";
import { type Doc, nameOf } from "./api";

// Decorative motifs inspired by the methods, never data from an experiment.
function Figure({ paper }: { paper: string }) {
  const range = (n: number) => Array.from({ length: n }, (_, i) => i);
  return (
    <svg
      className={"figure " + paper}
      viewBox="0 0 104 66"
      aria-hidden="true"
      fill="currentColor"
    >
      {paper === "hdbscan"
        ? [
            [25, 35],
            [63, 17],
            [78, 47],
          ].map(([x, y], k) => (
            <g
              key={k}
              transform={`translate(${x} ${y}) rotate(${k * 57 - 36})`}
            >
              {range(40 - k * 5).map((i) => (
                <circle
                  key={i}
                  r={i % 3 === 0 ? 1.8 : 1.35}
                  opacity={1 - i / 62}
                  cx={Math.cos(i * 2.4) * Math.sqrt(i) * (k ? 2.8 : 4)}
                  cy={Math.sin(i * 2.4) * Math.sqrt(i) * 2.1}
                />
              ))}
            </g>
          ))
        : paper === "umap"
          ? range(15).map((i) => (
              <path
                key={i}
                fill="none"
                stroke="currentColor"
                strokeWidth={1.15}
                opacity={0.45 + i * 0.035}
                d={`M 4 ${46 - i * 1.5} C 37 ${61 - i * 6}, 56 ${-55 + i * 9}, 100 ${35 + i * 0.7}`}
              />
            ))
          : range(3).map((row) =>
              range(row + 1).map((col) => (
                <g
                  key={row + "-" + col}
                  transform={`translate(${16 + col * 25} ${4 + row * 20})`}
                >
                  {row === col
                    ? range(10).map((i) => (
                        <rect
                          key={i}
                          x={2.2 * i}
                          y={16 - 14 * Math.exp(-((i - 4.5) ** 2) / 6)}
                          height={1 + 14 * Math.exp(-((i - 4.5) ** 2) / 6)}
                          width={1.7}
                        />
                      ))
                    : range(29).map((i) => (
                        <circle
                          key={i}
                          r={0.95}
                          opacity={0.72}
                          cx={1 + i * 0.73}
                          cy={
                            8 +
                            Math.sin(i * 7.3) * Math.cos(i) * 4 +
                            ((row + col) % 2 ? 1 : -1) * (i - 14) * 0.35
                          }
                        />
                      ))}
                </g>
              )),
            )}
    </svg>
  );
}
export function Samples({
  docs,
  locked,
  open,
  library,
}: {
  docs: Doc[];
  locked: boolean;
  open: (doc: Doc) => void;
  library: () => void;
}) {
  const selected = ["hdbscan", "umap", "corner"]
    .map((id) => docs.find((d) => d.metadata.paper === id))
    .filter((d): d is Doc => !!d);
  if (!selected.length) return null;
  return (
    <section className="samples" aria-label="Sample papers">
      <div className="section-label">
        <h2>Explore a published paper</h2>
        <button disabled={locked} onClick={library}>
          View library <ArrowRight size={15} />
        </button>
      </div>
      <div className="papers">
        {selected.map((doc) => (
          <button
            key={doc.document_id}
            className={"sample-paper " + doc.metadata.paper}
            disabled={locked}
            onClick={() => open(doc)}
          >
            <Figure paper={doc.metadata.paper!} />
            <span className="sample-text">
              <small>
                {doc.metadata.paper === "corner"
                  ? "corner.py"
                  : doc.metadata.paper?.toUpperCase()}{" "}
                <span>·</span> {doc.metadata.year}
              </small>
              <strong>{nameOf(doc).replace(/^corner.py: /, "")}</strong>
            </span>
            <ArrowUpRight size={17} />
          </button>
        ))}
      </div>
    </section>
  );
}
