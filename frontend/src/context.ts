export type ContextLine = { text: string; page: number; explicit: boolean };

// Match a definition only when the paper names the subject explicitly.
// A sentence that merely uses a term is context, never a definition.
export function paperContext(
  selection: string,
  page: number,
  current: string,
  pages?: string[],
): ContextLine | undefined {
  const words = selection.trim().replace(/\s+/g, " ");
  const short = words.length <= 70 && words.split(" ").length <= 7;
  const terms = short ? [words.replace(/[.,;:?!]+$/, "")] : [];
  for (const match of words.matchAll(/\b[A-Z][A-Z0-9-]{1,10}\b/g)) {
    if (terms.length === 4) break;
    if (!terms.includes(match[0])) terms.push(match[0]);
  }
  const keys = terms.filter((t) => /^[\p{L}\d][\p{L}\d ’'-]{1,69}$/u.test(t));
  if (!keys.length) return;
  const subject = String.raw`\b(?:` + keys.join("|") + String.raw`)\b`;
  const definition = new RegExp(
    String.raw`^(?:The )?` + subject + String.raw` is an? [a-zA-Z-]+ `,
    `i`,
  );
  const explicit = new RegExp(
    String.raw`(?:` +
      subject +
      String.raw` (?:refers? to|(?:is|are) defined as|stands? for|denotes?|means|is short for)|\b(?:we|the authors) define ` +
      subject +
      String.raw` as)\b`,
    "i",
  );
  const mention = new RegExp(subject, "i");
  let example: ContextLine | undefined;
  function scan(text: string, n: number) {
    for (const raw of text
      .replace(/(\p{L})-\s*\n(?=\p{Ll})/gu, "$1")
      .replace(/\s+/g, " ")
      .split(/(?<!\b[A-Z]\.)(?<=[.?!])\s+(?=[A-Z])/)) {
      if (raw.length > 420 || !mention.test(raw)) continue;
      for (const code of keys) {
        if (!/^[A-Z]{2,8}$/.test(code)) continue;
        const i = raw.indexOf("(" + code + ")");
        if (i < 1) continue;
        // Verify every initial. A parenthesized label alone is ambiguous.
        const before = raw
          .slice(0, i)
          .trim()
          .split(/[\s-]+/)
          .slice(-code.length);
        if (
          before
            .map((w) => w[0])
            .join("")
            .toUpperCase() === code
        )
          return {
            text: raw.slice(raw.lastIndexOf(before[0], i), i + code.length + 2),
            page: n,
            explicit: true,
          };
      }
      if (
        (explicit.test(raw) ||
          (definition.test(raw) &&
            !/\b(?:example|exception|consequence|result|case|important|factor|issue)\b/i.test(
              raw,
            ))) &&
        /[.?!]$/.test(raw)
      )
        return { text: raw, page: n, explicit: true };
      if (
        !example &&
        n === page &&
        short &&
        raw.length > words.length + 12 &&
        /[.?!]$/.test(raw)
      )
        example = { text: raw, page: n, explicit: false };
    }
  }
  const local = scan(current, page);
  if (local) return local;
  if (pages)
    for (const [i, text] of pages.entries()) {
      if (i + 1 === page || !mention.test(text)) continue;
      const result = scan(text, i + 1);
      if (result) return result;
    }
  return example;
}

// Explain only an explicit change in the same percentage. Avoid deriving
// causality or comparing unrelated percentages in long tables.
export function percentageChange(text: string) {
  const m =
    /(?<![\d.])(?:(\d{1,3}(?:\.\d{1,3})?)% [^%.\n]{2,90}, (up|down) from (\d{1,3}(?:\.\d{1,3})?)%|(?:rose|grew|jumped|decreased|increased|fell|dropped|declined|went|improved|changed|moved|climbed|surged|reduced|risen|fallen|grown|doubled|down|up) from (\d{1,3}(?:\.\d{1,3})?)% to (\d{1,3}(?:\.\d{1,3})?)%)/i.exec(
      text,
    );
  if (
    !m ||
    /\b(?:between|not|no|may|might|could|if|would|projected|expected|about|roughly|approximately)\b|[~<>±−-]\d/i.test(
      text,
    ) ||
    text.match(/%/g)?.length !== 2
  )
    return;
  const start = Number(m[3] ?? m[4]),
    end = Number(m[1] ?? m[5]);
  if (
    start === end ||
    start > 100 ||
    end > 100 ||
    (m[2] && (m[2].toLowerCase() === "up") !== end > start)
  )
    return;
  const gap = Number(Math.abs(start - end).toFixed(3));
  return (
    "From " +
    start +
    "% to " +
    end +
    "% is " +
    (end > start ? "an increase" : "a decrease") +
    " of " +
    gap +
    " percentage point" +
    (gap === 1 ? "." : "s.")
  );
}

// Preserve both sides of a claim, especially when the second half limits the first.
// Only split a single unambiguous connector in a complete sentence.
export function clauseGuide(text: string) {
  if (!/^[A-Z].+[.!?]$/.test(text) || /[.!?]\s+[A-Z]|[“”"()[\]]/.test(text))
    return;
  const connectors = [
    ...text.matchAll(
      /, (?:but|yet|whereas|although|so|which suggests that) | because /gi,
    ),
  ];
  if (connectors.length !== 1) return;
  const link = connectors[0];
  const left = text.slice(0, link.index),
    right = text.slice(link.index! + link[0].length);
  if (left.split(" ").length < 4 || right.split(" ").length < 4) return;
  const key = link[0].replace(",", "").trim().toLowerCase();
  if (
    key === "because" &&
    /\b(?:no|not|never|isn’t|isn't|didn't|didn’t)\b/i.test(left)
  )
    return;
  const label =
    key === "because"
      ? "Reason given"
      : key === "so"
        ? "Consequence"
        : key === "which suggests that"
          ? "Possible interpretation"
          : key === "whereas"
            ? "Comparison"
            : "What qualifies it";
  return { left, right, label };
}
