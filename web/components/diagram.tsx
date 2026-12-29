// The boxes and arrows the printed notes' diagrams are drawn with (styles: engineering.css).
export type Tone = "" | "accent" | "model" | "tools" | "pass" | "fail" | "warn" | "soft";

/** A labelled box: a bold title and up to three quiet lines, centred. */
export function Node({ x, y, w, h, tone = "", title, lines = [] }:
  { x: number; y: number; w: number; h: number; tone?: Tone; title: string; lines?: string[] }) {
  const top = y + h / 2 - (lines.length * 11) / 2 + 3;
  return (
    <g className={tone === "model" ? "model-t" : undefined}>
      <rect x={x} y={y} width={w} height={h} rx={5} className={`node ${tone}`} />
      <text x={x + w / 2} y={top} className="nt" textAnchor="middle">{title}</text>
      {lines.map((l, i) => <text key={l} x={x + w / 2} y={top + 11.5 * (i + 1)} className="nl" textAnchor="middle">{l}</text>)}
    </g>
  );
}

/** Arrowheads for one SVG (ids must be unique on the page). */
export function Heads({ id }: { id: string }) {
  return (
    <defs>
      {["", "pass", "fail", "soft"].map((t) => (
        <marker key={t} id={`${id}${t}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0,0.6 L7.4,4 L0,7.4 z" className={t ? `mk-${t}` : "mk"} />
        </marker>
      ))}
    </defs>
  );
}

export function Arrow({ d, id, tone = "", both = false }: { d: string; id: string; tone?: "" | "pass" | "fail" | "soft"; both?: boolean }) {
  return <path d={d} className={`arrow ${tone}`} markerEnd={`url(#${id}${tone})`} markerStart={both ? `url(#${id}${tone})` : undefined} />;
}
