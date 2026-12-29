// The pages format numbers exactly as the export writes titles (plab/export.py), so a figure
// in a chart reads the same as the figure in its title.
import { describe, expect, it } from "vitest";
import {
  bp, cost, count, dollars, duration, inputValue, label, moment, money, plural, pct, points, ratio, signedDollars, signedPct,
  signedPoints, smallCost,
} from "./format";

describe("format", () => {
  it("writes percentages with a true minus sign", () => {
    expect(pct(0.04461)).toBe("4.5%");
    expect(pct(-0.30907)).toBe("−30.9%");
    expect(pct(0.0979, 2)).toBe("9.79%");
  });

  it("never writes minus zero", () => {
    expect(pct(-0.00001)).toBe("0.0%");
    expect(signedPoints(-0.00001)).toBe("0.00");
  });

  it("writes signed figures for changes", () => {
    expect(signedPct(0.068)).toBe("+6.8%");
    expect(signedPct(-0.072)).toBe("−7.2%");
    expect(signedPoints(0.034)).toBe("+3.40");
    expect(signedPoints(-0.0813)).toBe("−8.13");
  });

  it("writes points, basis points, ratios and money", () => {
    expect(points(-0.0411)).toBe("4.11");
    expect(bp(0.00184665)).toBe("18.5bp");
    expect(ratio(1.78398)).toBe("1.78x");
    expect(money(2.28)).toBe("$2.28");
  });

  it("shows a missing value as a dash, not zero", () => {
    expect(pct(null)).toBe("–");
    expect(pct(Number.NaN)).toBe("–");
  });

  it("turns keys into sentence-case labels", () => {
    expect(label("rising_growth")).toBe("Rising growth");
  });
  it("shows model spend under a cent and counts in words", () => {
    expect(cost(0.0024)).toBe("$0.0024");
    expect(cost(0.141)).toBe("$0.14");
    expect(cost(0)).toBe("$0.00");
    expect(plural(1, "brief")).toBe("1 brief");
    expect(plural(3, "brief")).toBe("3 briefs");
    expect(plural(2, "day with no brief", "days with no brief")).toBe("2 days with no brief");
  });

  it("never rounds the cost of a request down to nothing", () => {
    expect([0.0021, 0.00021, 0.0214, 0.141, 1.2].map(smallCost)).toEqual(["$0.0021", "$0.0002", "$0.0214", "$0.14", "$1.20"]);
    expect(smallCost(0.00002)).toBe("<$0.0001");
    expect(smallCost(0)).toBe("$0");
    expect(smallCost(null)).toBe("–");
    expect(count(152340)).toBe("152,340");
  });

  it("writes whole dollars with separators and a true minus sign", () => {
    expect(dollars(6047301.3452)).toBe("$6,047,301");
    expect(dollars(-3350602.17)).toBe("−$3,350,602");
    expect(dollars(null)).toBe("–");
    expect(signedDollars(362856.86)).toBe("+$362,857");
    expect(signedDollars(-28428.3)).toBe("−$28,428");
    expect(signedDollars(-0.2)).toBe("$0");
  });

  it("writes measured times without hiding a very short one", () => {
    expect(duration(0.0069)).toBe("under 0.01 ms");
    expect(duration(0.0279)).toBe("0.03 ms");
    expect(duration(8.976)).toBe("8.98 ms");
    expect(duration(412.4)).toBe("412 ms");
    expect(duration(2310)).toBe("2.31 s");
  });

  it("writes a valuation input by its unit", () => {
    expect(inputValue(512.34, "money")).toBe("$512.34");
    expect(inputValue(158100, "money")).toBe("$158,100");
    expect(inputValue(0.050199999999999995, "percent")).toBe("5.02%");
    expect(inputValue(-0.0031, "percent")).toBe("−0.31%");
    expect(inputValue(0.5, "percent")).toBe("50%");
    expect(inputValue(9, "multiple")).toBe("9×");
    expect(inputValue(7436.608, "number")).toBe("7,436.61");
  });
});

describe("moment", () => {
  it("is on the server's clock, wherever the reader is", () => {
    expect(moment("2026-12-29T23:05:59+00:00")).toBe("29 December 2026, 23:05 UTC");
    expect(moment("2026-12-30T01:05:00+02:00")).toBe("29 December 2026, 23:05 UTC");
  });
});
