// Retrieves the authorized original as a validated preview blob.
import { ACCEPTED_MIME } from "../contract";
import { apiFetch, ApiError } from "./client";

export async function fetchFileBlob(documentId: string, signal?: AbortSignal): Promise<Blob> {
  const response = await apiFetch(`/documents/${encodeURIComponent(documentId)}/file`, { signal });
  const type = response.headers.get("Content-Type")?.split(";")[0]?.toLowerCase();
  if (!ACCEPTED_MIME.some((accepted) => accepted === type)) {
    throw new ApiError(
      "UNSUPPORTED_FILE_TYPE",
      response.status,
      response.headers.get("X-Request-ID") ?? undefined,
    );
  }
  return response.blob();
}
