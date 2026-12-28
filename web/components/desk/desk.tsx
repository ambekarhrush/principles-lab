"use client";
// The dashboard: what is selected, filtered and being edited. Every figure comes from the server
// (use-desk.ts); the parts below only show it.
import { useEffect, useRef, useState } from "react";
import { reasonOf } from "@/lib/desk";
import { affecting } from "@/lib/news";
import { Holdings } from "./holdings";
import { Mechanism } from "./mechanism";
import { headlineButton, NEWS_FILTER, NewsList } from "./news-list";
import { NewsWhy } from "./news-why";
import { NoServer } from "./no-server";
import { TopStrip } from "./top-strip";
import { NEWS, TOOLBAR, useDesk } from "./use-desk";
import { ValuationCard } from "./valuation-card";

/** What is open over the news: how a holding is valued, or why a headline has its rank. */
type Open = { kind: "holding" | "headline"; id: string } | null;

export function Desk() {
  const desk = useDesk();
  const { portfolio, news, run, trouble, refusal, busy } = desk;
  const [selectedId, setSelectedId] = useState("");
  const [filter, setFilter] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [open, setOpen] = useState<Open>(null);
  const [newsFor, setNewsFor] = useState<string | null>(null); // the holding the news is filtered to

  // Closing what covers the news leaves the focus nowhere, so it goes back where it came from. The
  // target is hidden until the next render, hence the ref.
  const focusNext = useRef<(() => HTMLElement | null) | null>(null);
  useEffect(() => {
    focusNext.current?.()?.focus();
    focusNext.current = null;
  });

  if (!portfolio) {
    return trouble ? <NoServer trouble={trouble} retry={desk.load} />
      : <main className="alone"><h1>Live portfolio</h1><p>Asking the local server for the portfolio.</p></main>;
  }

  // An edit can empty the class being shown, and a removed holding can be the selected one.
  const shown = portfolio.classes.some((c) => c.asset_class === filter) ? filter : null;
  const rows = shown ? portfolio.rows.filter((r) => r.asset_class === shown) : portfolio.rows;
  const selected = rows.find((r) => r.id === selectedId) ?? rows[0];

  // Without news there is nothing to go back to, so the card is always there.
  const story = open?.kind === "headline" ? news?.items.find((i) => i.id === open.id) : undefined;
  const card = !news || (open?.kind === "holding" && open.id === selected.id) ? selected : null;
  const only = portfolio.rows.find((r) => r.id === newsFor) ?? null; // a removed holding ends the filter

  function move(id: string) {
    setSelectedId(id);
    if (editing && editing !== id) stopEditing();
    // From the latest state: an action that has just ended may have closed the card.
    setOpen((now) => now?.kind === "holding" ? { kind: "holding", id } : now);
  }
  function select(id: string) {
    move(id);
    setOpen({ kind: "holding", id });
  }
  function close() {
    const was = open;
    setOpen(null);
    focusNext.current = () => was?.kind === "headline" ? headlineButton(was.id) : document.getElementById(`holding-${selected.id}`);
  }
  /** After a change the news is what to look at: nothing may cover the new order. */
  async function setWeight(id: string, weight: number, where?: string) {
    const done = await desk.setWeight(id, weight, where);
    if (done) setOpen(null);
    return done;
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
        refresh={desk.refresh} reset={() => { setEditing(null); setOpen(null); void desk.reset(); }} />

      <div className="notices">
        {trouble ? (
          <p className="notice bad">
            <b>{trouble.answered ? "The server reported a problem." : "The server stopped answering."}</b>{" "}
            {trouble.detail} The figures below are the last ones received.{" "}
            {trouble.answered ? null : <>Start it again with <code>make dashboard</code>. </>}<button onClick={desk.load}>Try again</button>
          </p>
        ) : null}
        {refusal?.where === TOOLBAR || refusal?.where === NEWS ? (
          <p className="notice bad"><b>Nothing was changed.</b> {refusal.reason} <button onClick={desk.clearRefusal}>Close</button></p>
        ) : null}
        {portfolio.warnings.map((w) => <p className="notice" key={w}><b>Old data.</b> {w}</p>)}
      </div>

      {/* A grid with named areas, so the agent can be added as a column on the left. The news takes the
          full height on the right, and the mechanism sits under the table. */}
      <main className="work" onKeyDown={(e) => {
        // In a text box, Esc belongs to the box.
        if (e.key === "Escape" && open && news && !(e.target instanceof HTMLInputElement)) close();
      }}>
        <Holdings portfolio={portfolio} before={desk.before} rows={rows} filter={shown} clearFilter={() => setFilter(null)}
          selected={selected} current={editing ?? card?.id ?? null} select={select} move={move}
          effects={story ? new Map(story.effects.map((e) => [e.id, e.change])) : null} editing={editing} edit={edit} stopEditing={stopEditing}
          setWeight={setWeight} refusal={refusal} busy={busy !== null} />
        <div className="side">
          {news ? (
            <NewsList news={news} only={only} clearOnly={() => setNewsFor(null)} covered={!!(story || card)}
              busy={busy} refresh={desk.refreshNews}
              open={(id) => { stopEditing(); setOpen({ kind: "headline", id }); }} />
          ) : null}
          {news && story ? <NewsWhy key={story.id} item={story} news={news} close={close} /> : null}
          {card ? (
            <ValuationCard key={card.id} holding={card} edit={() => edit(card.id)} busy={busy !== null}
              remove={() => { setEditing(null); void setWeight(card.id, 0); }}
              news={news && {
                count: affecting(news.items, card.id).length,
                show: () => { setNewsFor(card.id); setOpen(null); focusNext.current = () => document.getElementById(NEWS_FILTER); },
                close,
              }} />
          ) : null}
        </div>
        {run ? <Mechanism key={desk.runNumber} run={run} /> : null}
      </main>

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
