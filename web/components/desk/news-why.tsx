"use client";
// Why a headline has its rank, in the order the server worked it out:
// its words, what they move, what that does to the holdings, and the score.
import { useEffect, useRef, useState } from "react";
import { num, signedDollars } from "@/lib/format";
import { age, alsoIn, fine, movement, moveSize, offsets, shortDollars, shortShare, quoted, sides, reasonMoved, strongestFirst, webLink, type Item, type News } from "@/lib/news";
import { Change, InventedNews } from "./parts";

const KIND = { direct: "Direct", assumed: "Assumed", measured: "Measured" };

export function NewsWhy({ item, news, close }: { item: Item; news: News; close: () => void }) {
  // The headline that was clicked is now covered, so the keyboard focus moves here with the reader.
  const back = useRef<HTMLButtonElement>(null);
  useEffect(() => back.current?.focus(), []);
  const moved = movement(item);
  const link = webLink(item.url);
  const words = quoted(item.headline, item.quote);
  const moves = strongestFirst(item.moves);
  const measured = moves.filter((m) => m.kind === "measured");

  return (
    <section className="card why-rank" aria-labelledby="why">
      <header>
        <button ref={back} className="back" onClick={close}><span aria-hidden="true">←</span> All news</button>
        <h2 id="why">Why this is number {item.rank}</h2>
        <p className="told">{item.headline}</p>
        {item.invented ? <p className="quiet">{item.source}, {age(item.age_hours)} ago <InventedNews /></p> : (
          <p className="quiet from">
            {item.source}, first seen by GDELT {age(item.age_hours)} ago{alsoIn(item.also) ? `, ${alsoIn(item.also)}` : ""}.{" "}
            {link ? <a href={link.href} target="_blank" rel="noopener noreferrer nofollow">Article on {link.site} <span aria-hidden="true">↗</span><span className="sr"> (opens in a new tab)</span></a>
              : item.url ? "Its link is not an ordinary web address, so it is left out." : null}
          </p>
        )}
        <p className="worth"><span><b><Change by={item.net}>{shortDollars(item.net)}</Change></b> {shortShare(item.net_share)} of the portfolio</span></p>
        {offsets(item) ? <p>{sides(item)}</p> : null}
        {moved ? <p className="because">Was number {item.previous_rank}. {item.because ? reasonMoved(item.because) : ""}</p> : null}
      </header>

      <div className="body" role="region" aria-label="How the rank was worked out" tabIndex={0}>
        <h3><i>1</i>What it says<small>{item.invented ? item.read_by : `Read by ${item.read_by}`}</small></h3>
        {words ? <blockquote>{words[0]}<mark>{words[1]}</mark>{words[2]}</blockquote>
          : item.quote ? <blockquote>“{item.quote}”</blockquote> : null}
        <p className="soft">{item.reason}</p>

        <h3><i>2</i>What that moves</h3>
        {item.drivers.length ? (
          <p className="soft">{item.drivers.map((d) => <b key={d.text}>{d.text}. </b>)}Sized as {item.severity_text}.</p>
        ) : null}
        <Short rows={moves} none="Nothing in the markets we follow." render={(m) => (
          <li key={m.input}><span>{m.name}</span><span className={`origin ${m.kind}`}>{KIND[m.kind]}</span><b>{moveSize(m)}</b></li>
        )} />
        {measured.length ? <p className="quiet">Measured: how it has usually moved at the same time in past weeks.</p> : null}

        <h3><i>3</i>What that does to the holdings</h3>
        <Short rows={item.effects} none="No holding is affected." render={(e) => (
          <li key={e.id}><span>{e.name}</span><Change by={e.change}>{signedDollars(e.change)}</Change></li>
        )} />
        {item.effects.length ? (
          <ol className="working">
            <li><span>All losses</span><b>{signedDollars(item.losses)}</b></li>
            <li><span>All gains</span><b>{signedDollars(item.gains)}</b></li>
            <li className="answer"><span>Net effect</span><b>{signedDollars(item.net)}</b></li>
          </ol>
        ) : null}

        <h3><i>4</i>Its place in the list</h3>
        <ol className="working">
          <li><span>Size of the net effect, as a share of the portfolio</span><b>{fine(Math.abs(item.net_share))}</b></li>
          <li><span>Freshness: {age(item.age_hours)} old, and it halves every {news.half_life_hours} hours</span><b>× {item.freshness.toFixed(2)}</b></li>
          <li className="answer"><span>Score, highest first</span><b>{fine(item.score)}</b></li>
        </ol>
        <p className="quiet">Not a forecast. It is what a move of this size has usually meant for these holdings.</p>

        {measured.length ? (
          <details>
            <summary>How strong the measured links are</summary>
            <p className="quiet">A link is used only when its t-statistic is 2 or more.</p>
            <ul className="lines">
              {measured.map((m) => (
                <li key={m.input}><span>{m.name}</span><span>{m.weeks === null ? "" : `${m.weeks} weeks`}</span><b>{m.t === null ? "" : `t = ${num(m.t, 1)}`}</b></li>
              ))}
            </ul>
          </details>
        ) : null}
      </div>
    </section>
  );
}

const FIRST = 5;

/** The first few rows, which are the ones that matter most, and a button for the rest. */
function Short<T>({ rows, render, none }: { rows: T[]; render: (row: T) => React.ReactNode; none: string }) {
  const [all, setAll] = useState(false);
  if (!rows.length) return <p className="quiet">{none}</p>;
  return (
    <>
      <ul className="lines">{(all ? rows : rows.slice(0, FIRST)).map(render)}</ul>
      {rows.length > FIRST ? <button className="more" aria-expanded={all} onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length}`}</button> : null}
    </>
  );
}
