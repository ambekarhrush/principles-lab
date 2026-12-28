"use client";
// What a tool returned to the model. It can hold headlines, so it is only ever shown as text (P16).
import { useState } from "react";
import { laidOut } from "@/lib/exchanges";
import { toolOutput } from "@/lib/outputs";

const LONG = 45; // characters: more than this does not fit beside its name
const FIGURE = /^-?\d+(\.\d+)?(e-?\d+)?$/i;

export function ToolOutput({ text }: { text: string }) {
  const [raw, setRaw] = useState(false);
  const parts = toolOutput(text);
  return (
    <div className="returned">
      <p className="part">
        <b>What the tool returned</b>
        {parts ? <button className="link" onClick={() => setRaw(!raw)}>{raw ? "Show as a table" : "Show as the model received it"}</button> : null}
      </p>
      {raw || !parts ? <pre tabIndex={0} role="region" aria-label="The result as the model received it">{laidOut(text) ?? text}</pre> : parts.map((part, i) => (
        <section key={i}>
          {part.title ? <h4>{part.title}</h4> : null}
          {part.facts.length ? (
            <dl className="facts" data-many={part.facts.filter(([, value]) => value.length <= LONG).length > 1 || undefined}>
              {part.facts.map(([name, value], j) => <div key={j} data-long={value.length > LONG || undefined}><dt>{name}</dt><dd>{value}</dd></div>)}
            </dl>
          ) : (
            <div className="wide" tabIndex={0} role="region" aria-label={part.title}>
              <table>
                <thead><tr>{part.columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
                <tbody>
                  {part.rows.map((row, j) => <tr key={j}>{row.map((value, k) => <td key={k} className={FIGURE.test(value) ? "num" : undefined}>{value}</td>)}</tr>)}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ))}
    </div>
  );
}
