"use client";
// The mechanism, in one row at the foot of each page. What each stage did comes from the run's own
// record (lib/strip.ts). Pointing at a stage explains it; pressing it opens the whole record.
import type { Run } from "@/lib/desk";
import { moment } from "@/lib/format";
import { CHANGING, READING, strip, type PageName, type Shown } from "@/lib/strip";
import { Hint } from "./hint";

interface Props {
  page: PageName;
  run: Run | undefined;
  /** For a question, the status of its answer. */
  outcome?: string;
  /** Open the record, at a step or as a whole. */
  open: (step: number | null) => void;
}

const WORKER = { code: "Code", guard: "Check in code", ai: "AI model", local: "Local AI model" };
const STATE = { idle: "", running: "running now", ok: "done", failed: "did not pass" };

export function Strip({ page, run, outcome, open }: Props) {
  const all = strip(page, run, outcome);
  const box = (s: Shown) => <Box key={s.id} stage={s} open={open} recorded={s.state !== "idle"} />;
  const some = (ids: string[]) => all.filter((s) => ids.includes(s.id)).map(box);
  const rest = all.filter((s) => ![...READING, ...CHANGING].includes(s.id));
  return (
    <section className="mechanism" aria-labelledby="mechanism">
      <div className="about">
        <h2 id="mechanism">Mechanism</h2>
        <p>{page === "ask" ? "An AI agent" : "An AI workflow"}</p>
        {run?.recorded ? <p className="recorded">Recorded {moment(run.recorded)}</p> : null}
        {run?.steps.length ? <button className="link" onClick={() => open(null)}>Full record</button> : null}
      </div>
      {page === "ask" ? (
        <div className="flow">
          {all.slice(0, 2).map(box)}
          <div className="loop" role="group" aria-label="Repeats until the model answers">{all.slice(2, 4).map(box)}</div>
          {all.slice(4).map(box)}
        </div>
      ) : (
        <div className="flow">
          <div className="lanes">
            <div className="flow" role="group" aria-label="When the news is refreshed">{some(READING)}</div>
            <div className="flow" role="group" aria-label="When a weight changes">{some(CHANGING)}</div>
          </div>
          {rest.map(box)}
        </div>
      )}
    </section>
  );
}

function Box({ stage: s, open, recorded }: { stage: Shown; open: Props["open"]; recorded: boolean }) {
  return (
    <Hint className="stage" data-worker={s.worker} data-state={s.state} data-off={s.off || undefined} onClick={() => { if (recorded) open(s.step); }}
      content={<><b>{s.term}</b><i data-worker={s.worker}>{WORKER[s.worker]}</i><p>{s.about}</p>{recorded ? <small>Click for what it did.</small> : null}</>}>
      <b>{s.name}</b><span>{s.line || "\u00a0"}</span>{STATE[s.state] ? <span className="sr">, {STATE[s.state]}</span> : null}
    </Hint>
  );
}
