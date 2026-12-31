// Verifies the chat stream at UTF-8 and application protocol boundaries.
import { describe, expect, it } from "vitest";
import { readChatEvents } from "./sse";
import type { ChatEvent } from "./sse";

const begin = { conversation_id: "conversation", message_id: "user" };
const finish = { conversation_id: "conversation", message_id: "assistant" };
const event = (type: string, data: unknown) =>
  `event: ${type}\r\ndata: ${JSON.stringify(data)}\r\n\r\n`;
function bytes(text: string, chunkSize: number): ReadableStream<Uint8Array> {
  const data = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let index = 0; index < data.length; index += chunkSize)
        controller.enqueue(data.slice(index, index + chunkSize));
      controller.close();
    },
  });
}

describe("readChatEvents", () => {
  it("handles CRLF delimiters, comments, and Arabic split across byte chunks", async () => {
    const body =
      ": keep-alive\r\n\r\n" +
      event("start", begin) +
      event("status", { phase: "looking_up" }) +
      event("token", { text: "أمر توريد" }) +
      event("done", finish);
    const results: ChatEvent[] = [];
    await readChatEvents(bytes(body, 1), (entry) => results.push(entry));
    expect(results.map(({ type }) => type)).toEqual(["start", "status", "token", "done"]);
    expect(results[2]).toEqual({ type: "token", data: { text: "أمر توريد" } });
  });

  it("keeps an interrupted answer distinct from a completed one", async () => {
    const values: ChatEvent[] = [];
    await expect(
      readChatEvents(
        bytes(event("start", begin) + event("token", { text: "جزء" }), 7),
        (entry) => values.push(entry),
        "req-1",
      ),
    ).rejects.toMatchObject({ code: "STREAM_INTERRUPTED", requestId: "req-1" });
    expect(values).toHaveLength(2);
  });

  it("propagates the API error sent after the HTTP response begins", async () => {
    const body =
      event("start", begin) +
      event("error", {
        error: { code: "LLM_UNAVAILABLE", message: "Provider unavailable", request_id: "req-2" },
      });
    await expect(readChatEvents(bytes(body, 50), () => undefined)).rejects.toMatchObject({
      code: "LLM_UNAVAILABLE",
      requestId: "req-2",
      status: 200,
    });
  });

  it("rejects invalid ordering or payloads", async () => {
    await expect(
      readChatEvents(
        bytes(event("start", begin) + event("sources", { sources: [] }), 40),
        () => undefined,
      ),
    ).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
    await expect(
      readChatEvents(
        bytes(event("start", begin) + event("token", { text: 1 }), 40),
        () => undefined,
      ),
    ).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });
});
