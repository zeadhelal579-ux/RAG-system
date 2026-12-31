// Serializes autosave and decisions so each mutation uses the latest known revision.
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, errorDetails } from "../../shared/api/client";
import type { ReviewItemUpdate, ReviewView } from "../../shared/api/types";
import type { FlagCode, HeaderField } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { documentKeys } from "../documents/api";
import { approveReview, getReview, rejectReview, reviewKey, saveReview } from "./api";
import { draftFromView, emptyItem, reviewUpdate } from "./reviewDraft";
import type { Draft } from "./reviewDraft";

type SaveState = "idle" | "dirty" | "saving" | "saved" | "error" | "conflict";
type EditorState = {
  view: ReviewView;
  draft: Draft;
  version: number;
  save: SaveState;
  acknowledged: Set<FlagCode>;
  fields: Record<string, string>;
  error?: unknown;
  decisionError?: unknown;
  conflictView?: ReviewView;
  deciding: boolean;
};
type Decision = { kind: "approve" } | { kind: "reject"; reason: string };
type Controller = EditorState & {
  warningCodes: FlagCode[];
  canApprove: boolean;
  editable: boolean;
  hasUnsaved: boolean;
  setHeader: (key: HeaderField, value: string | null) => void;
  setSupplier: (id: string | null, name: string) => void;
  setItem: (key: string, patch: Partial<ReviewItemUpdate>) => void;
  addItem: () => void;
  removeItem: (key: string) => void;
  flush: () => Promise<boolean>;
  flushDirty: () => void;
  shouldBlockNavigation: () => boolean;
  toggleAck: (code: FlagCode) => void;
  decide: (input: Decision) => Promise<boolean>;
  reloadConflict: () => Promise<void>;
  resolveConflict: (choice: "keep" | "discard") => void;
};
const debounceMs = 700;

export function useReview(initial: ReviewView): Controller {
  const id = initial.document_id;
  const queries = useQueryClient();
  const [editor, setEditor] = useState<EditorState>(() => ({
    view: initial,
    draft: draftFromView(initial),
    version: 0,
    save: "idle",
    acknowledged: new Set(),
    fields: {},
    deciding: false,
  }));
  const latest = useRef(editor);
  const lifetime = useRef<AbortController | null>(null);
  const pending = useRef<Promise<boolean> | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    return () => {
      lifetime.current = null;
      controller.abort();
    };
  }, []);

  function update(change: Partial<EditorState>): void {
    const next = { ...latest.current, ...change };
    latest.current = next;
    setEditor(next);
  }

  function edit(change: (draft: Draft) => Draft): void {
    const current = latest.current;
    if (!current.view.editable || current.deciding || current.save === "conflict") return;
    update({
      draft: change(current.draft),
      version: current.version + 1,
      save: current.save === "saving" ? "saving" : "dirty",
      error: undefined,
      fields: {},
      acknowledged: new Set(),
      decisionError: undefined,
    });
  }

  async function reloadConflict(): Promise<void> {
    const signal = lifetime.current?.signal;
    if (!signal || signal.aborted) return;
    try {
      const current = await getReview(id, signal);
      if (signal.aborted) return;
      queries.setQueryData(reviewKey(id), current);
      update({ conflictView: current });
    } catch (error) {
      if (!signal.aborted) update({ error });
    } finally {
      if (!signal.aborted) void queries.invalidateQueries({ queryKey: documentKeys.detail(id) });
    }
  }

  function resolveConflict(choice: "keep" | "discard"): void {
    const { conflictView, draft } = latest.current;
    if (!conflictView || (choice === "keep" && !conflictView.editable)) return;
    update({
      view: conflictView,
      conflictView: undefined,
      acknowledged: new Set(),
      fields: {},
      draft: choice === "keep" ? draft : draftFromView(conflictView),
      save: choice === "keep" ? "dirty" : "idle",
      version: latest.current.version + 1,
      error: undefined,
      decisionError: undefined,
    });
  }

  async function performSave(sent: EditorState, signal: AbortSignal): Promise<boolean> {
    try {
      const view = await saveReview(id, reviewUpdate(sent.draft, sent.view.revision), signal);
      if (signal.aborted) return false;
      const current = latest.current;
      const stillCurrent = current.version === sent.version;
      queries.setQueryData(reviewKey(id), view);
      update({
        view,
        save: stillCurrent ? "saved" : "dirty",
        fields: {},
        draft: stillCurrent ? draftFromView(view, sent.draft.items) : current.draft,
      });
      return true;
    } catch (error) {
      if (signal.aborted) return false;
      if (error instanceof ApiError && error.code === "STATE_CONFLICT") {
        update({ save: "conflict", error });
        await reloadConflict();
      } else {
        const newer = latest.current.version !== sent.version;
        update({ save: newer ? "dirty" : "error", error, fields: newer ? {} : fieldErrors(error) });
      }
      return false;
    }
  }

  function save(): Promise<boolean> {
    if (pending.current) return pending.current;
    const sent = latest.current;
    const signal = lifetime.current?.signal;
    if (!signal || signal.aborted || sent.save === "conflict") return Promise.resolve(false);
    if (sent.save !== "dirty" && sent.save !== "error") return Promise.resolve(true);
    update({ save: "saving", error: undefined });
    const operation = performSave(sent, signal).finally(() => {
      if (pending.current === operation) pending.current = null;
    });
    pending.current = operation;
    return operation;
  }

  async function flush(): Promise<boolean> {
    if (!(await save())) return false;
    while (latest.current.save === "dirty") {
      if (!(await save())) return false;
    }
    return latest.current.save === "saved" || latest.current.save === "idle";
  }

  const autosave = useEffectEvent(() => {
    void save();
  });
  useEffect(() => {
    if (editor.save !== "dirty" || editor.deciding) return;
    const timer = window.setTimeout(autosave, debounceMs);
    return () => window.clearTimeout(timer);
  }, [editor.save, editor.version, editor.deciding]);

  const hasUnsaved = isUncommitted(editor);
  useEffect(() => {
    if (!hasUnsaved) return;
    function warn(event: BeforeUnloadEvent): void {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasUnsaved]);

  async function decide(input: Decision): Promise<boolean> {
    const signal = lifetime.current?.signal;
    const current = latest.current;
    if (
      !signal ||
      signal.aborted ||
      current.deciding ||
      !current.view.editable ||
      current.save === "conflict"
    )
      return false;
    update({ deciding: true, decisionError: undefined });
    try {
      if (input.kind === "approve" && !(await flush())) return false;
      if (input.kind === "reject" && pending.current) await pending.current;
      const ready = latest.current;
      if (ready.save === "conflict") return false;
      const body = { expected_revision: ready.view.revision };
      const document =
        input.kind === "approve"
          ? (await approveReview(id, { ...body, acknowledge: [...ready.acknowledged] }, signal))
              .document
          : await rejectReview(id, { ...body, reason: input.reason.trim() }, signal);
      if (signal.aborted) return false;
      queries.setQueryData(documentKeys.detail(id), document);
      update({ save: "idle", view: { ...ready.view, status: document.status, editable: false } });
      void queries.invalidateQueries({ queryKey: documentKeys.all });
      void queries.invalidateQueries({ queryKey: reviewKey(id) });
      return true;
    } catch (error) {
      if (signal.aborted) return false;
      update({ decisionError: error });
      if (error instanceof ApiError && error.code === "STATE_CONFLICT") {
        update({ save: "conflict", error });
        await reloadConflict();
      }
      if (error instanceof ApiError && error.code === "APPROVAL_BLOCKED") {
        try {
          const view = await getReview(id, signal);
          if (!signal.aborted) {
            queries.setQueryData(reviewKey(id), view);
            if (view.revision !== latest.current.view.revision) {
              update({ save: "conflict", conflictView: view, acknowledged: new Set() });
            } else {
              update({ view, acknowledged: new Set() });
            }
          }
        } catch {
          if (!signal.aborted) void queries.invalidateQueries({ queryKey: reviewKey(id) });
        }
      }
      return false;
    } finally {
      if (!signal.aborted) update({ deciding: false });
    }
  }

  const warningCodes = [
    ...new Set(
      editor.view.validation.checks
        .filter((check) => !check.ok && check.severity === "warning")
        .map((check) => check.code),
    ),
  ];
  const editable = editor.view.editable && !editor.deciding && editor.save !== "conflict";
  const canApprove =
    editable &&
    (editor.save === "idle" || editor.save === "saved") &&
    editor.view.validation.blocking === 0 &&
    warningCodes.every((code) => editor.acknowledged.has(code));

  return {
    ...editor,
    warningCodes,
    canApprove,
    editable,
    hasUnsaved,
    setHeader: (key, value) =>
      edit((draft) => ({ ...draft, header: { ...draft.header, [key]: value } })),
    setSupplier: (supplier_id, name) =>
      edit((draft) => ({
        ...draft,
        supplier_id,
        header: { ...draft.header, supplier_name: name },
      })),
    setItem: (key, patch) =>
      edit((draft) => ({
        ...draft,
        items: draft.items.map((item) => (item.key === key ? { ...item, ...patch } : item)),
      })),
    addItem: () =>
      edit((draft) =>
        draft.items.length >= 200 ? draft : { ...draft, items: [...draft.items, emptyItem()] },
      ),
    removeItem: (key) =>
      edit((draft) => ({ ...draft, items: draft.items.filter((item) => item.key !== key) })),
    toggleAck: (code) => {
      const acknowledged = new Set(latest.current.acknowledged);
      if (acknowledged.has(code)) acknowledged.delete(code);
      else acknowledged.add(code);
      update({ acknowledged });
    },
    flush,
    flushDirty: () => {
      if (latest.current.save === "dirty") void save();
    },
    shouldBlockNavigation: () => isUncommitted(latest.current) || latest.current.deciding,
    decide,
    reloadConflict,
    resolveConflict,
  };
}

function isUncommitted(state: EditorState): boolean {
  return (
    state.save === "dirty" ||
    state.save === "saving" ||
    state.save === "error" ||
    state.save === "conflict"
  );
}

function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || error.code !== "VALIDATION_FAILED") return {};
  return Object.fromEntries(
    errorDetails(error.details).flatMap(({ field, issue }) => {
      if (typeof field !== "string") return [];
      const message =
        typeof issue === "string" && Object.hasOwn(ar.errors.field, issue)
          ? ar.errors.field[issue as keyof typeof ar.errors.field]
          : ar.errors.field.invalid;
      return [[field, message]];
    }),
  );
}
