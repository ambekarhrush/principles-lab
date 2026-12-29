"use client";
// The one table, on both pages. The holding's name opens how it is valued, its weight a slider.
// Only the selected row's buttons are in the Tab order, so Tab leaves the table in two presses and
// the arrow keys move between rows.
import { Fragment, useEffect, useRef, useState } from "react";
import { nextSort, sortRows, type Holding, type Portfolio, type Sort, type SortKey } from "@/lib/desk";
import { dollars, pct, plural, signedPct } from "@/lib/format";
import { shortDollars } from "@/lib/news";
import { AddHolding } from "./add-holding";
import { Change } from "./parts";
import { ADD, type Refusal } from "./use-desk";
import { WeightEditor } from "./weight-editor";

const COLUMNS: [key: SortKey, name: string, className: string, help?: string][] = [
  ["name", "Holding", ""],
  ["asset_class", "Class", "class"],
  ["value", "Value", "num value"],
  ["day_return", "Day change", "num", "Change since the previous close"],
  ["weight", "Weight", "num"],
];

const nameButton = (id: string) => document.getElementById(`holding-${id}`);
/** The change the demo makes (DEMO_EDIT in plab/config.py): a hedge, so it turns the news around. */
const TRY = { id: "sp500_put", weight: 0.015 };

interface Props {
  portfolio: Portfolio;
  before: Portfolio | null;
  rows: Holding[];
  filter: string | null;
  clearFilter: () => void;
  /** The row the arrow keys start from. */
  selected: Holding;
  /** The row to mark, because its card is open or its weight is being edited. */
  current: string | null;
  /** What the open headline does to each holding, in the server's figures; null when none is open. */
  effects: Map<string, number> | null;
  select: (id: string) => void;
  /** The arrow keys: the open card follows, but a closed one stays closed. */
  move: (id: string) => void;
  editing: string | null;
  edit: (id: string) => void;
  stopEditing: () => void;
  setWeight: (id: string, weight: number, where?: string) => Promise<boolean>;
  /** Take back the last change; null when there is none. */
  undo: (() => void) | null;
  refusal: Refusal | null;
  busy: boolean;
}

export function Holdings(props: Props) {
  const { portfolio, before, filter, selected, current, effects, select, move, editing, edit, stopEditing, setWeight, undo, refusal, busy } = props;
  const [sort, setSort] = useState<Sort | null>(null);
  const rows = sortRows(props.rows, sort);
  const cash = portfolio.rows.find((r) => r.cash)?.weight ?? 0, top = Math.max(...portfolio.rows.map((r) => r.weight));
  const offer = portfolio.rows.find((r) => r.id === TRY.id && Math.abs(r.weight - TRY.weight) > 0.00005);

  // A row to focus once it is on screen: a holding just added has no row until the next render.
  const focusNext = useRef<string | null>(null);
  useEffect(() => {
    const button = focusNext.current && nameButton(focusNext.current);
    if (button) {
      button.focus();
      focusNext.current = null;
    }
  });

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.target instanceof HTMLInputElement || event.metaKey || event.ctrlKey || event.altKey) return;
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step) {
      event.preventDefault(); // the row moves, not the scroll position
      const next = rows[rows.findIndex((r) => r.id === selected.id) + step];
      if (next) {
        move(next.id);
        nameButton(next.id)?.focus();
      }
    } else if (event.key.toLowerCase() === "e" && !selected.cash) {
      event.preventDefault(); // or the letter would be typed into the box that opens
      edit(selected.id);
    }
  }

  function close(id: string) {
    stopEditing();
    focusNext.current = id;
  }

  async function add(id: string, weight: number) {
    const added = await setWeight(id, weight, ADD);
    if (added) {
      props.clearFilter(); // the new row may belong to a class that is not shown
      move(id); // not select, which would open its card over the news it has just re-ordered
      focusNext.current = id;
    }
    return added;
  }

  return (
    <section className="holdings" aria-labelledby="holdings">
      <header>
        <h2 id="holdings">Holdings<small>{filter ? `${rows.length} of ${portfolio.rows.length}` : portfolio.rows.length}</small></h2>
        {filter ? <button className="chip" onClick={props.clearFilter}>{filter} only <span aria-hidden="true">✕</span><span className="sr">, show all</span></button> : null}
        <p className="keys">{effects ? `${plural(effects.size, "holding")} affected by this headline` : "Click a weight to change it"}</p>
        <div className="buttons">
          {offer ? (
            <button className="btn small" aria-disabled={busy} onClick={() => { if (!busy) { props.clearFilter(); edit(offer.id); void setWeight(offer.id, TRY.weight); } }}>
              Try: {offer.name} to {pct(TRY.weight, 2)}</button>
          ) : null}
          <button className={undo ? "btn small" : "btn small spent"} aria-disabled={busy || !undo} onClick={() => { if (!busy) undo?.(); }}>Undo<span className="sr"> the last change</span></button>
        </div>
      </header>
      <div className="scroller" onKeyDown={onKeyDown}>
        <table>
          <caption className="sr">All holdings. Choose a holding to see how its value is built.</caption>
          <thead>
            <tr>
              {COLUMNS.map(([key, name, className, help]) => {
                const on = sort?.key === key;
                return (
                  <th key={key} scope="col" className={className} aria-sort={on ? (sort.down ? "descending" : "ascending") : undefined}>
                    <button title={help} onClick={() => setSort(nextSort(sort, key))}>
                      {name}<span className="arrow" aria-hidden="true">{on ? (sort.down ? "↓" : "↑") : ""}</span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const on = r.id === current, tab = r.id === selected.id ? 0 : -1;
              const effect = effects?.get(r.id);
              return (
                <Fragment key={r.id}>
                  {editing === r.id ? (
                    <tr className="editing"><td colSpan={COLUMNS.length}>
                      <WeightEditor holding={r} cash={cash} apply={(w) => setWeight(r.id, w)} refused={refusal?.where === r.id} busy={busy} done={() => close(r.id)} />
                    </td></tr>
                  ) : <tr className={on ? "on" : undefined} data-edited={r.edited || undefined} data-hit={effect !== undefined || undefined} onClick={() => select(r.id)}>
                    <th scope="row">
                      <button id={`holding-${r.id}`} className="name" tabIndex={tab} aria-current={on || undefined}>{r.name}</button>
                      {r.terms === "invented" ? <span className="tag" title="A private holding or contract whose terms were made up for this model">invented</span> : null}
                      {effect === undefined ? null : <span className="hit"><span className="sr">, this headline: </span><Change by={effect}>{shortDollars(effect)}</Change></span>}
                      {r.edited ? <span className="tag changed">{editNote(r, before)}</span> : null}
                    </th>
                    <td className="class">{r.asset_class}</td>
                    <td className="num value">{dollars(r.value)}</td>
                    <td className="num"><Change by={r.day_change}>{signedPct(r.day_return, 2)}</Change></td>
                    <td className="num weight">
                      {r.cash ? <Weight of={r} top={top} /> : (
                        <button tabIndex={tab} aria-disabled={busy} title="Change this weight"
                          onClick={(e) => { e.stopPropagation(); edit(r.id); }}>
                          <Weight of={r} top={top} /><span className="sr">, change the weight of {r.name}</span>
                        </button>
                      )}
                    </td>
                  </tr>}
                  {refusal?.where === r.id ? (
                    <tr className="refused">
                      <td colSpan={COLUMNS.length} id={`refused-${r.id}`}>
                        <p><b>Refused, nothing was changed:</b> {refusal.reason}.</p>
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="under">
        <span>{plural(portfolio.rows.filter((r) => r.terms === "invented").length, "holding")} marked <span className="tag">invented</span> have made-up terms, priced with real market data.</span>
      </p>
      <AddHolding available={portfolio.available} add={add} busy={busy} refused={refusal?.where === ADD ? refusal.reason : null} />
    </section>
  );
}

/** The weight, and a bar to compare it with the largest. */
const Weight = ({ of: r, top }: { of: Holding; top: number }) => (
  <><span className="size" aria-hidden="true"><i style={{ width: `${Math.max(0, r.weight / top) * 100}%` }} /></span>{pct(r.weight, 2)}</>
);

/** How an edited row, or the cash that paid for it, is marked. The last edit shows the old weight,
    which is the server's own figure from before it. */
function editNote(r: Holding, before: Portfolio | null): string {
  const word = r.cash ? "cash moved" : "edited";
  if (!before) return word;
  const old = before.rows.find((b) => b.id === r.id);
  if (!old) return "added";
  return old.units === r.units ? word : `was ${pct(old.weight, 2)}`;
}
