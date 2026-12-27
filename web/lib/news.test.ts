import { describe, expect, it } from "vitest";
import { affecting, age, fine, movement, moveSize, offsets, shortAge, shortDollars, shortShare, sides, strongestFirst, reasonMoved, type Item, type Move } from "./news";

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
