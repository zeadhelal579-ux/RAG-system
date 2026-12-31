// Reads POST chat events across arbitrary UTF-8 chunks and validates their sequence.
import { apiFetch, ApiError, jsonRequest } from "./client";
import {
  clarificationDto,
  errorDto,
  streamId,
  streamSources,
  streamStatus,
  streamToken,
} from "./types";
import type { ChatRequest } from "./types";
import type { Decoded } from "./decode";

const payloadDecoders = {
  start: streamId,
  status: streamStatus,
  token: streamToken,
  clarification: clarificationDto,
  sources: streamSources,
  done: streamId,
  error: errorDto,
};
type EventName = keyof typeof payloadDecoders;
export type ChatEvent = {
  [Name in EventName]: { type: Name; data: Decoded<(typeof payloadDecoders)[Name]> };
}[EventName];

export async function streamChat(
  input: ChatRequest,
  signal: AbortSignal,
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const init = jsonRequest("POST", input, signal);
  const headers = new Headers(init.headers);
  headers.set("Accept", "text/event-stream");
  const response = await apiFetch("/chat", { ...init, headers });
  if (!response.body || !response.headers.get("Content-Type")?.startsWith("text/event-stream")) {
    throw new ApiError(
      "INVALID_RESPONSE",
      response.status,
      response.headers.get("X-Request-ID") ?? undefined,
    );
  }
  await readChatEvents(response.body, onEvent, response.headers.get("X-Request-ID") ?? undefined);
}

export async function readChatEvents(
  stream: ReadableStream<Uint8Array>,
  onEvent: (event: ChatEvent) => void,
  requestId?: string,
): Promise<void> {
  const reader = stream.getReader();
  const utf8 = new TextDecoder("utf-8", { fatal: true });
  const frameLimit = 2_000_000;
  let buffer = "";
  let pendingCarriageReturn = "";
  let started: string | undefined;
  let answer: "none" | "token" | "sources" | "clarification" = "none";
  try {
    for (;;) {
      const chunk = await reader.read();
      const decoded = pendingCarriageReturn + utf8.decode(chunk.value, { stream: !chunk.done });
      pendingCarriageReturn = !chunk.done && decoded.endsWith("\r") ? "\r" : "";
      const complete = pendingCarriageReturn ? decoded.slice(0, -1) : decoded;
      buffer += complete.replace(/\r\n?/g, "\n");
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const frame = buffer.slice(0, boundary);
        if (frame.length > frameLimit) throw new ApiError("INVALID_RESPONSE", 200, requestId);
        buffer = buffer.slice(boundary + 2);
        const event = decodeFrame(frame);
        if (event) {
          if (event.type === "error" && started) {
            const data = event.data.error;
            throw new ApiError(data.code, 200, data.request_id || requestId, data.details);
          }
          const valid =
            (event.type === "start" && !started) ||
            (!!started &&
              ((event.type === "status" && answer === "none") ||
                (event.type === "token" && (answer === "none" || answer === "token")) ||
                (event.type === "clarification" && answer === "none") ||
                (event.type === "sources" && answer === "token") ||
                (event.type === "done" &&
                  answer !== "none" &&
                  event.data.conversation_id === started)));
          if (!valid) throw new ApiError("INVALID_RESPONSE", 200, requestId);
          if (event.type === "start") started = event.data.conversation_id;
          if (event.type === "token" || event.type === "sources" || event.type === "clarification")
            answer = event.type;
          onEvent(event);
          if (event.type === "done") return;
        }
        boundary = buffer.indexOf("\n\n");
      }
      if (buffer.length > frameLimit) throw new ApiError("INVALID_RESPONSE", 200, requestId);
      if (chunk.done) break;
    }
    throw new ApiError("STREAM_INTERRUPTED", 200, requestId);
  } catch (cause) {
    if (cause instanceof ApiError) throw cause;
    const code =
      cause instanceof SyntaxError || cause instanceof TypeError
        ? "INVALID_RESPONSE"
        : "STREAM_INTERRUPTED";
    throw new ApiError(code, 200, requestId, undefined, { cause });
  } finally {
    void reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

function decodeFrame(frame: string): ChatEvent | undefined {
  let name = "";
  const lines: string[] = [];
  for (const line of frame.split(/\r\n|\n|\r/)) {
    if (line.startsWith("event:")) name = line.slice(6).trim();
    if (line.startsWith("data:")) lines.push(line.slice(5).replace(/^ /, ""));
  }
  if (!lines.length || !Object.hasOwn(payloadDecoders, name)) return undefined;
  const type = name as EventName;
  // The lookup and discriminant use the same validated key.
  return { type, data: payloadDecoders[type](JSON.parse(lines.join("\n"))) } as ChatEvent;
}
