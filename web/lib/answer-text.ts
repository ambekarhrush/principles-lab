// The agent's answer, from light markdown to parts the page can show. The text was written by a
// model that may have read a hostile headline, so the result holds plain strings only: no HTML and
// no links, whatever the text says (P16). Marks that are not understood stay as they were typed.

export interface Part {
  text: string;
  bold?: true;
  /** The text is the id of a tool call, such as "T1". */
  cite?: true;
  /** A number the check could not match to its source. */
  wrong?: true;
}
/** A paragraph has one item, a list one for each bullet. */
export interface Block { kind: "paragraph" | "list"; items: Part[][] }

/** Control characters, and those that hide text or show it in another order. */
const UNSEEN = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]/g;
const CITATION = String.raw`\[(?:T\d+)(?:, ?T\d+)*\]`;

type Range = [from: number, to: number];

export function answerBlocks(text: string, calls: string[], issues: { number: string; sentence: string }[] = []): Block[] {
  const clean = text.replace(/\r\n?/g, "\n").replace(UNSEEN, "");
  const wrong = issues.map((i) => find(clean, i.number, i.sentence)).filter((r) => r !== null);
  const known = new Set(calls);

  // Lines first: a bullet starts an item, an empty line ends a block, any other line continues one.
  const ranges: { kind: Block["kind"]; items: Range[] }[] = [];
  let at = 0, open = false;
  for (const line of clean.split("\n")) {
    const end = at + line.length, last = ranges.at(-1);
    const bullet = /^\s*[-*•] +(?=\S)/.exec(line);
    if (!line.trim()) open = false;
    else if (bullet) {
      const item: Range = [at + bullet[0].length, end];
      if (open && last?.kind === "list") last.items.push(item);
      else ranges.push({ kind: "list", items: [item] });
      open = true;
    } else if (open && (last?.kind === "paragraph" || /^\s/.test(line))) last!.items.at(-1)![1] = end;
    else {
      ranges.push({ kind: "paragraph", items: [[at, end]] });
      open = true;
    }
    at = end + 1;
  }
  return ranges.map(({ kind, items }) => ({ kind, items: items.map((r) => parts(clean, trimmed(clean, r), known, wrong)) }));
}

function trimmed(text: string, [from, to]: Range): Range {
  const piece = text.slice(from, to);
  return [from + piece.length - piece.trimStart().length, to - (piece.length - piece.trimEnd().length)];
}

/** Bold, citations and marked numbers in one paragraph or bullet. */
function parts(text: string, [from, to]: Range, known: Set<string>, wrong: Range[]): Part[] {
  const out: Part[] = [];
  let bold = false;
  const add = (a: number, b: number) => {
    // Cut the plain text where a marked number begins and ends.
    const cuts = [a, ...wrong.flat().filter((c) => c > a && c < b).sort((x, y) => x - y), b];
    cuts.slice(0, -1).forEach((start, i) => {
      if (start === cuts[i + 1]) return;
      const marked = wrong.some(([x, y]) => start >= x && start < y);
      out.push({ text: text.slice(start, cuts[i + 1]), ...(bold && { bold }), ...(marked && { wrong: true }) } as Part);
    });
  };
  const marks = [...text.slice(from, to).matchAll(new RegExp(String.raw`\*\*|${CITATION}`, "g"))];
  const stars = marks.filter((m) => m[0] === "**");
  // Stars work in pairs with something between them; one left over is only a star.
  const pairs = new Set<number>();
  for (let i = 0; i + 1 < stars.length; i += 2) {
    if (stars[i + 1].index - stars[i].index > 2) pairs.add(stars[i].index).add(stars[i + 1].index);
  }
  let done = from;
  for (const m of marks) {
    const start = from + m.index;
    if (m[0] === "**") {
      if (!pairs.has(m.index)) continue;
      add(done, start);
      bold = !bold;
    } else {
      const ids = m[0].match(/T\d+/g)!;
      if (!ids.every((id) => known.has(id))) continue;
      add(done, start);
      ids.forEach((id, i) => {
        if (i) out.push({ text: " ", ...(bold && { bold }) } as Part);
        out.push({ text: id, cite: true, ...(bold && { bold }) } as Part);
      });
    }
    done = start + m[0].length;
  }
  add(done, to);
  return out;
}

/**
 * Where a number stands in the text. The check hands back its sentence with small differences (the
 * citation moved before the full stop), so both are compared without spaces, stars, quotation marks
 * and citations. Null if the place is not certain: the number is then only named under the answer.
 */
function find(text: string, number: string, sentence: string): Range | null {
  const token = (at: number, whole: string) => !/[\d.,]/.test(whole[at - 1] ?? "") && !/^(?:\d|[.,]\d)/.test(whole.slice(at + number.length));
  const places = (whole: string): number[] => {
    const found: number[] = [];
    for (let at = whole.indexOf(number); number && at >= 0; at = whole.indexOf(number, at + 1)) if (token(at, whole)) found.push(at);
    return found;
  };
  const all = places(text);
  const [whole, origin] = bare(text), [part] = bare(sentence);
  const start = part ? whole.indexOf(part) : -1;
  const inside = start < 0 ? [] : all.filter((at) => at >= origin[start] && at <= origin[start + part.length - 1]);
  const at = inside[0] ?? (all.length === 1 ? all[0] : undefined);
  return at === undefined ? null : [at, at + number.length];
}

/** The text without what may differ, and where each remaining character came from. */
function bare(text: string): [text: string, origin: number[]] {
  const origin: number[] = [];
  let out = "", from = 0;
  const keep = (to: number) => { for (let i = from; i < to; i++) { out += text[i]; origin.push(i); } };
  for (const m of text.matchAll(new RegExp(String.raw`${CITATION}|[\s*"“”]`, "g"))) {
    keep(m.index);
    from = m.index + m[0].length;
  }
  keep(text.length);
  return [out, origin];
}
