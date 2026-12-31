// Reads the current account's conversation history.
import { apiJson } from "../../shared/api/client";
import { conversationDto, conversationSummary, page } from "../../shared/api/types";
import type { Decoded } from "../../shared/api/decode";
import type { Conversation, Page } from "../../shared/api/types";

export type ConversationSummary = Decoded<typeof conversationSummary>;
export const conversationKeys = {
  all: ["conversations"] as const,
  list: (pageNumber: number) => ["conversations", pageNumber] as const,
  detail: (id: string) => ["conversation", id] as const,
};
export function listConversations(
  pageNumber = 1,
  signal?: AbortSignal,
): Promise<Page<ConversationSummary>> {
  const query = new URLSearchParams({
    page: String(pageNumber),
    page_size: "20",
    sort: "-updated_at",
  });
  return apiJson(`/conversations?${query}`, page(conversationSummary), { signal });
}
export function getConversation(id: string, signal?: AbortSignal): Promise<Conversation> {
  return apiJson(`/conversations/${encodeURIComponent(id)}`, conversationDto, { signal });
}
