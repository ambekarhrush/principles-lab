"use client";
import { useState } from "react";
import { parseWeight, type Holding } from "@/lib/desk";
import { pct } from "@/lib/format";

interface Props {
  holding: Holding;
  apply: (weight: number) => void;
  cancel: () => void;
  refused: boolean;
}

/** The weight, being typed. Enter applies it, Esc puts the old one back. */
export function WeightEditor({ holding, apply, cancel, refused }: Props) {
  const shown = pct(holding.weight, 2).replace("%", "");
  const [text, setText] = useState(shown);
  const [unreadable, setUnreadable] = useState(false);
  return (
    <form className="editor" onClick={(e) => e.stopPropagation()} onSubmit={(e) => {
      e.preventDefault();
      // Left as it was: sending the rounded figure back would be a tiny trade nobody asked for.
      if (text === shown) return cancel();
      const weight = parseWeight(text);
      setUnreadable(weight === null);
      if (weight !== null) apply(weight);
    }}>
      <input autoFocus inputMode="decimal" autoComplete="off" value={text}
        aria-label={`New weight of ${holding.name}, in percent`}
        aria-invalid={unreadable || refused} aria-describedby={refused ? `refused-${holding.id}` : undefined}
        onFocus={(e) => e.target.select()}
        onChange={(e) => { setText(e.target.value); setUnreadable(false); }}
        onKeyDown={(e) => { if (e.key === "Escape") cancel(); }} />
      {unreadable ? <span className="hint" role="alert">Type a number, such as 8.5</span> : null}
    </form>
  );
}
