// Small marks used in more than one panel. Each pairs its colour with a word, sign or shape.
import type { Holding, Kind, Status } from "@/lib/desk";

/** A change in value: the figure already has its sign, so colour only repeats it. */
export function Change({ by, children }: { by: number | null; children: React.ReactNode }) {
  return <span className={by === null || by === 0 ? "flat" : by > 0 ? "up" : "down"}>{children}</span>;
}

/** The server's confidence level (it follows the method), said in words. */
const TRUST: Record<Holding["confidence"], [verdict: string, why: string]> = {
  high: ["Market price", "This is what it traded at."],
  medium: ["Good estimate", "Worked out with a standard method and real market rates."],
  low: ["Rough estimate", "There is no market price for this, so treat it with care."],
};

export function Trust({ level }: { level: Holding["confidence"] }) {
  const [verdict, why] = TRUST[level];
  return <p className="trust"><b>{verdict}.</b> {why}</p>;
}

const STATUS: Record<Status, [mark: string, word: string]> = {
  running: ["●", "Running"], ok: ["✓", "Done"], refused: ["!", "Refused"], failed: ["✕", "Failed"],
};

export function StatusMark({ status, word = false }: { status: Status; word?: boolean }) {
  const [mark, text] = STATUS[status];
  return <span className={`status ${status}`}><span aria-hidden="true">{mark}</span><span className={word ? "" : "sr"}>{text}</span></span>;
}

const KIND: Record<Kind, string> = { data: "Data", maths: "Maths", check: "Check", ai: "AI" };
export const KindTag = ({ kind }: { kind: Kind }) => <span className={`kind ${kind}`}>{KIND[kind]}</span>;

/** On every made-up headline, so that no single row can pass for real news. */
export const InventedNews = () => <span className="tag fake">invented</span>;
