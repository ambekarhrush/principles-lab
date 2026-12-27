import { useState } from "react";
import type { AssetClass } from "@/lib/desk";
import { pct } from "@/lib/format";

interface Props {
  classes: AssetClass[];
  filter: string | null;
  setFilter: (name: string | null) => void;
}

/**
 * The asset mix as one bar. Ten hues could not be told apart, so the segments are plain grey and
 * the names carry the identity: they sit below in the same order, and pointing at a name or a
 * segment lights up both. The bar repeats the legend, so only the legend is read out.
 */
export function AssetMix({ classes, filter, setFilter }: Props) {
  const [pointed, setPointed] = useState<string | null>(null);
  const lit = pointed ?? filter;
  const props = (name: string) => ({
    "data-lit": name === lit || undefined,
    onClick: () => setFilter(name === filter ? null : name),
    onPointerEnter: () => setPointed(name),
    onPointerLeave: () => setPointed(null),
  });
  return (
    <div className="mix" role="group" aria-label="Asset mix: choose a class to show only its holdings">
      <div className="bar" aria-hidden="true">
        {classes.map((c) => (
          <span key={c.asset_class} title={`${c.asset_class} ${pct(c.weight, 2)}`}
            style={{ flexGrow: Math.max(c.weight, 0) }} {...props(c.asset_class)} />
        ))}
      </div>
      <div className="names">
        {classes.map((c) => (
          <button key={c.asset_class} aria-pressed={c.asset_class === filter} {...props(c.asset_class)}>
            {c.asset_class} <b>{pct(c.weight)}</b>
          </button>
        ))}
      </div>
    </div>
  );
}
