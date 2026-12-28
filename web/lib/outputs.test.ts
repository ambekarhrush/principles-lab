import { describe, expect, it } from "vitest";
import { toolOutput } from "./outputs";

describe("toolOutput", () => {
  it("lays out figures as facts and rows as tables, without changing a value", () => {
    const text = JSON.stringify({
      tool: "get_holdings", as_of: "2000-01-03", inputs: {},
      data: { total: 1000, adds_up: true, rows: [{ name: "Gold", weight: 0.0596042 }, { name: "Cash", terms: null }], by_class: { Metals: 0.06 } },
    });
    expect(toolOutput(text)).toEqual([
      { title: "", facts: [["Total", "1000"]], columns: [], rows: [] },
      { title: "Rows", facts: [], columns: ["Name", "Weight", "Terms"], rows: [["Gold", "0.0596042", ""], ["Cash", "", "none"]] },
      { title: "By class", facts: [["Metals", "0.06"]], columns: [], rows: [] },
      { title: "How to read it", facts: [["Adds up", "true"]], columns: [], rows: [] },
      { title: "About this result", facts: [["Tool", "get_holdings"], ["As of", "2000-01-03"]], columns: [], rows: [] },
    ]);
  });
  it("puts an error first", () => {
    expect(toolOutput('{"tool":"get_valuation","error":"no holding is called <b>Gld</b>"}')![0].facts)
      .toEqual([["Error", "no holding is called <b>Gld</b>"]]);
  });
  it("keeps what is inside a row, and joins plain lists", () => {
    const parts = toolOutput('{"data":{"steps":["a","b"],"rows":[{"name":"x","moves":[{"size":1}],"tags":["p","q"]}]}}')!;
    expect(parts[0].facts).toEqual([["Steps", "a; b"]]);
    expect(parts[1].rows).toEqual([["x", '[{"size":1}]', "p; q"]]);
  });
  it("is null for what is not a JSON object, and survives absurd nesting", () => {
    for (const text of ["", "sorry", "[1]", "null", "3", '{"a":']) expect(toolOutput(text)).toBeNull();
    expect(toolOutput('{"a":'.repeat(3000) + "1" + "}".repeat(3000))!.length).toBeLessThan(10);
    expect(toolOutput('{"__proto__": 1, "data": {"constructor": 2}}')).not.toBeNull();
  });
});
