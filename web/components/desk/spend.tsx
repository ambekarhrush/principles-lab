"use client";
// "AI used": what every action since the page was opened cost, by model and by kind of token.
import { count, smallCost } from "@/lib/format";
import { ledger, type Recorded, type Row, type Spent } from "@/lib/ledger";
import { Hint } from "./hint";

export function Spend({ runs }: { runs: Record<number, Recorded> }) {
  const { rows, total } = ledger(Object.values(runs)); // whole-number keys keep the order they began in
  return (
    <Hint className="spend" panel="What every action cost" content={<Table rows={rows} total={total} />}>
      <span>AI used</span><b>{count(total.tokens)} tokens · {cost(total)}</b>
    </Hint>
  );
}

/** Never a bare $0 for something that may have cost money (P17). */
const cost = (s: Spent) => s.unknown ? (s.cost ? `at least ${smallCost(s.cost)}` : "cost not known") : `${smallCost(s.cost)}${s.running ? " so far" : ""}`;

function Table({ rows, total }: { rows: Row[]; total: Spent }) {
  return (
    <>
      <table>
        <thead>
          <tr><th scope="col" rowSpan={2}>Action</th><th scope="col" rowSpan={2} className="model">Model</th><th scope="col" rowSpan={2}>Calls</th><th scope="colgroup" colSpan={4}>Tokens</th><th scope="col" rowSpan={2}>Cost</th></tr>
          <tr><th scope="col">Cached</th><th scope="col">New</th><th scope="col">Thinking</th><th scope="col">Answer</th></tr>
        </thead>
        <tbody>
          {rows.map((r, at) => (
            <tr key={rows.length - at}>
              <th scope="row"><span>{r.action}</span>{r.replayed ? <small>Recorded answer shown, paid for earlier</small> : null}</th>
              <td className="model">{r.model ?? (r.running ? "asking now" : r.unknown ? "no reply" : "none, code only")}</td>
              <Figures of={r} />
            </tr>
          ))}
          {rows.length ? null : <tr><td className="none" colSpan={8}>Nothing yet. Ask a question or change a weight.</td></tr>}
        </tbody>
        <tfoot><tr><th scope="row" colSpan={2}>Since you opened this page</th><Figures of={total} /></tr></tfoot>
      </table>
      {total.unknown ? <p>Where the cost is not known, a request came back without a bill, or the page lost contact before it ended.</p> : null}
      <p>The headline filter and the search use a small model on this computer (bge-small), at no cost.</p>
    </>
  );
}

function Figures({ of: s }: { of: Spent }) {
  return (
    <>
      <td>{count(s.calls)}</td>
      {s.split ? [s.split.cached, s.split.new, s.split.thinking, s.split.answer].map((n, at) => <td key={at}>{count(n)}</td>)
        : <td colSpan={4}>{count(s.tokens)}, kinds not recorded</td>}
      <td>{cost(s)}</td>
    </>
  );
}
