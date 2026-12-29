// Number formatting for every page. The rules match plab/export.py, which writes the titles.
const MINUS = "\u2212";
const DASH = "–";

type Num = number | null | undefined;
const missing = (x: Num): x is null | undefined =>
  x === null || x === undefined || Number.isNaN(x);

function signed(text: string, x: number, plus: boolean): string {
  if (/^[0.]*$/.test(text.replace(/[^\d.]/g, ""))) return text; // never "−0.0%"
  if (x < 0) return MINUS + text;
  return plus && x > 0 ? "+" + text : text;
}

/** 0.0446 -> "4.5%" */
export const pct = (x: Num, digits = 1) =>
  missing(x) ? DASH : signed(`${Math.abs(x * 100).toFixed(digits)}%`, x, false);

/** 0.068 -> "+6.8%" */
export const signedPct = (x: Num, digits = 1) =>
  missing(x) ? DASH : signed(`${Math.abs(x * 100).toFixed(digits)}%`, x, true);

/** A difference in percentage points, unsigned: -0.0411 -> "4.11" */
export const points = (x: Num, digits = 2) =>
  missing(x) ? DASH : Math.abs(x * 100).toFixed(digits);

/** 0.034 -> "+3.40" */
export const signedPoints = (x: Num, digits = 2) =>
  missing(x) ? DASH : signed(Math.abs(x * 100).toFixed(digits), x, true);

/** A share of NAV in basis points: 0.00184665 -> "18.5bp" */
export const bp = (x: Num, digits = 1) =>
  missing(x) ? DASH : signed(`${Math.abs(x * 1e4).toFixed(digits)}bp`, x, false);

/** 1.78398 -> "1.78x" */
export const ratio = (x: Num, digits = 2) => (missing(x) ? DASH : `${x.toFixed(digits)}x`);

/** 2.28 -> "$2.28" */
export const money = (x: Num) => (missing(x) ? DASH : `$${x.toFixed(2)}`);

/** Model spend: under a cent keeps four decimals, so $0.0024 is not shown as $0.00. */
export const cost = (x: Num) => (missing(x) ? DASH : x > 0 && x < 0.01 ? `$${x.toFixed(4)}` : money(x));

/** 1, "brief" -> "1 brief"; 2 -> "2 briefs". */
export const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;

/** 0.333 -> "0.33" */
export const num = (x: Num, digits = 2) =>
  missing(x) ? DASH : signed(Math.abs(x).toFixed(digits), x, false);

/** "rising_growth" -> "Rising growth" */
export const label = (key: string) => {
  const s = key.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
};

// --- the live dashboard -------------------------------------------------------------------------

const grouped = (x: number, least = 0, most = least) =>
  Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: least, maximumFractionDigits: most });

/** Whole dollars: 6047301.3 -> "$6,047,301" */
export const dollars = (x: Num) => (missing(x) ? DASH : signed(`$${grouped(x)}`, x, false));

/** A change in whole dollars: 47301.3 -> "+$47,301" */
export const signedDollars = (x: Num) => (missing(x) ? DASH : signed(`$${grouped(x)}`, x, true));

/** A count with separators: 152340 -> "152,340" */
export const count = (x: Num) => (missing(x) ? DASH : grouped(x));

/**
 * What requests to a model cost, down to a hundredth of a cent: 0.0021 -> "$0.0021". A smaller
 * amount says so, because "$0.0000" would claim it was free.
 */
export function smallCost(x: Num): string {
  if (missing(x)) return DASH;
  if (x === 0) return "$0";
  return x < 0.00005 ? "<$0.0001" : `$${x.toFixed(x < 0.1 ? 4 : 2)}`;
}

/** A measured time in milliseconds, never rounded down to nothing: 0.0278 -> "0.03 ms" */
export function duration(ms: Num): string {
  if (missing(ms)) return DASH;
  if (ms < 0.01) return "under 0.01 ms";
  if (ms < 10) return `${ms.toFixed(2)} ms`;
  return ms < 1000 ? `${ms.toFixed(0)} ms` : `${(ms / 1000).toFixed(2)} s`;
}

/** A moment on the server's clock: "2026-12-29T10:05:00+00:00" -> "29 December 2026, 10:05 UTC" */
export function moment(iso: string): string {
  const at = new Date(iso);
  const day = at.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  return `${day}, ${at.toISOString().slice(11, 16)} UTC`;
}

/** One input to a valuation, written by its unit: 0.0502, "percent" -> "5.02%" */
export function inputValue(x: Num, unit: string): string {
  if (missing(x)) return DASH;
  if (unit === "money") return signed(`$${grouped(x, Number.isInteger(x) ? 0 : 2)}`, x, false);
  if (unit === "percent") return signed(`${grouped(x * 100, 0, 2)}%`, x, false);
  return signed(grouped(x, 0, 2) + (unit === "multiple" ? "×" : ""), x, false);
}
