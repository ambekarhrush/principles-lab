import { describe, expect, it } from "vitest";
import { affecting, age, alsoIn, countsWords, fine, movement, moveSize, offsets, shortAge, shortDollars, shortShare, sides, strongestFirst, reasonMoved, quoted, webLink, type Item, type Move } from "./news";

const item = (over: Partial<Item>): Item => ({ id: "a", rank: 1, previous_rank: null, effects: [], ...over }) as Item;

describe("movement", () => {
  it("counts places towards number 1 as up, in marks and in words", () => {
    expect(movement({ rank: 2, previous_rank: 5 })).toEqual({ mark: "▲3", words: "up 3 places, was number 5" });
    expect(movement({ rank: 4, previous_rank: 3 })).toEqual({ mark: "▼1", words: "down 1 place, was number 3" });
  });
  it("says nothing when it stayed or there is nothing to compare", () => {
    expect(movement({ rank: 2, previous_rank: 2 })).toBeNull();
    expect(movement({ rank: 2, previous_rank: null })).toBeNull();
  });
});

describe("gains and losses", () => {
  it("shows both sides once the smaller is a quarter of the larger", () => {
    expect(offsets({ gains: 95_000, losses: -310_000 })).toBe(true);
    expect(offsets({ gains: 310_000, losses: -95_000 })).toBe(true);
    expect(offsets({ gains: 10_000, losses: -310_000 })).toBe(false);
    expect(offsets({ gains: 0, losses: 0 })).toBe(false);
  });
  it("names the larger side first", () => {
    expect(sides({ gains: 95_000, losses: -310_000 })).toBe("Losses −$310k, gains +$95k");
    expect(sides({ gains: 95_000, losses: -31_000 })).toBe("Gains +$95k, losses −$31k");
  });
});

describe("webLink", () => {
  it("accepts an ordinary web address and names the site it leads to", () => {
    expect(webLink("https://www.example.com/a?b=1")).toEqual({ href: "https://www.example.com/a?b=1", site: "example.com" });
    expect(webLink("http://news.example.org")?.site).toBe("news.example.org");
  });
  it("refuses everything else", () => {
    for (const bad of [null, undefined, "", "example.com/a", "/a", "//example.com", "javascript:alert(1)", " JavaScript:alert(1)",
      "java\nscript:alert(1)", "data:text/html,<b>x</b>", "file:///etc/hosts", "ftp://example.com", "https://bank.example@evil.example/", "https://:secret@example.com/"]) {
      expect(webLink(bad)).toBeNull();
    }
  });
  it("shows look-alike letters for what they are", () => {
    expect(webLink("https://ex\u0430mple.com/")?.site).toMatch(/^xn--/); // a Cyrillic a
  });
});

describe("quoted", () => {
  it("splits the headline around the first place the words occur", () => {
    expect(quoted("Oil jumps as oil jumps", "jumps")).toEqual(["Oil ", "jumps", " as oil jumps"]);
    expect(quoted("a.*b", ".*")).toEqual(["a", ".*", "b"]); // words, not a pattern
  });
  it("is null when they do not occur word for word", () => {
    expect(quoted("Oil jumps", "oil jumps")).toBeNull();
    expect(quoted("Oil jumps", "")).toBeNull();
  });
});

describe("counts", () => {
  const counts = { read: 212, listed: 30, no_effect: 148, set_aside: 0 };
  it("says in words what was read, listed and shown", () => {
    expect(countsWords(counts)).toBe("212 stories read, 64 could move a market, 30 shown");
    expect(countsWords({ ...counts, read: 1212, no_effect: 1145, set_aside: 3 }))
      .toBe("1,212 stories read, 64 could move a market, 30 shown, 3 set aside");
    expect(countsWords({ ...counts, set_aside: 1 })).toMatch(/, 1 set aside$/);
    expect(countsWords({ read: 1, listed: 0, no_effect: 1, set_aside: 0 })).toBe("1 story read, 0 could move a market, 0 shown");
  });
  it("mentions other sources only if there are any", () => {
    expect([undefined, 0, 1, 5].map(alsoIn)).toEqual([null, null, "+1 source", "+5 sources"]);
  });
});

describe("affecting", () => {
  const rows = [item({ id: "a", effects: [{ id: "gold", name: "Gold", change: 1, share: 0 }] }), item({ id: "b", rank: 2 })];
  it("keeps only the headlines that affect the holding", () => {
    expect(affecting(rows, "gold").map((i) => i.id)).toEqual(["a"]);
    expect(affecting(rows, "office")).toEqual([]);
    expect(affecting(rows, null)).toBe(rows);
  });
});

describe("figures", () => {
  it("shortens dollars, without a sign on nothing or a jump at the unit", () => {
    expect([-310_400, 1_240_000, 2_340, -420, 0, -0.2].map(shortDollars)).toEqual(["−$310k", "+$1.24m", "+$2.3k", "−$420", "$0", "$0"]);
    expect([999.6, 9_960, 999_600].map(shortDollars)).toEqual(["+$1.0k", "+$10k", "+$1.00m"]);
  });
  it("never shows a small share as nothing", () => {
    expect(shortShare(-0.0031)).toBe("−0.31%");
    expect(shortShare(-0.00002)).toBe("under 0.01%");
    expect(shortShare(0)).toBe("0.00%");
    expect(fine(0.00197)).toBe("0.197%");
  });
  it("writes a move in its own unit", () => {
    expect(moveSize({ size: 0.0016, unit: "points" })).toBe("+0.16 points");
    expect(moveSize({ size: -0.016, unit: "percent" })).toBe("−1.6%");
    expect(moveSize({ size: 0.0004, unit: "percent" })).toBe("+0.04%");
  });
  it("says what the amounts are, and joins a minus sign to its amount", () => {
    const because = { name: "Gold", before: 0, after: 0 };
    expect(reasonMoved({ ...because, id: "gold", text: "Gold: −$48k → $0" })).toBe("Effect on Gold: −\u2060$48k → $0");
    expect(reasonMoved({ ...because, id: null, text: "Others moved" })).toBe("Others moved");
  });
  it("lists direct moves, then the strongest links", () => {
    const move = (input: string, t: number | null) => ({ input, t, kind: t === null ? "direct" : "measured" }) as Move;
    expect(strongestFirst([move("a", 2.1), move("b", null), move("c", -9), move("d", null)]).map((m) => m.input).join("")).toBe("bdca");
  });
  it("keeps an assumed move beside the direct one, above any measured link", () => {
    const moves = [{ input: "a", kind: "direct", t: null }, { input: "b", kind: "assumed", t: null }, { input: "c", kind: "measured", t: 30 }] as Move[];
    expect(strongestFirst([moves[2], moves[0], moves[1]]).map((m) => m.input).join("")).toBe("abc");
  });
  it("writes an age in one unit", () => {
    expect([0.4, 1, 8.2, 30, 50].map(age)).toEqual(["24 min", "1 hour", "8 hours", "30 hours", "2 days"]);
    expect([0.4, 1, 8.2, 50].map(shortAge)).toEqual(["24 min", "1h", "8h", "2d"]);
  });
});
