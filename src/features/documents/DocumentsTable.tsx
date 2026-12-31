// Lists invoice states and actions in a desktop table and a mobile card list.
import type { JSX } from "react";
import { Link } from "react-router";
import { isProcessing } from "../../shared/contract";
import type { InvoiceDocument } from "../../shared/api/types";
import { formatDate } from "../../shared/format";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Badge } from "../../shared/ui/Badge";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { useSession } from "../auth/session";

type Props = {
  documents: InvoiceDocument[];
  pendingId?: string;
  onPreview: (document: InvoiceDocument) => void;
  onReprocess: (id: string) => void;
  onReplace: (document: InvoiceDocument) => void;
};

export function DocumentsTable({ documents, ...actions }: Props): JSX.Element {
  return (
    <>
      <div className="table-scroll documents-desktop">
        <table className="documents-table">
          <caption className="sr-only">{ar.documents.list}</caption>
          <thead>
            <tr>
              <th scope="col">{ar.documents.filename}</th>
              <th scope="col">{ar.documents.status}</th>
              <th scope="col">{ar.documents.uploadedBy}</th>
              <th scope="col">{ar.documents.date}</th>
              <th scope="col">{ar.documents.actions}</th>
            </tr>
          </thead>
          <tbody>
            {documents.map((document) => (
              <tr key={document.id}>
                <th scope="row">
                  <DocumentName document={document} />
                </th>
                <td>
                  <DocumentState document={document} />
                </td>
                <td>{document.uploaded_by.display_name}</td>
                <td>
                  <DocumentDate document={document} />
                </td>
                <td>
                  <DocumentActions document={document} {...actions} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="documents-mobile" aria-label={ar.documents.list}>
        {documents.map((document) => (
          <li key={document.id}>
            <DocumentName document={document} />
            <div className="mobile-document-state">
              <DocumentState document={document} />
            </div>
            <span className="mobile-document-uploader">{document.uploaded_by.display_name}</span>
            <DocumentDate document={document} />
            <DocumentActions document={document} {...actions} />
          </li>
        ))}
      </ul>
    </>
  );
}

function DocumentName({ document }: { document: InvoiceDocument }): JSX.Element {
  return (
    <div className="document-name">
      <span className="document-icon">
        <Icon name="file" size={19} />
      </span>
      <span>
        <bdi>{document.filename}</bdi>
        {document.type === "contract" && (
          <small className="document-note">{ar.documents.contract}</small>
        )}
      </span>
    </div>
  );
}

function DocumentDate({ document }: { document: InvoiceDocument }): JSX.Element {
  return <time dateTime={document.created_at}>{formatDate(document.created_at)}</time>;
}

function DocumentState({ document }: { document: InvoiceDocument }): JSX.Element {
  const blocking = document.status === "needs_review" ? (document.flags_summary?.blocking ?? 0) : 0;
  return (
    <>
      <Badge status={document.status} />
      {document.failure_code && (
        <small className="document-note">{ar.errors[document.failure_code]}</small>
      )}
      {blocking > 0 && (
        <small className="document-note">
          {interpolate(ar.review.blocking, { count: blocking })}
        </small>
      )}
    </>
  );
}

type ActionProps = Omit<Props, "documents"> & { document: InvoiceDocument };
function DocumentActions({
  document,
  pendingId,
  onPreview,
  onReprocess,
  onReplace,
}: ActionProps): JSX.Element {
  const { hasPermission } = useSession();
  const reviewLabel =
    document.status === "needs_review"
      ? ar.documents.review
      : document.status === "failed"
        ? ar.documents.manual
        : ar.documents.inspect;
  return (
    <div className="table-actions">
      <Button
        variant="ghost"
        className="icon-button"
        title={ar.documents.showFile}
        aria-label={`${ar.documents.showFile} ${document.filename}`}
        onClick={() => onPreview(document)}
      >
        <Icon name="eye" size={18} />
      </Button>
      {document.type === "purchase_invoice" &&
        hasPermission("review_extractions") &&
        !isProcessing(document.status) && (
          <Link
            className={`button button--${document.status === "needs_review" ? "primary" : "secondary"} button--small`}
            to={`/documents/${encodeURIComponent(document.id)}/review`}
          >
            {reviewLabel}
          </Link>
        )}
      {hasPermission("upload_documents") &&
        document.type === "contract" &&
        document.status === "indexed" && (
          <Button className="button--small" onClick={() => onReplace(document)}>
            {ar.documents.replaceContract}
          </Button>
        )}
      {hasPermission("upload_documents") &&
        document.status === "failed" &&
        document.failure_code !== "NO_SEARCHABLE_TEXT" &&
        document.failure_code !== "CONTRACT_VERSION_CONFLICT" && (
          <Button
            className="button--small"
            disabled={pendingId !== undefined}
            onClick={() => onReprocess(document.id)}
          >
            <Icon name="refresh" size={15} />
            {pendingId === document.id ? ar.common.loading : ar.documents.reprocess}
          </Button>
        )}
    </div>
  );
}
