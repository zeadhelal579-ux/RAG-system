// Hosts invoice upload, status filtering, paginated listing and original preview.
import { lazy, Suspense, useState } from "react";
import type { JSX } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";
import { useSession } from "../auth/session";
import { DOCUMENT_STATUSES } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import type { InvoiceDocument } from "../../shared/api/types";
import { Button } from "../../shared/ui/Button";
import { Drawer } from "../../shared/ui/Drawer";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";
import { DocumentsTable } from "./DocumentsTable";
import { UploadDropzone } from "./UploadDropzone";
import { useDocuments, useReprocessDocument } from "./useDocuments";

const FileViewer = lazy(() =>
  import("../review/FileViewer").then((module) => ({ default: module.FileViewer })),
);
const documentStatuses = DOCUMENT_STATUSES;

export function DocumentsPage(): JSX.Element {
  const { hasPermission } = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const pageValue = Number(params.get("page") ?? 1);
  const page = Number.isSafeInteger(pageValue) ? Math.max(1, Math.min(10000, pageValue)) : 1;
  const status = documentStatuses.find((value) => value === params.get("status"));
  const sort = params.get("sort") === "created_at" ? "created_at" : "-created_at";
  const listing = useDocuments({ page, status, sort });
  const reprocess = useReprocessDocument();
  const [preview, setPreview] = useState<InvoiceDocument>();
  const [replacement, setReplacement] = useState<InvoiceDocument>();
  const flash =
    location.state?.flash === "approved"
      ? ar.review.approved
      : location.state?.flash === "rejected"
        ? ar.review.rejected
        : undefined;
  const pages = Math.max(
    1,
    Math.ceil((listing.data?.total ?? 0) / (listing.data?.page_size || 20)),
  );

  function setFilter(key: string, value: string): void {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key !== "page") next.delete("page");
      return next;
    });
  }

  function showRecentDocuments(): void {
    setParams({});
  }

  return (
    <div className="documents-page">
      <header className="page-heading">
        <div>
          <h1>{ar.documents.title}</h1>
          <p>{ar.documents.descriptionWithContracts}</p>
        </div>
      </header>
      {flash && (
        <div className="notice notice--success" role="status">
          <Icon name="checkCircle" size={19} />
          {flash}
          <Button
            variant="ghost"
            className="icon-button"
            aria-label={ar.common.dismiss}
            onClick={() =>
              void navigate(location.pathname + location.search, { replace: true, state: null })
            }
          >
            <Icon name="x" size={16} />
          </Button>
        </div>
      )}
      {hasPermission("upload_documents") && (
        <UploadDropzone onContractUploaded={showRecentDocuments} />
      )}
      {reprocess.error && <StateMessage kind="error" error={reprocess.error} />}
      {reprocess.isSuccess && (
        <p role="status" className="notice notice--success">
          <Icon name="checkCircle" size={18} />
          {ar.documents.reprocessed}
        </p>
      )}
      <section className="list-panel">
        <header className="list-toolbar">
          <div className="list-title">
            <h2>{ar.documents.listWithContracts}</h2>
            {listing.data && (
              <span>{interpolate(ar.documents.items, { count: listing.data.total })}</span>
            )}
          </div>
          <div className="filters">
            <label>
              <Icon name="filter" size={17} />
              <select
                aria-label={ar.documents.filter}
                value={status ?? ""}
                onChange={(event) => setFilter("status", event.target.value)}
              >
                <option value="">{ar.documents.all}</option>
                {documentStatuses.map((value) => (
                  <option key={value} value={value}>
                    {ar.status[value]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <select
                aria-label={ar.documents.sort}
                value={sort}
                onChange={(event) => setFilter("sort", event.target.value)}
              >
                <option value="-created_at">{ar.documents.newest}</option>
                <option value="created_at">{ar.documents.oldest}</option>
              </select>
            </label>
          </div>
        </header>
        {listing.isPending ? (
          <StateMessage kind="loading" />
        ) : listing.error ? (
          <StateMessage kind="error" error={listing.error} retry={() => void listing.refetch()} />
        ) : listing.data.items.length ? (
          <DocumentsTable
            documents={listing.data.items}
            pendingId={reprocess.isPending ? reprocess.variables : undefined}
            onPreview={setPreview}
            onReprocess={reprocess.mutate}
            onReplace={setReplacement}
          />
        ) : (
          <StateMessage
            kind="empty"
            title={ar.documents.emptyWithContracts}
            body={
              status ? ar.documents.noMatchingDocuments : ar.documents.emptyWithContractsBody
            }
          />
        )}
        {(pages > 1 || page > 1) && (
          <nav className="pagination" aria-label={ar.documents.pagination}>
            <Button disabled={page <= 1} onClick={() => setFilter("page", String(page - 1))}>
              {ar.common.previous}
            </Button>
            <span>{interpolate(ar.documents.page, { page, pages })}</span>
            <Button disabled={page >= pages} onClick={() => setFilter("page", String(page + 1))}>
              {ar.common.next}
            </Button>
          </nav>
        )}
      </section>
      {preview && (
        <Drawer title={ar.review.file.title} onClose={() => setPreview(undefined)}>
          <Suspense fallback={<StateMessage kind="loading" />}>
            <FileViewer documentId={preview.id} filename={preview.filename} />
          </Suspense>
        </Drawer>
      )}
      {replacement && (
        <Drawer title={ar.documents.replaceContract} onClose={() => setReplacement(undefined)}>
          <UploadDropzone replaces={replacement} onContractUploaded={showRecentDocuments} />
        </Drawer>
      )}
    </div>
  );
}
