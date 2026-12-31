// Implements sign-in and identity restoration over the shared contract.
import { apiJson, jsonRequest } from "../../shared/api/client";
import { identity, loginResponse } from "../../shared/api/types";
import type { Decoded } from "../../shared/api/decode";
import type { Identity } from "../../shared/api/types";

export function login(
  email: string,
  password: string,
  signal?: AbortSignal,
): Promise<Decoded<typeof loginResponse>> {
  return apiJson("/auth/login", loginResponse, jsonRequest("POST", { email, password }, signal));
}

export function fetchMe(signal?: AbortSignal): Promise<Identity> {
  return apiJson("/auth/me", identity, { signal });
}
