// Models the documented REST and SSE payloads through their runtime decoders.
import {
  CHAT_PHASES,
  DOCUMENT_STATUSES,
  DOCUMENT_TYPES,
  ERROR_CODES,
  FAILURE_CODES,
  FLAG_SEVERITY,
  HEADER_FIELDS,
  ITEM_FIELDS,
  PERMISSIONS,
  ROLES,
  SOURCE_TYPES,
  isFlag,
} from "../contract";
import type { FlagCode, HeaderField, ItemField } from "../contract";
import {
  array,
  boolean,
  fields,
  integer,
  invalid,
  literal,
  nullable,
  object,
  optional,
  record,
  text,
  unknownValue,
} from "./decode";
import type { Decoded, Decoder } from "./decode";

const user = object({
  id: text,
  email: text,
  display_name: text,
  role: literal(...ROLES),
  permissions: array(literal(...PERMISSIONS)),
});
const tenant = object({ id: text, name: text, currency: literal("EGP") });
export const identity = object({ user, tenant });
export const loginResponse = object({
  user,
  tenant,
  access_token: text,
  token_type: literal("bearer"),
  expires_in: integer,
});
export type Identity = Decoded<typeof identity>;

const counts = { blocking: integer, warnings: integer };
export const documentDto = object({
  id: text,
  type: literal(...DOCUMENT_TYPES),
  filename: text,
  status: literal(...DOCUMENT_STATUSES),
  failure_code: nullable(literal(...FAILURE_CODES)),
  flags_summary: nullable(object(counts)),
  purchase_order_id: nullable(text),
  uploaded_by: object({ id: text, display_name: text }),
  created_at: text,
  updated_at: text,
});
export type InvoiceDocument = Decoded<typeof documentDto>;

export function page<T>(decode: Decoder<T>): Decoder<Page<T>> {
  return object({ items: array(decode), page: integer, page_size: integer, total: integer });
}
export type Page<T> = { items: T[]; page: number; page_size: number; total: number };

export const sourceDto = object({
  type: literal(...SOURCE_TYPES),
  id: text,
  ref: text,
  document_id: nullable(text),
  snapshot: record,
});
export type Source = Decoded<typeof sourceDto>;
export const selectionKind = literal("supplier", "material");
export type Selection = { kind: Decoded<typeof selectionKind>; id: string };
export const clarificationDto = object({
  kind: selectionKind,
  question: text,
  options: array(object({ id: text, label: text, hint: optional(nullable(text)) })),
});
export type Clarification = Decoded<typeof clarificationDto>;
export const messageDto = object({
  id: text,
  role: literal("user", "assistant"),
  content: text,
  sources: array(sourceDto),
  clarification: nullable(clarificationDto),
  created_at: text,
});
export type Message = Decoded<typeof messageDto>;
const conversationFields = { id: text, title: nullable(text) };
export const conversationSummary = object({ ...conversationFields, updated_at: text });
export const conversationDto = object({ ...conversationFields, messages: array(messageDto) });
export type Conversation = Decoded<typeof conversationDto>;
export type ChatRequest = { conversation_id?: string; message: string; selection?: Selection };

const flag: Decoder<FlagCode> = (value, path = "$") => (isFlag(value) ? value : invalid(path));
const reviewField = object({ value: nullable(text), original: nullable(text), flags: array(flag) });
export type ReviewField = Decoded<typeof reviewField>;
const optionFields = { id: text, name: text };
const entityOption = object(optionFields);
export const supplierOption = object({ ...optionFields, aliases: array(text) });
export const materialOption = object({ ...optionFields, unit: text });
export type EntityOption = { id: string; name: string; unit?: string };
const reviewItem = object({
  index: integer,
  material_id: nullable(text),
  fields: fields(ITEM_FIELDS, reviewField),
});
export const reviewDto = object({
  document_id: text,
  status: literal(...DOCUMENT_STATUSES),
  revision: integer,
  editable: boolean,
  manual_entry: boolean,
  header: fields(HEADER_FIELDS, reviewField),
  supplier: object({ id: nullable(text), candidates: array(entityOption) }),
  items: array(reviewItem),
  validation: object({
    ...counts,
    checks: array(object({ code: flag, severity: literal("blocking", "warning"), ok: boolean })),
  }),
  duplicate_of: nullable(object({ purchase_order_id: text, po_number: text })),
});
export type ReviewView = Decoded<typeof reviewDto>;
export type ReviewItem = Decoded<typeof reviewItem>;
export type ReviewItemUpdate = Record<ItemField, string | null> & { material_id: string | null };
export type ReviewUpdate = {
  header: Record<HeaderField, string | null>;
  supplier_id: string | null;
  items: ReviewItemUpdate[];
  expected_revision: number;
};
const orderItem = object({
  id: text,
  material: entityOption,
  unit: nullable(text),
  quantity: text,
  unit_price: text,
  line_total: text,
});
export const orderDto = object({
  id: text,
  po_number: text,
  date: text,
  currency: text,
  supplier: entityOption,
  tax_amount: nullable(text),
  discount_amount: nullable(text),
  total: text,
  paid: text,
  remaining: text,
  items: array(orderItem),
  source_document_id: nullable(text),
});
export type PurchaseOrder = Decoded<typeof orderDto>;
export const approveResponse = object({ document: documentDto, purchase_order: orderDto });

export const errorDto = object({
  error: object({
    code: literal(...ERROR_CODES),
    message: text,
    details: optional(unknownValue),
    request_id: text,
  }),
});
export const streamId = object({ conversation_id: text, message_id: text });
export const streamStatus = object({
  phase: literal(...CHAT_PHASES),
  tool: optional(nullable(text)),
});
export const streamToken = object({ text });
export const streamSources = object({ sources: array(sourceDto) });
export type ChatPhase = Decoded<typeof streamStatus>["phase"];

export const flagCodes: readonly FlagCode[] = Object.keys(FLAG_SEVERITY).filter(isFlag);
