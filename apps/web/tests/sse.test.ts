import { describe, it, expect } from "vitest";
import { readSSE } from "../src/api/sse";
const stream = (parts: Uint8Array[]) =>
  new ReadableStream<Uint8Array>({
    start(c) {
      parts.forEach((p) => c.enqueue(p));
      c.close();
    },
  });
describe("SSE framing", () => {
  it("preserves Chinese text split between bytes and CRLF boundaries", async () => {
    const bytes = new TextEncoder().encode(
      ': heartbeat\r\nevent: token\r\ndata: {"text":"递归"}\r\n\r\nevent: done\ndata: {}\n\n',
    );
    const out: unknown[] = [];
    await readSSE(stream(Array.from(bytes, (b) => new Uint8Array([b]))), (e) =>
      out.push(e),
    );
    expect(out).toEqual([
      { event: "token", data: '{"text":"递归"}' },
      { event: "done", data: "{}" },
    ]);
  });
  it("supports multiline data and a final event without newline", async () => {
    const out: unknown[] = [];
    await readSSE(
      stream([
        new TextEncoder().encode("event: token\ndata: first\ndata: second"),
      ]),
      (e) => out.push(e),
    );
    expect(out).toEqual([{ event: "token", data: "first\nsecond" }]);
  });
  it("does not complete silently on abort", async () => {
    const abort = new AbortController();
    abort.abort();
    await expect(readSSE(stream([]), () => {}, abort.signal)).rejects.toThrow();
  });
});
