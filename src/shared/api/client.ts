// Sends requests through the selected transport and normalizes API errors.
import { config } from "../config";
import { errorDto } from "./types";
import type { ErrorCode } from "../contract";
import type { Decoder } from "./decode";

export class ApiError extends Error {
  constructor(
    readonly code: ErrorCode | "NETWORK_ERROR" | "INVALID_RESPONSE" | "STREAM_INTERRUPTED",
    readonly status = 0,
    readonly requestId?: string,
    readonly details?: unknown,
    options?: ErrorOptions,
  ) {
    super(code, options);
    this.name = "ApiError";
  }
}

export type Transport = (request: Request) => Promise<Response>;
type AuthBinding = { token: () => string | null; onExpired: (token: string) => void };

let auth: AuthBinding = { token: () => null, onExpired: () => undefined };
const defaultTimeoutMs = 45_000;

export function bindApiSession(binding: AuthBinding): () => void {
  auth = binding;
  return () => {
    if (auth === binding) auth = { token: () => null, onExpired: () => undefined };
  };
}

export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const binding = auth;
  const token = binding.token();
  const headers = new Headers(init.headers);
  const requestId = globalThis.crypto.randomUUID();
  headers.set("X-Request-ID", requestId);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const timeout = AbortSignal.timeout(path === "/chat" ? 180_000 : defaultTimeoutMs);
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
  const url = new URL(config.apiBase + path, window.location.origin);
  const request = new Request(url, { ...init, headers, signal, redirect: "error" });
  let response: Response;
  try {
    response =
      import.meta.env.MODE === "demo"
        ? await (await import("../../demo/transport")).demoTransport(request)
        : await fetch(request);
  } catch (cause) {
    if (init.signal?.aborted) throw cause;
    throw new ApiError("NETWORK_ERROR", 0, requestId, undefined, { cause });
  }

  if (response.ok) return response;
  const error = await responseError(response);
  if (response.status === 401 && token && error.code !== "INVALID_CREDENTIALS")
    binding.onExpired(token);
  throw error;
}

export async function apiJson<T>(path: string, decode: Decoder<T>, init?: RequestInit): Promise<T> {
  const response = await apiFetch(path, init);
  try {
    const payload: unknown = await response.json();
    return decode(payload);
  } catch (cause) {
    if (init?.signal?.aborted) throw cause;
    throw new ApiError(
      "INVALID_RESPONSE",
      response.status,
      response.headers.get("X-Request-ID") ?? undefined,
      undefined,
      { cause },
    );
  }
}

export function jsonRequest(
  method: "POST" | "PUT",
  body: unknown,
  signal?: AbortSignal,
): RequestInit {
  return {
    method,
    signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export function errorDetails(value: unknown): Record<string, unknown>[] {
  const collection = Array.isArray(value) ? value : [value];
  return collection.flatMap((item: unknown) =>
    typeof item === "object" && item !== null && !Array.isArray(item)
      ? [Object.fromEntries(Object.entries(item))]
      : [],
  );
}

async function responseError(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("X-Request-ID") ?? undefined;
  try {
    const payload: unknown = await response.json();
    const { error } = errorDto(payload);
    return new ApiError(error.code, response.status, error.request_id || requestId, error.details);
  } catch (cause) {
    const code =
      response.status === 401
        ? "UNAUTHENTICATED"
        : response.status === 403
          ? "FORBIDDEN"
          : response.status === 404
            ? "NOT_FOUND"
            : "INVALID_RESPONSE";
    return new ApiError(code, response.status, requestId, undefined, { cause });
  }
}
