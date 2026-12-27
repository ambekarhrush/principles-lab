import { describe, expect, it } from "vitest";
import { readLines } from "./ndjson";

const bytes = (text: string) => new TextEncoder().encode(text);

function streamOf(...chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(c) {
      chunks.forEach((chunk) => c.enqueue(chunk));
      c.close();
    },
  });
}

async function all(stream: ReadableStream<Uint8Array>) {
  const out: unknown[] = [];
  for await (const x of readLines(stream)) out.push(x);
  return out;
}

const OBJECTS = [{ detail: "Cash $5 → −$2" }, { detail: "÷ 6.00%" }, { n: 3 }];
const TEXT = OBJECTS.map((o) => JSON.stringify(o) + "\n").join("");

describe("readLines", () => {
  it("reads several lines from one chunk", async () => {
    expect(await all(streamOf(bytes(TEXT)))).toEqual(OBJECTS);
  });

  it("gives the same objects wherever the bytes are cut, even inside a character", async () => {
    const data = bytes(TEXT);
    for (let cut = 0; cut <= data.length; cut++) {
      expect(await all(streamOf(data.slice(0, cut), data.slice(cut)))).toEqual(OBJECTS);
    }
    expect(await all(streamOf(...Array.from(data, (b) => Uint8Array.of(b))))).toEqual(OBJECTS);
  });

  it("reads a last line that has no newline, and skips blank lines", async () => {
    expect(await all(streamOf(bytes('{"a":1}\n\n{"b":2}')))).toEqual([{ a: 1 }, { b: 2 }]);
  });

  it("yields a line before the stream has ended", async () => {
    let send!: ReadableStreamDefaultController<Uint8Array>;
    const lines = readLines(new ReadableStream<Uint8Array>({ start: (c) => { send = c; } }));
    send.enqueue(bytes('{"a":1}\n{"b"'));
    expect((await lines.next()).value).toEqual({ a: 1 }); // the stream is still open here
    send.enqueue(bytes(":2}\n"));
    expect((await lines.next()).value).toEqual({ b: 2 });
    send.close();
    expect((await lines.next()).done).toBe(true);
  });

  it("fails on a line that is not JSON rather than skipping it", async () => {
    await expect(all(streamOf(bytes("oops\n")))).rejects.toThrow();
  });
});
