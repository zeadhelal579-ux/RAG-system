// Implements document listing, upload, and retry against the shared contract.
import { apiJson } from "../../shared/api/client";
import { documentDto, page } from "../../shared/api/types";
import type { InvoiceDocument, Page } from "../../shared/api/types";
import type { DocumentStatus, DocumentType } from "../../shared/contract";

export type DocumentFilter = {
  page: number;
  status?: DocumentStatus;
  sort: "-created_at" | "created_at";
};
export const documentKeys = {
  all: ["documents"] as const,
  list: (filter: DocumentFilter) => ["documents", filter] as const,
  detail: (id: string) => ["document", id] as const,
};
export function listDocuments(
  filter: DocumentFilter,
  signal?: AbortSignal,
): Promise<Page<InvoiceDocument>> {
  const query = new URLSearchParams({
    page: String(filter.page),
    page_size: "20",
    sort: filter.sort,
  });
  if (filter.status) query.set("status", filter.status);
  return apiJson(`/documents?${query}`, page(documentDto), { signal });
}
export function getDocument(id: string, signal?: AbortSignal): Promise<InvoiceDocument> {
  return apiJson(documentPath(id), documentDto, { signal });
}
type UploadOptions = {
  kind: DocumentType;
  supersedesId?: string;
  signal?: AbortSignal;
};
export function uploadDocument(file: File, options: UploadOptions): Promise<InvoiceDocument> {
  const form = new FormData();
  form.append("file", file);
  form.append("document_type", options.kind);
  if (options.supersedesId) form.append("supersedes_id", options.supersedesId);
  return apiJson("/documents", documentDto, { method: "POST", body: form, signal: options.signal });
}
export function reprocessDocument(id: string): Promise<InvoiceDocument> {
  return apiJson(documentPath(id) + "/reprocess", documentDto, { method: "POST" });
}
function documentPath(id: string): string {
  return `/documents/${encodeURIComponent(id)}`;
}
