// Defines the shared vocabulary used in transport and translation.
export const PERMISSIONS = [
  "ask_data",
  "view_analytics",
  "view_documents",
  "upload_documents",
  "review_extractions",
  "request_documents",
  "approve_documents",
] as const;
export const ROLES = ["manager", "reviewer", "approver", "limited"] as const;
export const DOCUMENT_TYPES = ["purchase_invoice", "contract"] as const;
export const DOCUMENT_STATUSES = [
  "uploaded",
  "extracting",
  "needs_review",
  "approved",
  "rejected",
  "failed",
  "indexed",
  "superseded",
] as const;
export const JOB_STATUSES = ["queued", "running", "succeeded", "failed"] as const;
export const REVIEW_STATUSES = ["pending", "approved", "rejected"] as const;
export const FAILURE_CODES = [
  "LLM_UNAVAILABLE",
  "INVALID_MODEL_OUTPUT",
  "INTERNAL_ERROR",
  "NO_SEARCHABLE_TEXT",
  "CONTRACT_VERSION_CONFLICT",
] as const;
export const ERROR_CODES = [
  "INVALID_CREDENTIALS",
  "UNAUTHENTICATED",
  "TOKEN_EXPIRED",
  "FORBIDDEN",
  "NOT_FOUND",
  "STATE_CONFLICT",
  "DUPLICATE_DOCUMENT",
  "FILE_TOO_LARGE",
  "UNSUPPORTED_FILE_TYPE",
  "VALIDATION_FAILED",
  "APPROVAL_BLOCKED",
  "RATE_LIMITED",
  "LLM_UNAVAILABLE",
  "INTERNAL_ERROR",
] as const;
export const SSE_EVENTS = [
  "start",
  "status",
  "token",
  "clarification",
  "sources",
  "done",
  "error",
] as const;
export const CHAT_PHASES = ["understanding", "looking_up", "writing"] as const;
export const SOURCE_TYPES = [
  "purchase_order",
  "supplier_summary",
  "price_history",
  "document",
  "generated_document",
] as const;
export const FLAG_SEVERITY = {
  FIELD_MISSING: "blocking",
  DATE_INVALID: "blocking",
  DATE_FUTURE: "blocking",
  CURRENCY_UNSUPPORTED: "blocking",
  SUM_MISMATCH: "blocking",
  LINE_TOTAL_MISMATCH: "blocking",
  PAID_EXCEEDS_TOTAL: "blocking",
  SUPPLIER_AMBIGUOUS: "blocking",
  SUPPLIER_UNKNOWN: "warning",
  MATERIAL_UNKNOWN: "warning",
  DUPLICATE_PO_KEY: "warning",
  UNIT_MISMATCH: "warning",
} as const;
export const HEADER_FIELDS = [
  "supplier_name",
  "invoice_number",
  "invoice_date",
  "currency",
  "tax_amount",
  "discount_amount",
  "total_amount",
  "paid_amount",
] as const;
export const ITEM_FIELDS = ["description", "quantity", "unit", "unit_price", "line_total"] as const;
export const ACCEPTED_MIME = ["image/jpeg", "image/png", "application/pdf"] as const;
export type Permission = (typeof PERMISSIONS)[number];
export type DocumentStatus = (typeof DOCUMENT_STATUSES)[number];
export type DocumentType = (typeof DOCUMENT_TYPES)[number];
export type ErrorCode = (typeof ERROR_CODES)[number];
export type FlagCode = keyof typeof FLAG_SEVERITY;
export type HeaderField = (typeof HEADER_FIELDS)[number];
export type ItemField = (typeof ITEM_FIELDS)[number];

export function isFlag(value: unknown): value is FlagCode {
  return typeof value === "string" && Object.hasOwn(FLAG_SEVERITY, value);
}

export function isProcessing(status: DocumentStatus): boolean {
  return status === "uploaded" || status === "extracting";
}
