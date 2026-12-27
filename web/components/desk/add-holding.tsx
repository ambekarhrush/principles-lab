"use client";
import { useState } from "react";
import { parseWeight, type Candidate } from "@/lib/desk";

interface Props {
  available: Candidate[];
  add: (id: string, weight: number) => Promise<boolean>;
  refused: string | null;
  busy: boolean;
}

/** Add one of the holdings the server already knows how to price. Cash pays for it. */
export function AddHolding({ available, add, refused, busy }: Props) {
  const [id, setId] = useState("");
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const message = problem || (refused && `Refused, nothing was changed: ${refused}.`);
  if (!available.length) return null;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const weight = parseWeight(text);
    // Zero is how the server removes a holding, so it cannot add one.
    const wrong = !id ? "Choose a holding to add." : !weight ? "Type a weight above zero, such as 2." : "";
    setProblem(wrong);
    if (!wrong && weight && (await add(id, weight))) {
      setId("");
      setText("");
    }
  }

  return (
    <form className="add" onSubmit={submit}>
      <select aria-label="Holding to add" value={id} onChange={(e) => { setId(e.target.value); setProblem(""); }}>
        <option value="">Add a holding</option>
        {available.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.asset_class})</option>)}
      </select>
      <span className="percent">
        <input aria-label="Its weight, in percent" placeholder="Weight" inputMode="decimal" autoComplete="off" value={text}
          aria-invalid={!!message} aria-describedby={message ? "add-problem" : undefined}
          onChange={(e) => { setText(e.target.value); setProblem(""); }} />
        <span aria-hidden="true">%</span>
      </span>
      <button className="btn small" aria-disabled={busy}>Add</button>
      {message ? <p id="add-problem" className="problem">{message}</p> : null}
    </form>
  );
}
