import { describe, expect, it } from "vitest";
import { asksForTools, isRetry, laidOut, onlyHeadlines, replyName, totals, type Exchange } from "./exchanges";

const record = '{"severity": 2, "drivers": []}';
const exchange = (over: Partial<Exchange> = {}): Exchange =>
  ({ title: "Test headline", sent: 'Headline: "Test headline"', received: record, ok: true, note: "", ms: 1, tokens: 1500, cost: 0.0002, ...over });

describe("totals", () => {
  it("adds up requests, tokens and cost", () => {
    const sum = totals([exchange(), exchange({ ok: false, tokens: 500, cost: 0.0001 })]);
    expect(sum).toMatchObject({ accepted: 1, refused: 1, tokens: 2000 });
    expect(sum.cost).toBeCloseTo(0.0003);
    expect(totals([])).toEqual({ accepted: 0, refused: 0, tokens: 0, cost: 0 });
  });
});

describe("isRetry", () => {
  it("is a request for the same headline straight after a refused one", () => {
    const refused = exchange({ ok: false }), other = exchange({ title: "Another" });
    expect([0, 1, 2].map((at) => isRetry([refused, exchange(), other], at))).toEqual([false, true, false]);
    expect(isRetry([exchange(), exchange()], 1)).toBe(false);
  });
});

describe("laidOut", () => {
  it("puts each part of a record on its own line", () => {
    expect(laidOut('{"a": "x, y: {z}", "b": [{"c":"up"}], "d": []}')).toBe(
      '{\n  "a": "x, y: {z}",\n  "b": [\n    {\n      "c": "up"\n    }\n  ],\n  "d": []\n}');
  });
  it("changes nothing but the spacing: repeated fields, numbers and escapes stay", () => {
    const sent = '{"n":1.0,"n":2e3,"q":"a \\"b\\" \\u003c  c"}';
    expect(laidOut(sent)!.replace(/\n */g, "").replaceAll('": ', '":')).toBe(sent);
  });
  it("leaves alone what is not a JSON object", () => {
    for (const text of ["", "Sorry, no.", '"text"', "42", "null", '{"a": 1', "```json\n{}\n```"]) expect(laidOut(text)).toBeNull();
  });
  it("stays small when the nesting is absurd", () => {
    expect(laidOut("[".repeat(3000) + "1" + "]".repeat(3000))!.length).toBeLessThan(300_000);
  });
});

describe("onlyHeadlines", () => {
  it("is true for news records from requests that held little more than a headline", () => {
    expect(onlyHeadlines([exchange(), exchange({ ok: false, received: "Sorry" })])).toBe(true);
  });
  it("is false if anything longer was sent, or if no answer is a news record", () => {
    expect(onlyHeadlines([exchange(), exchange({ sent: "x".repeat(2000) })])).toBe(false);
    expect(onlyHeadlines([exchange({ received: '{"answer": "yes"}' })])).toBe(false);
    expect(onlyHeadlines([])).toBe(false);
  });
});

describe("what came back", () => {
  const calls = '{"tool_calls": [{"tool": "get_holdings", "arguments": "{}"}]}';
  it("knows a list of tool calls from other JSON", () => {
    expect(asksForTools(calls)).toBe(true);
    for (const text of [record, '{"tool_calls": []}', "[]", "[1]", "null", "Gold is 5.96% [T1].", ""]) expect(asksForTools(text)).toBe(false);
  });
  it("is called unreadable only where a record was due", () => {
    expect(replyName(exchange({ received: "Sorry", ok: false }), false)).toBe("Not a readable record");
    expect(replyName(exchange({ received: "Gold is 5.96% [T1]." }), false)).toBe("A reply in words");
    expect(replyName(exchange({ received: "Gold is 5.96% [T1]." }), true)).toBe("A reply in words");
    expect(replyName(exchange({ received: calls }), true)).toBe("Tools it asked for");
    expect(replyName(exchange(), false)).toBe("One record");
    expect(replyName(exchange({ received: "" }), true)).toBe("No answer");
  });
});
