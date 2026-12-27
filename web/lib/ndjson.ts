// Reading a stream of JSON objects, one per line (NDJSON), as the bytes arrive.

/**
 * Yield each object as soon as its line is complete. The network cuts the stream wherever it
 * likes, so a chunk may end halfway through a line, or halfway through a character: "−" is three
 * bytes in UTF-8. `stream: true` makes the decoder keep an unfinished character for the next chunk,
 * and `rest` keeps an unfinished line.
 */
export async function* readLines<T>(body: ReadableStream<Uint8Array>): AsyncGenerator<T> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      rest += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const lines = rest.split("\n");
      rest = done ? "" : lines.pop()!; // the last piece has no newline yet, unless the stream ended
      for (const line of lines) if (line.trim()) yield JSON.parse(line) as T;
      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}
