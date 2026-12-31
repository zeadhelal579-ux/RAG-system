// Provides revision-aware review, decision, and catalogue operations.
import { array, object } from "../../shared/api/decode";
import { apiJson, jsonRequest } from "../../shared/api/client";
import {
  approveResponse,
  documentDto,
  materialOption,
  reviewDto,
  supplierOption,
} from "../../shared/api/types";
import type { Decoded } from "../../shared/api/decode";
import type {
  EntityOption,
  InvoiceDocument,
  ReviewUpdate,
  ReviewView,
} from "../../shared/api/types";
import type { FlagCode } from "../../shared/contract";

export const reviewKey = (id: string) => ["review", id] as const;
export type ApproveResponse = Decoded<typeof approveResponse>;
export function getReview(id: string, signal?: AbortSignal): Promise<ReviewView> {
  return apiJson(reviewPath(id), reviewDto, { signal });
}
export function saveReview(
  id: string,
  update: ReviewUpdate,
  signal?: AbortSignal,
): Promise<ReviewView> {
  return apiJson(reviewPath(id) + "/fields", reviewDto, jsonRequest("PUT", update, signal));
}
export function approveReview(
  id: string,
  input: { acknowledge: FlagCode[]; expected_revision: number },
  signal?: AbortSignal,
): Promise<ApproveResponse> {
  return apiJson(reviewPath(id) + "/approve", approveResponse, jsonRequest("POST", input, signal));
}
export function rejectReview(
  id: string,
  input: { reason: string; expected_revision: number },
  signal?: AbortSignal,
): Promise<InvoiceDocument> {
  return apiJson(reviewPath(id) + "/reject", documentDto, jsonRequest("POST", input, signal));
}
export async function searchSuppliers(
  query: string,
  signal?: AbortSignal,
): Promise<EntityOption[]> {
  const params = new URLSearchParams({ q: query, limit: "10" });
  return (
    await apiJson(`/suppliers?${params}`, object({ items: array(supplierOption) }), { signal })
  ).items;
}
export async function searchMaterials(
  query: string,
  signal?: AbortSignal,
): Promise<EntityOption[]> {
  const params = new URLSearchParams({ q: query, limit: "10" });
  return (
    await apiJson(`/materials?${params}`, object({ items: array(materialOption) }), { signal })
  ).items;
}
function reviewPath(id: string): string {
  return `/review/${encodeURIComponent(id)}`;
}
