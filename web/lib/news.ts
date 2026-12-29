// The ranked news as the server sends it (P14, P15), and the pure functions that put it in words.
// No portfolio maths here: effects, scores and ranks are the server's.
import { count, pct, plural, signedPct } from "./format";

export interface Move {
  input: string;
  name: string;
  size: number;
  unit: "percent" | "points";
  kind: "direct" | "assumed" | "measured";
  t: number | null;
  weeks: number | null;
}

export interface Effect { id: string; name: string; change: number; share: number }

export interface Item {
  id: string;
  rank: number;
  previous_rank: number | null;
  headline: string;
  source: string;
  /** The article. Outside text: only ever used through webLink. */
  url?: string | null;
  /** How many other sources carried the same story. */
  also?: number;
  /** For a real headline, when GDELT first saw it, which is not when it was published. */
  published: string;
  age_hours: number;
  invented: boolean;
  drivers: { driver: string; name: string; direction: "up" | "down"; text: string }[];
  severity: 0 | 1 | 2 | 3;
  severity_text: string;
  quote: string;
  reason: string;
  read_by: string;
  net: number;
  net_share: number;
  gains: number;
  losses: number;
  freshness: number;
  score: number;
  moves: Move[];
  effects: Effect[];
  because: { id: string | null; name: string | null; before: number; after: number; text: string } | null;
}

/** Stories read by the model. `listed` is how many are shown, `set_aside` how many could not be used. */
export interface Counts { read: number; listed: number; no_effect: number; set_aside: number }

export interface News {
  source: "sample" | "live";
  label: string;
  note: string;
  as_of: string;
  half_life_hours: number;
  counts?: Counts | null;
  credit?: { text: string; url: string } | null;
  items: Item[];
}

/**
 * A link that came with outside text, if it is an ordinary web address, and the site it leads to.
 * Null for anything else, such as "javascript:" or an address with a name and password in it. The
 * site is read from the address itself, so it cannot claim to be another one.
 */
export function webLink(url: string | null | undefined): { href: string; site: string } | null {
  if (!url || !URL.canParse(url)) return null;
  const { protocol, username, password, hostname, href } = new URL(url);
  if (!["http:", "https:"].includes(protocol) || username || password) return null;
  return { href, site: hostname.replace(/^www\./, "") };
}

/** "29 headlines moved" after a change, else how many are listed: what the way to the news page says. */
export function newsBadge({ items, counts }: Pick<News, "items" | "counts">): string {
  const moved = items.filter(movement).length;
  if (moved) return `${plural(moved, "headline")} moved`;
  const all = counts ? counts.read - counts.no_effect - counts.set_aside : items.length;
  return all > items.length ? `top ${items.length} of ${count(all)}` : plural(items.length, "headline");
}

/**
 * Cut a text wherever it repeats a listed headline word for word, so that part can lead to its
 * article. The link comes from the list, through webLink, and never from the text itself (P16).
 */
export function withArticles(text: string, items: Pick<Item, "headline" | "url">[]): { text: string; href?: string }[] {
  const known = items.flatMap((i) => webLink(i.url) ? [{ headline: i.headline, href: webLink(i.url)!.href }] : [])
    .sort((a, b) => b.headline.length - a.headline.length); // the longer of two that begin alike
  const out: { text: string; href?: string }[] = [];
  let rest = text;
  while (rest) {
    const next = known.map((k) => ({ ...k, at: rest.indexOf(k.headline) })).filter((k) => k.at >= 0).sort((a, b) => a.at - b.at)[0];
    if (!next) break;
    if (next.at) out.push({ text: rest.slice(0, next.at) });
    out.push({ text: next.headline, href: next.href });
    rest = rest.slice(next.at + next.headline.length);
  }
  return rest || !out.length ? [...out, { text: rest }] : out;
}

/** Split a headline around the words quoted from it. Null if they are not in it word for word. */
export function quoted(headline: string, quote: string): [before: string, quote: string, after: string] | null {
  const at = quote ? headline.indexOf(quote) : -1;
  return at < 0 ? null : [headline.slice(0, at), quote, headline.slice(at + quote.length)];
}

/** "212 stories read, 64 could move a market, 30 shown" */
export function countsWords({ read, listed, no_effect, set_aside }: Counts): string {
  return [
    `${count(read)} ${read === 1 ? "story" : "stories"} read`,
    `${count(read - no_effect - set_aside)} could move a market`,
    `${count(listed)} shown`,
    ...(set_aside ? [`${count(set_aside)} set aside`] : []),
  ].join(", ");
}

/** "+5 sources": how many others carried the same story. Null if none did. */
export const alsoIn = (also: number | undefined): string | null => also ? `+${plural(also, "source")}` : null;

/** How far a headline moved in the last action: a mark to see and words to hear. Null if it stayed. */
export function movement(item: Pick<Item, "rank" | "previous_rank">): { mark: string; words: string } | null {
  if (item.previous_rank === null || item.previous_rank === item.rank) return null;
  const places = Math.abs(item.previous_rank - item.rank);
  const up = item.rank < item.previous_rank; // number 1 is the top
  return {
    mark: `${up ? "▲" : "▼"}${places}`,
    words: `${up ? "up" : "down"} ${places} ${places === 1 ? "place" : "places"}, was number ${item.previous_rank}`,
  };
}

/**
 * Do gains and losses offset enough that the net alone would hide something? From a quarter of the
 * larger side up, both are shown. This only decides what to show; the figures are the server's.
 */
export function offsets({ gains, losses }: Pick<Item, "gains" | "losses">): boolean {
  const [small, large] = [gains, Math.abs(losses)].sort((a, b) => a - b);
  return small > 0 && small >= large / 4;
}

/** "Losses −$310k, gains +$95k": the larger side first. */
export function sides({ gains, losses }: Pick<Item, "gains" | "losses">): string {
  const lost = `losses ${shortDollars(losses)}`, won = `gains ${shortDollars(gains)}`;
  const text = Math.abs(losses) >= gains ? `${lost}, ${won}` : `${won}, ${lost}`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * Why the rank changed, in the server's words. Those are "Gold: −$341k → −$8k" when one holding is
 * the reason, so the page says what the amounts are. An invisible joiner keeps each minus sign on
 * the same line as its amount.
 */
export const reasonMoved = ({ id, text }: NonNullable<Item["because"]>): string =>
  ((id ? "Effect on " : "") + text).replaceAll("−$", "−\u2060$");

/** Direct and assumed moves first, then the measured ones from the strongest link (the largest t) down. */
export const strongestFirst = (moves: Move[]): Move[] => {
  const strength = (m: Move) => m.kind !== "measured" ? Infinity : Math.abs(m.t ?? 0);
  return [...moves].sort((a, b) => strength(a) === strength(b) ? 0 : strength(b) - strength(a));
};

export const effectOn = (item: Item, holding: string): Effect | undefined => item.effects.find((e) => e.id === holding);

/** The headlines that affect one holding, still in the portfolio's order and with its rank numbers. */
export const affecting = (items: Item[], holding: string | null): Item[] =>
  holding === null ? items : items.filter((i) => effectOn(i, holding));

/** A signed amount short enough to scan: -310400 -> "−$310k", 1240000 -> "+$1.24m". */
export function shortDollars(x: number): string {
  const size = Math.abs(x);
  if (size < 0.5) return "$0";
  const text = size < 999.5 ? size.toFixed(0) : size < 999_500 ? `${(size / 1e3).toFixed(size < 9_950 ? 1 : 0)}k` : `${(size / 1e6).toFixed(2)}m`;
  return `${x < 0 ? "−" : "+"}$${text}`;
}

/** A signed share of the portfolio; one too small for two decimals says so instead of "0.00%". */
export const shortShare = (x: number): string =>
  x !== 0 && Math.abs(x) < 0.00005 ? "under 0.01%" : signedPct(x, 2);

/** A yield moves in points and a price in percent: 0.0016 -> "+0.16 points", -0.012 -> "−1.2%". */
export const moveSize = ({ size, unit }: Pick<Move, "size" | "unit">): string =>
  unit === "points" ? signedPct(size, 2).replace("%", " points") : signedPct(size, Math.abs(size) < 0.001 ? 2 : 1);

/** Three decimals, so that net effect × freshness visibly gives the score. */
export const fine = (x: number): string => pct(x, 3);

/** The same age for the narrow list: "8 hours" -> "8h". */
export const shortAge = (hours: number): string => age(hours).replace(/ (hour|day)s?/, (_, unit: string) => unit[0]);

/** 0.4 -> "24 min", 8.2 -> "8 hours", 50 -> "2 days" */
export function age(hours: number): string {
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
  const [n, unit] = hours < 47.5 ? [Math.round(hours), "hour"] : [Math.round(hours / 24), "day"];
  return `${n} ${unit}${n === 1 ? "" : "s"}`;
}
