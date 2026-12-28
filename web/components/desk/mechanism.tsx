"use client";
// The mechanism panel: the latest run, exactly as the server recorded it (plab/runlog.py).
import { useEffect, useRef, useState } from "react";
import { mainStep, reasonOf, type Run, type Step } from "@/lib/desk";
import { duration, plural } from "@/lib/format";
import { ExchangeDialog, ExchangeSummary } from "./exchanges";
import { KindTag, StatusMark } from "./parts";

export function Mechanism({ run }: { run: Run }) {
  // Until a step is clicked, the panel opens the one that matters: what stopped the run, or its
  // last step. The parent gives each run a new key, so a choice does not carry over to the next.
  const [chosen, setChosen] = useState<number | null>(null);
  const open = run.steps.find((s) => s.id === chosen) ?? mainStep(run);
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
    <section className="mechanism" aria-labelledby="mechanism">
      <header>
        <h2 id="mechanism">Mechanism<small>What the system did, step by step</small></h2>
        <p className="action">
          <StatusMark status={run.status} word />
          <b>{run.action}</b>
          <span>{reason ? "Nothing was changed" : run.summary}</span>
        </p>
        <dl>
          <div><dt>Started</dt><dd>{run.started.slice(11, 19)} UTC</dd></div>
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
                <button aria-expanded={s.id === open.id} aria-controls="step-record" onClick={() => setChosen(s.id)}>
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
          <StepRecord step={open} result={open === run.steps.at(-1) ? run.summary : ""}
            show={(at) => { setChosen(open.id); setRequest(at); }} />
        </div>
      ) : reason ? <p className="quiet"><b>Why it stopped:</b> {reason}</p> : <p className="quiet">This run needed no steps.</p>}
      {open?.exchanges?.length && request !== null ? <ExchangeDialog step={open} first={request} closed={() => setRequest(null)} /> : null}
    </section>
  );
}

/** What one step worked with and what it checked. The last step also gives the run's outcome
    in full, which the header may have to cut short. */
function StepRecord({ step, result, show }: { step: Step; result: string; show: (request: number) => void }) {
  const passed = step.checks.filter((c) => c.passed).length;
  return (
    <div className="opened" id="step-record" role="region" aria-label={`Step ${step.id}: ${step.title}`} tabIndex={0}>
      <h3>
        {step.id}. {step.title}
        {step.checks.length ? <small>{passed} of {plural(step.checks.length, "check")} passed</small> : null}
      </h3>
      {step.status === "refused" || step.status === "failed" ? <p className="why"><b>Why it stopped:</b> {step.detail}</p> : null}
      {/* In full here, because the list may have to cut it short. */}
      {step.status === "ok" && step.detail && !result && !step.checks.length && !step.exchanges?.length ? <p className="why">{step.detail}</p> : null}
      {result ? <p className="why"><b>Result:</b> {result}</p> : null}
      {step.exchanges?.length ? <ExchangeSummary exchanges={step.exchanges} show={show} /> : null}
      {step.facts.length ? (
        <dl className="facts" data-many={step.facts.length > 6 || undefined}>
          {step.facts.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
      ) : null}
      {step.checks.length ? (
        <ul className="checks">
          {step.checks.map((c) => (
            <li key={c.name} className={c.passed ? "ok" : "failed"}>
              <span className="verdict"><span aria-hidden="true">{c.passed ? "✓" : "✕"}</span> {c.passed ? "Pass" : "Fail"}</span>
              <span>{c.name}</span>
              <span className="found">{c.found}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {!step.facts.length && !step.checks.length && !step.exchanges?.length && !result && !step.detail ? <p className="quiet">{step.status === "running" ? "This step is still running." : "This step recorded no further detail."}</p> : null}
    </div>
  );
}
