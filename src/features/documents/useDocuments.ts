// Polls processing documents and refreshes the appropriate cache after mutations.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { config } from "../../shared/config";
import { isProcessing } from "../../shared/contract";
import { documentKeys, getDocument, listDocuments, reprocessDocument } from "./api";
import type { DocumentFilter } from "./api";

export function useDocuments(filter: DocumentFilter): ReturnType<typeof useDocumentList> {
  return useDocumentList(filter);
}

function useDocumentList(filter: DocumentFilter) {
  return useQuery({
    queryKey: documentKeys.list(filter),
    queryFn: ({ signal }) => listDocuments(filter, signal),
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => isProcessing(item.status)) ? config.pollMs : false,
  });
}

export function useDocument(id: string, enabled = true): ReturnType<typeof useDocumentDetail> {
  return useDocumentDetail(id, enabled);
}
function useDocumentDetail(id: string, enabled: boolean) {
  return useQuery({
    queryKey: documentKeys.detail(id),
    queryFn: ({ signal }) => getDocument(id, signal),
    enabled,
    refetchInterval: (query) =>
      query.state.data && isProcessing(query.state.data.status) ? config.pollMs : false,
  });
}

export function useReprocessDocument(): ReturnType<typeof useReprocessMutation> {
  return useReprocessMutation();
}
function useReprocessMutation() {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: reprocessDocument,
    onSuccess: async (document) => {
      queries.setQueryData(documentKeys.detail(document.id), document);
      await queries.invalidateQueries({ queryKey: documentKeys.all });
    },
  });
}
