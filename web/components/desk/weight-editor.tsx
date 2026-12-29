"use client";
import { useEffect, useRef, useState } from "react";
import { cashLeft, mostWeight, parseWeight, type Holding } from "@/lib/desk";
import { pct } from "@/lib/format";

const STEP = 0.05; // percentage points: one press of − or +, or one arrow key on the slider

interface Props {
  holding: Holding;
  /** The cash's own weight now, to show what a new weight would leave. */
  cash: number;
  /** Send a weight to the server. False if it was refused. */
  apply: (weight: number) => Promise<boolean>;
  done: () => void;
  refused: boolean;
  /** Something is running on the server, such as reading the news. */
  busy: boolean;
}

/**
 * Choosing a weight. The slider sends it when it is let go, − and + at once, and a typed figure on
 * Enter, which also closes this. While a weight is on its way, only the last one chosen after it
 * is kept, so holding a key down cannot queue up edits.
 */
export function WeightEditor({ holding, cash, apply, done, refused, busy }: Props) {
  const now = holding.weight * 100;
  const [text, setText] = useState<string | null>(null); // null: what the server has
  const [unreadable, setUnreadable] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const typed = text === null ? null : parseWeight(text);
  const wanted = typed ?? holding.weight, most = mostWeight(cash, holding.weight), left = cashLeft(cash, holding.weight, wanted);

  const next = useRef<number | null>(null), sending = useRef(false);
  async function send(weight: number): Promise<boolean> {
    // The server does one thing at a time, so a weight chosen now would be lost: put the old one back.
    setBlocked(busy && !sending.current);
    if (busy && !sending.current) {
      setText(null);
      return false;
    }
    next.current = weight;
    if (sending.current) return true;
    sending.current = true;
    let fine = true;
    while (next.current !== null) {
      const value = next.current;
      next.current = null;
      fine = await apply(value);
    }
    sending.current = false;
    if (fine) setText(null);
    return fine;
  }
  const choose = (percent: number) => { setUnreadable(false); setText(percent.toFixed(2)); };
  function nudge(by: number) {
    const to = Math.min(most, Math.max(0, wanted * 100 + by));
    choose(to);
    void send(Number(to.toFixed(2)) / 100);
  }

  // React's onChange fires all the way along a drag; the browser's own "change" fires once, at the end.
  const slider = useRef<HTMLInputElement>(null), latest = useRef(send);
  useEffect(() => { latest.current = send; });
  useEffect(() => {
    const input = slider.current!;
    const settled = () => void latest.current(Number(input.value) / 100);
    input.addEventListener("change", settled);
    return () => input.removeEventListener("change", settled);
  }, []);

  const box = useRef<HTMLFormElement>(null);
  // In braces: a newer browser returns a promise here, and React would call it as the clean-up.
  useEffect(() => { box.current?.scrollIntoView({ block: "nearest" }); }, []);
  return (
    <form ref={box} className="editor" aria-label={`Weight of ${holding.name}`} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); done(); } }}
      onSubmit={async (e) => {
        e.preventDefault();
        // Left as it was: sending the rounded figure back would be a tiny trade nobody asked for.
        if (text === null || text === now.toFixed(2)) return done();
        setUnreadable(typed === null);
        if (typed !== null && (await send(typed))) done();
      }}>
      <div className="set">
        <b>{holding.name}</b>
        <button type="button" className="btn square" onClick={() => nudge(-STEP)}><span aria-hidden="true">−</span><span className="sr">Less of {holding.name}</span></button>
        <span className="percent">
          <input autoFocus inputMode="decimal" autoComplete="off" value={text ?? now.toFixed(2)}
            aria-label={`New weight of ${holding.name}, in percent`}
            aria-invalid={unreadable || refused} aria-describedby={refused ? `refused-${holding.id}` : undefined}
            onFocus={(e) => e.target.select()} onChange={(e) => { setText(e.target.value); setUnreadable(false); }} />
          <span aria-hidden="true">%</span>
        </span>
        <button type="button" className="btn square" onClick={() => nudge(STEP)}><span aria-hidden="true">+</span><span className="sr">More of {holding.name}</span></button>
        <button className="btn main">Done</button>
      </div>
      <input ref={slider} type="range" min={0} max={most} step={STEP} value={Math.min(most, wanted * 100)}
        aria-label={`Weight of ${holding.name}`} aria-valuetext={pct(wanted, 2)} onChange={(e) => choose(Number(e.target.value))} />
      <p><span>0% removes it</span>
        {blocked && busy ? <span className="hint" role="alert">Not changed: wait until the other action ends</span>
          : unreadable ? <span className="hint" role="alert">Type a number, such as 8.5</span>
          : left < -0.00005 ? <span className="hint">More than the cash can pay for</span> : <span>Cash left <b>{pct(left, 2)}</b></span>}
        <span>{most.toFixed(2)}%</span></p>
    </form>
  );
}
