// Carries contract-shaped demo failures across storage transactions.
import type { ErrorCode } from "../shared/contract";

const statuses = {
  INVALID_CREDENTIALS: 401,
  UNAUTHENTICATED: 401,
  TOKEN_EXPIRED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  STATE_CONFLICT: 409,
  DUPLICATE_DOCUMENT: 409,
  FILE_TOO_LARGE: 413,
  UNSUPPORTED_FILE_TYPE: 415,
  VALIDATION_FAILED: 422,
  APPROVAL_BLOCKED: 422,
  RATE_LIMITED: 429,
  LLM_UNAVAILABLE: 503,
  INTERNAL_ERROR: 500,
} satisfies Record<ErrorCode, number>;

export class DemoProblem extends Error {
  readonly status: number;
  constructor(
    readonly code: ErrorCode,
    readonly details?: unknown,
  ) {
    super(code);
    this.status = statuses[code];
  }
}
