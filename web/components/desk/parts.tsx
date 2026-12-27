// Small marks used in more than one panel. Each pairs its colour with a word, sign or shape.
import type { Holding, Kind, Status } from "@/lib/desk";

/** A change in value: the figure already has its sign, so colour only repeats it. */
export function Change({ by, children }: { by: number | null; children: React.ReactNode }) {
  return <span className={by === null || by === 0 ? "flat" : by > 0 ? "up" : "down"}>{children}</span>;
}

const LEVEL = { low: 1, medium: 2, high: 3 };

export function Confidence({ level }: { level: Holding["confidence"] }) {
  return (
    <span className="confidence">
      <span className="bars" aria-hidden="true">
        {[1, 2, 3].map((n) => <i key={n} data-on={n <= LEVEL[level] || undefined} />)}
      </span>
      {level.charAt(0).toUpperCase() + level.slice(1)}
    </span>
  );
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
