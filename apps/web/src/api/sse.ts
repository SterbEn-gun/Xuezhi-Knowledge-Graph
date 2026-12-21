export interface ServerEvent {
  event: string;
  data: string;
}
/** Handles UTF-8 split across chunks, CRLF, multiline data, comments and EOF. */
export async function readSSE(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: ServerEvent) => void,
  signal?: AbortSignal,
) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event = "message";
  let data: string[] = [];
  const dispatch = () => {
    if (data.length) onEvent({ event, data: data.join("\n") });
    event = "message";
    data = [];
  };
  const line = (value: string) => {
    if (!value) {
      dispatch();
      return;
    }
    if (value.startsWith(":")) return;
    const colon = value.indexOf(":");
    const field = colon < 0 ? value : value.slice(0, colon);
    let v = colon < 0 ? "" : value.slice(colon + 1);
    if (v.startsWith(" ")) v = v.slice(1);
    if (field === "event") event = v;
    if (field === "data") data.push(v);
  };
  const consume = (final: boolean) => {
    let i: number;
    while ((i = buffer.search(/[\r\n]/)) >= 0) {
      if (!final && buffer[i] === "\r" && i === buffer.length - 1) break;
      const size = buffer[i] === "\r" && buffer[i + 1] === "\n" ? 2 : 1;
      line(buffer.slice(0, i));
      buffer = buffer.slice(i + size);
    }
    if (final) {
      if (buffer) line(buffer);
      dispatch();
    }
  };
  const cancel = () => {
    void reader.cancel();
  };
  signal?.addEventListener("abort", cancel);
  try {
    while (true) {
      signal?.throwIfAborted();
      const { value, done } = await reader.read();
      if (done) {
        signal?.throwIfAborted();
        buffer += decoder.decode();
        consume(true);
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      consume(false);
    }
  } finally {
    signal?.removeEventListener("abort", cancel);
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
