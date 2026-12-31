// Queues invoices or contracts and shows upload feedback for each file.
import { useEffect, useRef, useState } from "react";
import type { DragEvent, JSX } from "react";
import { Link } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, errorDetails } from "../../shared/api/client";
import { config } from "../../shared/config";
import { ACCEPTED_MIME, DOCUMENT_TYPES } from "../../shared/contract";
import type { DocumentType } from "../../shared/contract";
import { formatSize } from "../../shared/format";
import { ar } from "../../shared/i18n/ar";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { useSession } from "../auth/session";
import { documentKeys, uploadDocument } from "./api";

type Entry = {
  id: string;
  file: File;
  kind: DocumentType;
  status: "queued" | "uploading" | "uploaded" | "error";
  error?: unknown;
  localError?: string;
};
type Props = {
  replaces?: { id: string; filename: string };
  onContractUploaded?: () => void;
};
export function UploadDropzone({ replaces, onContractUploaded }: Props): JSX.Element {
  const input = useRef<HTMLInputElement>(null);
  const pending = useRef<Entry[]>([]);
  const controller = useRef<AbortController | null>(null);
  const queries = useQueryClient();
  const { hasPermission } = useSession();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [kind, setKind] = useState<DocumentType>(replaces ? "contract" : "purchase_invoice");
  const [selectionError, setSelectionError] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [sampleState, setSampleState] = useState<"idle" | "loading" | "error">("idle");
  const dragDepth = useRef(0);
  const isContract = kind === "contract";
  const replacementQueued = Boolean(replaces && entries.some((entry) => entry.status !== "error"));

  useEffect(
    () => () => {
      pending.current = [];
      controller.current?.abort();
      controller.current = null;
    },
    [],
  );

  function update(id: string, patch: Partial<Entry>): void {
    setEntries((current) =>
      current.map((entry) => (entry.id === id ? { ...entry, ...patch } : entry)),
    );
  }

  async function drain(): Promise<void> {
    if (controller.current) return;
    const operation = new AbortController();
    controller.current = operation;
    try {
      while (pending.current.length && !operation.signal.aborted) {
        const entry = pending.current.shift();
        if (!entry) break;
        update(entry.id, { status: "uploading" });
        try {
          await uploadDocument(entry.file, {
            kind: entry.kind,
            supersedesId: replaces?.id,
            signal: operation.signal,
          });
          if (operation.signal.aborted) return;
          update(entry.id, { status: "uploaded" });
          void queries.invalidateQueries({ queryKey: documentKeys.all });
          if (entry.kind === "contract") onContractUploaded?.();
        } catch (error) {
          if (!operation.signal.aborted) update(entry.id, { status: "error", error });
        }
      }
    } finally {
      if (controller.current === operation) controller.current = null;
    }
  }

  function enqueue(files: FileList | File[]): void {
    if (replacementQueued) return;
    setSelectionError(Boolean(replaces && files.length > 1));
    if (replaces && files.length > 1) return;
    const added = Array.from(files, (file) => createEntry(file, kind));
    setEntries((current) => [...current, ...added]);
    pending.current.push(...added.filter((entry) => entry.status === "queued"));
    void drain();
  }

  function drop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    enqueue(event.dataTransfer.files);
  }

  async function downloadSample(): Promise<void> {
    setSampleState("loading");
    try {
      await (await import("../../demo/invoiceSample")).downloadDemoInvoice();
      setSampleState("idle");
    } catch {
      setSampleState("error");
    }
  }

  return (
    <section className="upload-section">
      {replaces && (
        <p className="upload-kind">
          <bdi>{replaces.filename}</bdi>
          <span className="muted">{ar.documents.replacement}</span>
        </p>
      )}
      {!replaces && (
        <label className="upload-kind">
          {ar.documents.kind}
          <select
            value={kind}
            onChange={(event) => {
              const value = DOCUMENT_TYPES.find((type) => type === event.target.value);
              if (value) setKind(value);
            }}
          >
            <option value="purchase_invoice">{ar.documents.invoice}</option>
            <option value="contract">{ar.documents.contract}</option>
          </select>
        </label>
      )}
      <div
        className={`upload-drop ${dragging ? "is-dragging" : ""}`}
        onDragOver={(event) => event.preventDefault()}
        onDragEnter={(event) => {
          event.preventDefault();
          if (event.dataTransfer.types.includes("Files")) {
            dragDepth.current++;
            setDragging(true);
          }
        }}
        onDragLeave={() => {
          dragDepth.current = Math.max(0, dragDepth.current - 1);
          if (!dragDepth.current) setDragging(false);
        }}
        onDrop={drop}
      >
        <span className="upload-mark">
          <Icon name="upload" size={25} />
        </span>
        <div>
          <h2>{isContract ? ar.documents.contractDrop : ar.documents.drop}</h2>
          <p>{isContract ? ar.documents.contractFormats : ar.documents.formats}</p>
        </div>
        <input
          ref={input}
          type="file"
          accept={
            isContract ? "application/pdf,.pdf" : ACCEPTED_MIME.join(",") + ",.pdf,.png,.jpg,.jpeg"
          }
          multiple={!replaces}
          hidden
          aria-label={isContract ? ar.documents.contract : ar.documents.fileInput}
          onChange={(event) => {
            if (event.currentTarget.files) enqueue(event.currentTarget.files);
            event.currentTarget.value = "";
          }}
        />
        {import.meta.env.MODE === "demo" &&
          (isContract ? (
            <a className="button button--secondary" href="/contracts/BAYAN-CU-2026-01.pdf" download>
              <Icon name="file" size={17} />
              {ar.documents.demoContractSample}
            </a>
          ) : (
            <Button disabled={sampleState === "loading"} onClick={() => void downloadSample()}>
              <Icon name="file" size={17} />
              {sampleState === "loading" ? ar.common.loading : ar.documents.demoSample}
            </Button>
          ))}
        <Button
          variant="primary"
          disabled={replacementQueued}
          onClick={() => input.current?.click()}
        >
          <Icon name="plus" size={17} />
          {ar.documents.choose}
        </Button>
      </div>
      {selectionError && (
        <p className="notice" role="alert">
          {ar.documents.oneReplacementFile}
        </p>
      )}
      {sampleState === "error" && (
        <p className="notice" role="alert">
          {ar.documents.demoSampleError}
        </p>
      )}
      {entries.length > 0 && (
        <div className="upload-results">
          <header>
            <strong>{ar.documents.results}</strong>
            <Button
              variant="ghost"
              onClick={() =>
                setEntries((current) =>
                  current.filter((item) => item.status === "queued" || item.status === "uploading"),
                )
              }
            >
              {ar.documents.clear}
            </Button>
          </header>
          <ul aria-label={ar.documents.fileQueue} aria-live="polite">
            {entries.map((entry) => {
              const failure = entry.error instanceof ApiError ? entry.error : undefined;
              const existing =
                failure?.code === "DUPLICATE_DOCUMENT"
                  ? errorDetails(failure.details)[0]?.existing_document_id
                  : null;
              return (
                <li key={entry.id}>
                  <Icon
                    name={
                      entry.status === "uploaded"
                        ? "checkCircle"
                        : entry.status === "error"
                          ? "alert"
                          : "file"
                    }
                    size={18}
                  />
                  <div>
                    <strong>
                      <bdi>{entry.file.name}</bdi>
                    </strong>
                    <small>{formatSize(entry.file.size)}</small>
                  </div>
                  <span>
                    {entry.status === "error"
                      ? (entry.localError ??
                        (failure ? ar.errors[failure.code] : ar.errors.INTERNAL_ERROR))
                      : ar.documents[entry.status]}
                  </span>
                  {typeof existing === "string" &&
                    entry.kind === "purchase_invoice" &&
                    hasPermission("review_extractions") && (
                      <Link to={`/documents/${encodeURIComponent(existing)}/review`}>
                        {ar.documents.duplicate}
                      </Link>
                    )}
                  {failure?.requestId && (
                    <small className="upload-request">
                      {ar.common.requestId} <bdi>{failure.requestId}</bdi>
                    </small>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </section>
  );
}

function createEntry(file: File, kind: DocumentType): Entry {
  const genericMime = !file.type || file.type === "application/octet-stream";
  const typeAllowed =
    kind === "contract"
      ? file.type === "application/pdf" || (genericMime && /\.pdf$/i.test(file.name))
      : ACCEPTED_MIME.some((type) => type === file.type) ||
        (genericMime && /\.(pdf|png|jpe?g)$/i.test(file.name));
  const localError =
    file.size === 0
      ? ar.documents.emptyFile
      : file.size > config.uploadMaxBytes
        ? ar.errors.FILE_TOO_LARGE
        : !typeAllowed
          ? kind === "contract"
            ? ar.documents.contractOnly
            : ar.errors.UNSUPPORTED_FILE_TYPE
          : undefined;
  return {
    id: crypto.randomUUID(),
    file,
    kind,
    status: localError ? "error" : "queued",
    localError,
  };
}
