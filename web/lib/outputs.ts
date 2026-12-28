// A tool's whole result, laid out for a reader: the same values, in lists and tables instead of
// JSON. Nothing is rounded, renamed beyond "day_change" -> "Day change". Only empty parts are left out,
// and the panel can also show the text as the model received it.
import { label } from "./format";

export interface OutputPart {
  title: string;
  facts: [string, string][];
  columns: string[];
  rows: string[][];
}

type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
type Row = { [key: string]: Json };
const isRow = (x: Json | undefined): x is Row => typeof x === "object" && x !== null && !Array.isArray(x);
const isTable = (x: Json): x is Row[] => Array.isArray(x) && x.length > 0 && x.every(isRow);
/** What a tool says about how to read its figures (P11). It comes after them. */
const NOTES = ["period", "adds_up", "note"];
const DEEPEST = 3; // further in, a part is shown as JSON

/** One value in a cell. A list of plain values is joined; anything deeper stays JSON. */
function cell(x: Json | undefined): string {
  if (x === undefined) return "";
  if (x === null) return "none";
  if (Array.isArray(x) && x.every((y) => y === null || typeof y !== "object")) return x.length ? x.map(cell).join("; ") : "none";
  return typeof x === "object" ? JSON.stringify(x) : String(x);
}

/** Null if the text is not a JSON object. The result itself comes first, what it is about last. */
export function toolOutput(text: string): OutputPart[] | null {
  let whole: Json;
  try {
    whole = JSON.parse(text);
  } catch {
    return null;
  }
  if (!isRow(whole)) return null;
  const { data, error, ...about } = whole;
  const figures = isRow(data) ? Object.fromEntries(Object.entries(data).filter(([key]) => !NOTES.includes(key))) : { data };
  const notes = isRow(data) ? Object.fromEntries(NOTES.filter((key) => Object.hasOwn(data, key)).map((key) => [key, data[key]])) : {};
  return [
    ...(error === undefined ? [] : parts({ error }, "", 0)),
    ...(data === undefined ? [] : parts(figures, "", 0)),
    ...parts(notes, "How to read it", DEEPEST),
    ...parts(about, "About this result", DEEPEST),
  ];
}

function parts(row: Row, title: string, depth: number): OutputPart[] {
  const facts: [string, string][] = [], inside: OutputPart[] = [];
  for (const [key, value] of Object.entries(row)) {
    const name = title && depth < DEEPEST ? `${title}, ${label(key).toLowerCase()}` : label(key);
    if (isRow(value) && !Object.keys(value).length) continue; // such as a call with no inputs
    if (depth < DEEPEST && isTable(value)) {
      const keys = [...new Set(value.flatMap((r) => Object.keys(r)))];
      inside.push({ title: name, facts: [], columns: keys.map(label), rows: value.map((r) => keys.map((k) => cell(Object.hasOwn(r, k) ? r[k] : undefined))) });
    } else if (depth < DEEPEST && isRow(value)) inside.push(...parts(value, name, depth + 1));
    else facts.push([label(key), cell(value)]);
  }
  return [...(facts.length ? [{ title, facts, columns: [], rows: [] }] : []), ...inside];
}
