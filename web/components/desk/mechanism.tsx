"use client";
// One run, exactly as the server recorded it (plab/runlog.py): every step with its facts, checks
// and requests. It opens over the page, from a stage of the strip or from an answer.
import { useEffect, useRef, useState } from "react";
import { mainStep, reasonOf, stoppedStep, type Run, type Step } from "@/lib/desk";
import { duration, moment, plural } from "@/lib/format";
import { ExchangeDialog, ExchangeSummary } from "./exchanges";
import { KindTag, StatusMark } from "./parts";
import { ToolOutput } from "./tool-output";

export const STEP_RECORD = "step-record";

interface Props {
  run: Run;
  /** A question to the agent, not a change to the portfolio or the news. */
  question: boolean;
  /** The step to open, or null for the one that matters most. */
  first: number | null;
  close: () => void;
}

export function Mechanism({ run, question, first, close }: Props) {
  // Until a step is clicked, the one that matters is open: what stopped the run, or its last step.
  const [chosen, setChosen] = useState<number | null>(first);
  const open = run.steps.find((s) => s.id === chosen) ?? mainStep(run, question);
  const reason = reasonOf(run);
  // The request to a model that is open in full, over the page.
  const [request, setRequest] = useState<number | null>(null);

  // Keep the open step in view when there are more steps than fit. Only the list is scrolled:
  // scrollIntoView would also move the page on a phone.
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const box = list.current, row = box?.querySelector('[aria-expanded="true"]')?.parentElement;
    if (!box || !row) return;
    const above = row.offsetTop - box.scrollTop, below = above + row.offsetHeight - box.clientHeight;
    if (above < 0) box.scrollTop += above;
    else if (below > 0) box.scrollTop += below;
  }, [open?.id]);

  return (
    <div className="steps" data-question={question || undefined}>
      <header>
        <div className="top">
          <h2 id="record">What the system did, step by step</h2>
          <button className="btn small" onClick={close}>Close</button>
        </div>
        <p className="action">
          <StatusMark status={run.status} word />
          <b>{run.action}</b>
          <span>{reason ? (question ? "No answer" : "Nothing was changed") : run.summary}</span>
        </p>
        <dl>
          <div className={run.recorded ? "recorded" : undefined}><dt>{run.recorded ? "Recorded" : "Started"}</dt><dd>{run.recorded ? moment(run.recorded) : `${run.started.slice(11, 19)} UTC`}</dd></div>
          <div><dt>Steps</dt><dd>{run.steps.length}</dd></div>
          <div><dt>Total time</dt><dd>{duration(run.ms)}</dd></div>
          <div className="ai"><dt>AI calls:</dt><dd>{run.ai_calls ?? "–"}</dd></div>
        </dl>
      </header>
      {open ? (
        <div className="record">
          <ol ref={list}>
            {run.steps.map((s) => (
              <li key={s.id}>
                <button aria-expanded={s.id === open.id} aria-controls={STEP_RECORD} onClick={() => setChosen(s.id)}>
                  <span className="n">{s.id}</span>
                  <StatusMark status={s.status} />
                  <KindTag kind={s.kind} />
                  <b>{s.title}</b>
                  <span className="detail">{s.detail}</span>
                  <span className="ms">{s.status === "running" ? "Running" : duration(s.ms)}</span>
                </button>
              </li>
            ))}
          </ol>
          <StepRecord key={open.id} step={open} question={question} stopped={open === stoppedStep(run) || !question} result={open === mainStep(run, question) ? run.summary : ""}
            show={(at) => { setChosen(open.id); setRequest(at); }} />
        </div>
      ) : reason ? <p className="quiet"><b>Why it stopped:</b> {reason}</p> : <p className="quiet">This run needed no steps.</p>}
      {open?.exchanges?.length && request !== null ? <ExchangeDialog step={open} question={question} first={request} closed={() => setRequest(null)} /> : null}
    </div>
  );
}

/** What one step worked with and what it checked. The last step also gives the run's outcome
    in full, which the header may have to cut short. */
function StepRecord({ step, question, stopped, result, show }: {
  step: Step;
  question: boolean;
  /** If this step failed, that ended the run. A question goes on after a tool error or a wrong draft. */
  stopped: boolean;
  result: string;
  show: (request: number) => void;
}) {
  const passed = step.checks.filter((c) => c.passed).length;
  const why = stopped ? "Why it stopped" : step.kind === "check" ? "What was wrong" : "Why it failed";
  return (
    <div className="opened" id={STEP_RECORD} role="region" aria-label={`Step ${step.id}: ${step.title}`} tabIndex={0}>
      <h3>
        {step.id}. {step.title}
        {step.checks.length ? <small>{passed} of {plural(step.checks.length, "check")} passed</small> : null}
      </h3>
      {step.status === "refused" || step.status === "failed" ? <p className="why"><b>{why}:</b> {step.detail || "no reason was recorded"}</p> : null}
      {/* In full here, because the list may have to cut it short. */}
      {step.status === "ok" && step.detail && !result && !step.checks.length && !step.exchanges?.length && !step.output ? <p className="why">{step.detail}</p> : null}
      {result ? <p className="why"><b>Result:</b> {result}</p> : null}
      {step.exchanges?.length ? <ExchangeSummary exchanges={step.exchanges} question={question} show={show} /> : null}
      {step.facts.length ? (
        <dl className="facts" data-many={step.facts.length > 6 || !!step.output || undefined}>
          {step.facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
      ) : null}
      {step.checks.length ? (
        <ul className="checks">
          {step.checks.map((c, i) => (
            <li key={i} className={c.passed ? "ok" : "failed"}>
              <span className="verdict"><span aria-hidden="true">{c.passed ? "✓" : "✕"}</span> {c.passed ? "Pass" : "Fail"}</span>
              <span>{c.name}</span>
              <span className="found">{c.found}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {step.output ? <ToolOutput text={step.output} /> : null}
      {!step.facts.length && !step.checks.length && !step.exchanges?.length && !step.output && !result && !step.detail ? <p className="quiet">{step.status === "running" ? "This step is still running." : "This step recorded no further detail."}</p> : null}
    </div>
  );
}
