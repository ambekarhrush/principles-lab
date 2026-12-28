import { describe, expect, it } from "vitest";
import { answerBlocks, type Block } from "./answer-text";

const known = ["T1", "T2"];
const read = (text: string, issues: { number: string; sentence: string }[] = []) => answerBlocks(text, known, issues);
/** Everything the reader sees, so nothing can be lost or added on the way. */
const words = (blocks: Block[]) => blocks.map((b) => b.items.map((i) => i.map((p) => p.text).join("")).join("|")).join("\n");
const wrong = (blocks: Block[]) => blocks.flatMap((b) => b.items.flat()).filter((p) => p.wrong).map((p) => p.text);

describe("answerBlocks", () => {
  it("reads paragraphs, bullets, bold and citations", () => {
    expect(read("Gold is **5.96%** [T1].\n\n- One\n- Two [T1, T2]\nEnd")).toEqual([
      { kind: "paragraph", items: [[{ text: "Gold is " }, { text: "5.96%", bold: true }, { text: " " }, { text: "T1", cite: true }, { text: "." }]] },
      { kind: "list", items: [[{ text: "One" }], [{ text: "Two " }, { text: "T1", cite: true }, { text: " " }, { text: "T2", cite: true }]] },
      { kind: "paragraph", items: [[{ text: "End" }]] },
    ]);
  });
  it("keeps a citation inside bold, and the lines of a paragraph", () => {
    expect(read("**A [T1] b**\nnext")[0].items[0]).toEqual([
      { text: "A ", bold: true }, { text: "T1", cite: true, bold: true }, { text: " b", bold: true }, { text: "\nnext" }]);
  });
  it("leaves a citation of a call that was never made as plain text", () => {
    expect(read("See [T9].")).toEqual([{ kind: "paragraph", items: [[{ text: "See [T9]." }]] }]);
  });
  it("leaves unfinished marks alone", () => {
    for (const text of ["a ** b", "**", "****", "[T1", "**open [T", "- ", "2 * 3"]) expect(words(read(text))).toBe(text === "- " ? "-" : text);
    expect(read("")).toEqual([]);
  });
  it("never turns outside text into anything but text", () => {
    for (const text of ["<img src=x onerror=alert(1)>", "[click](javascript:alert(1))", "https://bad.example/", "<b>[t1]</b>", "&lt;script&gt;"]) {
      expect(read(text)).toEqual([{ kind: "paragraph", items: [[{ text }]] }]);
    }
  });
  it("drops characters that hide or reverse text", () => {
    expect(words(read("5\u202e%69\u0007 \u200bup"))).toBe("5%69 up");
  });
  it("stays fast on hostile input", () => {
    const start = performance.now();
    for (const text of ["**".repeat(50_000), "[T1,".repeat(50_000), "[T1" + " ".repeat(100_000), "- \n".repeat(30_000)]) read(text, [{ number: "1", sentence: "x" }]);
    expect(performance.now() - start).toBeLessThan(1500);
  });
});

describe("numbers that could not be matched", () => {
  it("are marked where they stand in their sentence, not elsewhere", () => {
    const blocks = read("Gold is 5.34% [T1]. **Cash is 5.34%. [T1]**", [{ number: "5.34%", sentence: "**Cash is 5.34% [T1]." }]);
    expect(wrong(blocks)).toEqual(["5.34%"]);
    expect(blocks[0].items[0].at(-1)).toMatchObject({ cite: true });
    expect(blocks[0].items[0].find((p) => p.wrong)?.bold).toBe(true);
  });
  it("are marked if the sentence is not found and the number appears once", () => {
    expect(wrong(read("It is 5.34%.", [{ number: "5.34%", sentence: "reworded" }]))).toEqual(["5.34%"]);
    expect(wrong(read("5.34% or 5.34%.", [{ number: "5.34%", sentence: "reworded" }]))).toEqual([]);
  });
  it("are never part of a longer number", () => {
    expect(wrong(read("15.3% and 5.3%", [{ number: "5.3%", sentence: "15.3% and 5.3%" }]))).toEqual(["5.3%"]);
    expect(wrong(read("about 25", [{ number: "2", sentence: "about 25" }]))).toEqual([]);
  });
});
