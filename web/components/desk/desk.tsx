"use client";
// The dashboard: which of its two pages is shown, and what is selected, filtered and being edited.
// The portfolio is on both. Every figure comes from the server (use-desk.ts); the parts below only
// show it.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { reasonOf } from "@/lib/desk";
import { affecting, newsBadge, type Item } from "@/lib/news";
import type { PageName } from "@/lib/strip";
import { Agent, QUESTION, whyRanked } from "./agent";
import { Holdings } from "./holdings";
import { headlineButton, NEWS_FILTER, NewsList } from "./news-list";
import { NewsWhy } from "./news-why";
import { NoServer } from "./no-server";
import { Record } from "./record";
import { Strip } from "./strip";
import { TopStrip } from "./top-strip";
import { useAsk } from "./use-ask";
import { NEWS, TOOLBAR, useDesk } from "./use-desk";
import { seen, useRuns } from "./use-runs";
import { ValuationCard } from "./valuation-card";

/** What is open over the news: how a holding is valued, or why a headline has its rank. */
type Open = { kind: "holding" | "headline"; id: string } | null;

/** The page is in the address, so that Back works and each page has a link of its own. */
const onHash = (changed: () => void) => {
  addEventListener("hashchange", changed);
  return () => removeEventListener("hashchange", changed);
};
const pageNow = (): PageName => location.hash === "#news" ? "news" : "ask";

export function Desk() {
  const page = useSyncExternalStore(onHash, pageNow, () => "ask" as const);
  const { runs, begin, replay, latest } = useRuns();
  const desk = useDesk(begin);
  const agent = useAsk({ begin, replay });
  const { portfolio, news, ended, trouble, refusal, busy } = desk;
  const [selectedId, setSelectedId] = useState("");
  const [filter, setFilter] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [open, setOpen] = useState<Open>(null);
  const [record, setRecord] = useState<{ key: number; step: number | null } | null>(null); // the run open in full
  const [newsFor, setNewsFor] = useState<string | null>(null); // the holding the news is filtered to

  // Closing what covers the news leaves the focus nowhere, so it goes back where it came from. The
  // target is hidden until the next render, hence the ref.
  const focusNext = useRef<(() => HTMLElement | null) | null>(null);
  useEffect(() => {
    focusNext.current?.()?.focus();
    focusNext.current = null;
  });

  // What was open over one page has nothing to do with the other.
  const [was, setWas] = useState(page);
  if (was !== page) {
    setWas(page);
    setOpen(null);
  }

  if (!portfolio) {
    return trouble ? <NoServer trouble={trouble} retry={desk.load} />
      : <main className="alone"><h1>Live portfolio</h1><p>Asking the local server for the portfolio.</p></main>;
  }

  // An edit can empty the class being shown, and a removed holding can be the selected one.
  const shown = portfolio.classes.some((c) => c.asset_class === filter) ? filter : null;
  const rows = shown ? portfolio.rows.filter((r) => r.asset_class === shown) : portfolio.rows;
  const selected = rows.find((r) => r.id === selectedId) ?? rows[0];

  const story = open?.kind === "headline" ? news?.items.find((i) => i.id === open.id) : undefined;
  const card = open?.kind === "holding" && open.id === selected.id ? selected : null;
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
  function askWhy(item: Item) {
    location.hash = "ask";
    void agent.ask(whyRanked(item));
    focusNext.current = () => document.getElementById(QUESTION);
  }
  function escape(target: EventTarget) {
    // In a text box, Esc belongs to the box.
    if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) return;
    if (open) close();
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

  const last = latest(page === "ask"), full = record && runs[record.key];
  const outcome = last ? agent.outcomes[last.key] : undefined;

  return (
    <div className="desk">
      <TopStrip portfolio={portfolio} runs={runs} filter={shown} setFilter={setFilter} busy={busy}
        refresh={desk.refresh} reset={() => { setEditing(null); setOpen(null); void desk.reset(); }} />

      <nav className="pages" aria-label="Pages">
        <a href="#ask" aria-current={page === "ask" ? "page" : undefined}>Ask the portfolio</a>
        <a href="#news" aria-current={page === "news" ? "page" : undefined}>News ranker{news ? <small>{newsBadge(news)}</small> : null}</a>
      </nav>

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

      {/* The portfolio on the left of both pages, the page itself on the right. A page that is not shown
          stays in place, so it keeps its answers, its scroll position and what is half typed. */}
      <main className="work" onKeyDown={(e) => { if (e.key === "Escape") escape(e.target); }}>
        <Holdings portfolio={portfolio} before={desk.before} rows={rows} filter={shown} clearFilter={() => setFilter(null)}
          selected={selected} current={editing ?? card?.id ?? null} select={select} move={move}
          effects={story ? new Map(story.effects.map((e) => [e.id, e.change])) : null} editing={editing} edit={edit} stopEditing={stopEditing}
          setWeight={setWeight} undo={desk.undo} refusal={refusal} busy={busy !== null} />
        <div className="side">
          <Agent agent={agent} runs={runs} version={portfolio.version} newsAsOf={news?.as_of} items={news?.items ?? []} edited={desk.before !== null}
            shown={page === "ask"} covered={!!card} open={(key, step) => setRecord({ key, step })} />
          {news ? (
            <NewsList hidden={page !== "news"} ask={askWhy} asking={agent.busy} news={news} only={only} clearOnly={() => setNewsFor(null)} covered={!!(story || card)}
              busy={busy} refresh={desk.refreshNews}
              open={(id) => { stopEditing(); setOpen({ kind: "headline", id }); }} />
          ) : page === "news" ? <p className="none">The server has no headlines to rank.</p> : null}
          {news && story ? <NewsWhy key={story.id} item={story} news={news} close={close} /> : null}
          {card ? (
            <ValuationCard key={card.id} holding={card} edit={() => edit(card.id)} busy={busy !== null}
              remove={() => { setEditing(null); void setWeight(card.id, 0); }}
              close={close} back={page === "ask" ? "Questions" : "All news"}
              news={news && {
                count: affecting(news.items, card.id).length,
                show: () => { location.hash = "news"; setNewsFor(card.id); setOpen(null); focusNext.current = () => document.getElementById(NEWS_FILTER); },
              }} />
          ) : null}
        </div>
      </main>
      <Strip page={page} run={last?.run} outcome={outcome} open={(step) => { if (last) setRecord({ key: last.key, step }); }} />
      {full ? <Record run={seen(full)} question={!!full.question} step={record.step} closed={() => setRecord(null)} /> : null}

      <footer className="foot">
        <span>A model portfolio, invented for this project. It represents no real investor.</span>
        <span>Market data snapshot <code>{portfolio.snapshot}</code></span>
      </footer>

      {/* Read out to screen readers when an action ends; sighted readers see it in the panels. */}
      <p className="sr" role="status">
        {!ended ? "" : reasonOf(ended) ? `Nothing was changed: ${reasonOf(ended)}` : ended.summary}
      </p>
    </div>
  );
}
