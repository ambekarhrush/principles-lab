"use client";
// The dashboard: what is selected, filtered and being edited. Every figure comes from the server
// (use-desk.ts); the parts below only show it.
import { useState } from "react";
import { reasonOf } from "@/lib/desk";
import { Holdings } from "./holdings";
import { Mechanism } from "./mechanism";
import { NoServer } from "./no-server";
import { TopStrip } from "./top-strip";
import { TOOLBAR, useDesk } from "./use-desk";
import { ValuationCard } from "./valuation-card";

export function Desk() {
  const desk = useDesk();
  const { portfolio, run, trouble, refusal, busy } = desk;
  const [selectedId, setSelectedId] = useState("");
  const [filter, setFilter] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);

  if (!portfolio) {
    return trouble ? <NoServer trouble={trouble} retry={desk.load} />
      : <main className="alone"><h1>Live portfolio</h1><p>Asking the local server for the portfolio.</p></main>;
  }

  // An edit can empty the class being shown, and a removed holding can be the selected one.
  const shown = portfolio.classes.some((c) => c.asset_class === filter) ? filter : null;
  const rows = shown ? portfolio.rows.filter((r) => r.asset_class === shown) : portfolio.rows;
  const selected = rows.find((r) => r.id === selectedId) ?? rows[0];

  function select(id: string) {
    setSelectedId(id);
    if (editing && editing !== id) stopEditing();
  }
  function edit(id: string) {
    desk.clearRefusal();
    setSelectedId(id);
    setEditing(id);
  }
  function stopEditing() {
    setEditing(null);
    desk.clearRefusal();
  }

  return (
    <div className="desk">
      <TopStrip portfolio={portfolio} filter={shown} setFilter={setFilter} busy={busy}
        refresh={desk.refresh} reset={() => { setEditing(null); void desk.reset(); }} />

      <div className="notices">
        {trouble ? (
          <p className="notice bad">
            <b>{trouble.answered ? "The server reported a problem." : "The server stopped answering."}</b>{" "}
            {trouble.detail} The figures below are the last ones received.{" "}
            {trouble.answered ? null : <>Start it again with <code>make dashboard</code>. </>}<button onClick={desk.load}>Try again</button>
          </p>
        ) : null}
        {refusal?.where === TOOLBAR ? (
          <p className="notice bad"><b>Nothing was changed.</b> {refusal.reason} <button onClick={desk.clearRefusal}>Close</button></p>
        ) : null}
        {portfolio.warnings.map((w) => <p className="notice" key={w}><b>Old data.</b> {w}</p>)}
      </div>

      {/* A grid, so later panels (the agent on the left, news on the right) are added columns. */}
      <main className="work">
        <Holdings portfolio={portfolio} before={desk.before} rows={rows} filter={shown} clearFilter={() => setFilter(null)}
          selected={selected} select={select} editing={editing} edit={edit} stopEditing={stopEditing}
          setWeight={desk.setWeight} refusal={refusal} busy={busy !== null} />
        <ValuationCard key={selected.id} holding={selected} edit={() => edit(selected.id)}
          remove={() => { setEditing(null); void desk.setWeight(selected.id, 0); }} busy={busy !== null} />
      </main>

      {run ? <Mechanism key={desk.runNumber} run={run} /> : null}

      <footer className="foot">
        <span>A model portfolio, invented for this project. It represents no real investor.</span>
        <span>Market data snapshot <code>{portfolio.snapshot}</code></span>
      </footer>

      {/* Read out to screen readers when a run ends; sighted readers see it in the panels. */}
      <p className="sr" role="status">
        {!run || run.status === "running" ? "" : reasonOf(run) ? `Nothing was changed: ${reasonOf(run)}` : run.summary}
      </p>
    </div>
  );
}
