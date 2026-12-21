// The pages format numbers exactly as the export writes titles (plab/export.py), so a figure
// in a chart reads the same as the figure in its title.
import { describe, expect, it } from "vitest";
import { bp, cost, label, money, plural, pct, points, ratio, signedPct, signedPoints } from "./format";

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
});
