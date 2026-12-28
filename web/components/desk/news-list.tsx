"use client";
// The news, in the server's order: the headline whose likely effect on this portfolio is largest
// comes first. Headlines are outside text, so they are only ever rendered as text (P16).
import type { Holding } from "@/lib/desk";
import { affecting, alsoIn, countsWords, effectOn, movement, offsets, shortAge, shortDollars, shortShare, sides, reasonMoved, webLink, type Item, type News } from "@/lib/news";
import { Change, InventedNews } from "./parts";
import { NEWS } from "./use-desk";
import { useReorder } from "./use-reorder";

export const headlineButton = (id: string) => document.getElementById(`headline-${id}`);
export const NEWS_FILTER = "news-filter";

interface Props {
  news: News;
  /** Show only what affects this holding. */
  only: Holding | null;
  clearOnly: () => void;
  open: (id: string) => void;
  /** Something is open on top. The list keeps its place and scroll, but cannot be seen or reached. */
  covered: boolean;
  /** Where the running action was started, or null. */
  busy: string | null;
  refresh: () => void;
}

export function NewsList({ news, only, clearOnly, open, covered, busy, refresh }: Props) {
  const list = useReorder(news);
  const items = affecting(news.items, only?.id ?? null);

  return (
    <section className="news" aria-labelledby="news" data-covered={covered || undefined}>
      <header>
        <h2><span id="news">News</span><small>Biggest effect on this portfolio first</small></h2>
        {/* aria-disabled, as in the top strip: a disabled button would drop the keyboard focus. */}
        <button className="btn small" aria-disabled={busy !== null} onClick={refresh}>
          {busy === NEWS ? "Reading news" : "Refresh news"}
        </button>
        {only ? (
          <button id={NEWS_FILTER} className="chip" onClick={clearOnly}>
            Only what affects {only.name} <span aria-hidden="true">✕</span><span className="sr">, show all headlines</span>
          </button>
        ) : null}
      </header>
      <About news={news} />
      <ol ref={list} className="stories">
        {items.map((item) => <Story key={item.id} item={item} only={only} open={() => open(item.id)} />)}
      </ol>
      {items.length ? null : <p className="none">{only ? "No headline here affects it." : "There are no headlines."}</p>}
    </section>
  );
}

/** Where the headlines come from: a warning on invented ones, a quiet line on real ones. */
function About({ news }: { news: News }) {
  if (news.source !== "live") return <p className="label"><b>{news.label}.</b> {news.note}</p>;
  const credit = webLink(news.credit?.url);
  return (
    <p className="origins">
      <b>{news.label}.</b> {news.note}{" "}
      {news.counts ? <span>{countsWords(news.counts)}. </span> : null}
      {news.credit ? "Source: " : null}
      {credit ? <a href={credit.href} target="_blank" rel="noopener noreferrer nofollow">{news.credit!.text}<span className="sr"> (opens in a new tab)</span></a>
        : news.credit?.text}
    </p>
  );
}

function Story({ item, only, open }: { item: Item; only: Holding | null; open: () => void }) {
  const moved = movement(item);
  const here = only && effectOn(item, only.id);
  return (
    <li data-id={item.id}>
      <p className="rank">
        <span className="sr">Number </span><b>{item.rank}</b>
        {moved ? <span className="moved"><span aria-hidden="true">{moved.mark}</span><span className="sr">, {moved.words}</span></span> : null}
      </p>
      <div className="what">
        {/* In the stylesheet this button is stretched over the whole row, so all of it can be clicked. */}
        <button id={`headline-${item.id}`} onClick={open}>{item.headline}</button>
        <p className="about">
          {item.drivers.map((d) => <span key={d.text}>{d.text}</span>)}
          {item.invented ? null : <span>{item.source}</span>}
          <span>{item.invented ? "" : "seen "}{shortAge(item.age_hours)} ago</span>
          {alsoIn(item.also) ? <span>{alsoIn(item.also)}</span> : null}
          {item.invented ? <InventedNews /> : null}
        </p>
        {offsets(item) ? <p className="sides">{sides(item)}</p> : null}
        {here ? <p className="sides">{shortDollars(here.change)} on {here.name}</p> : null}
        {moved && item.because ? <p className="because">{reasonMoved(item.because)}</p> : null}
      </div>
      <p className="net">
        <span className="sr">Net effect </span>
        <Change by={item.net}>{shortDollars(item.net)}</Change>
        <small>{shortShare(item.net_share)}</small>
      </p>
    </li>
  );
}
