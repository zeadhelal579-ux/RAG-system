// Loads the invoice review and composes original preview, edits, checks, and approval.
import type { FocusEvent, JSX } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useBlocker, useNavigate, useParams } from "react-router";
import { ApiError, errorDetails } from "../../shared/api/client";
import { config } from "../../shared/config";
import { isProcessing } from "../../shared/contract";
import type { InvoiceDocument, ReviewView } from "../../shared/api/types";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { formatMoney } from "../../shared/format";
import { Badge } from "../../shared/ui/Badge";
import { Button } from "../../shared/ui/Button";
import { Drawer } from "../../shared/ui/Drawer";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";
import { useSession } from "../auth/session";
import { useDocument } from "../documents/useDocuments";
import { ActionBar } from "./ActionBar";
import { ConflictComparison } from "./ConflictComparison";
import { FileViewer } from "./FileViewer";
import { HeaderFields } from "./HeaderFields";
import { ItemsTable } from "./ItemsTable";
import { ValidationSummary } from "./ValidationSummary";
import { getReview, reviewKey } from "./api";
import { useReview } from "./useReview";

export function ReviewPage(): JSX.Element {
  const { document_id: id = "" } = useParams();
  const session = useSession();
  const canViewFile = session.hasPermission("view_documents");
  const document = useDocument(id, canViewFile);
  const processing = document.data && isProcessing(document.data.status);
  const query = useQuery({
    queryKey: reviewKey(id),
    queryFn: ({ signal }) => getReview(id, signal),
    enabled: Boolean(id) && !processing,
    refetchInterval: (query) => (isProcessingConflict(query.state.error) ? config.pollMs : false),
  });

  if (processing || isProcessingConflict(query.error))
    return (
      <ReviewState>
        <StateMessage kind="loading" title={ar.review.processing} />
      </ReviewState>
    );
  if (query.isPending)
    return (
      <ReviewState>
        <StateMessage kind="loading" />
      </ReviewState>
    );
  if (query.error)
    return (
      <ReviewState>
        <StateMessage kind="error" error={query.error} retry={() => void query.refetch()} />
      </ReviewState>
    );
  return <ReviewEditor key={id} initial={query.data} document={document.data} />;
}

function ReviewState({ children }: { children: JSX.Element }): JSX.Element {
  return (
    <div className="review-page">
      <header className="page-heading">
        <div>
          <BackLink />
          <h1>{ar.review.title}</h1>
        </div>
      </header>
      {children}
    </div>
  );
}

function ReviewEditor({
  initial,
  document,
}: {
  initial: ReviewView;
  document?: InvoiceDocument;
}): JSX.Element {
  const review = useReview(initial);
  const navigate = useNavigate();
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      currentLocation.pathname !== nextLocation.pathname && review.shouldBlockNavigation(),
  );
  const { hasPermission } = useSession();
  const canViewFile = hasPermission("view_documents");
  const { view, draft } = review;
  const filename = document?.filename;
  const decisionSummary = interpolate(ar.review.approvalSummary, {
    ref: draft.header.invoice_number || ar.common.none,
    supplier: draft.header.supplier_name || ar.common.none,
    total: draft.header.total_amount
      ? formatMoney(draft.header.total_amount, draft.header.currency || "EGP")
      : ar.common.none,
  });
  const disabledReason = review.hasUnsaved
    ? ar.review.waitForSave
    : view.validation.blocking > 0
      ? ar.review.blocked
      : ar.review.acknowledge;

  function flushOnBlur(event: FocusEvent<HTMLElement>): void {
    if (
      event.target instanceof HTMLInputElement &&
      event.target.type !== "checkbox" &&
      !(
        event.relatedTarget instanceof HTMLElement && event.relatedTarget.closest(".entity-picker")
      ) &&
      !event.target.closest(".entity-picker")
    )
      review.flushDirty();
  }

  return (
    <div className="review-page">
      <header className="page-heading review-heading">
        <div>
          <BackLink />
          <h1>{ar.review.title}</h1>
          <p>{filename ? <bdi>{filename}</bdi> : ar.review.description}</p>
        </div>
        <div className="review-heading-meta">
          <Badge status={view.status} />
          <span className="save-indicator" role="status">
            <i />
            {ar.review.save[review.save]}
          </span>
          {review.editable && (review.save === "dirty" || review.save === "error") && (
            <Button onClick={() => void review.flush()}>{ar.review.saveNow}</Button>
          )}
        </div>
      </header>
      {view.manual_entry && view.editable && (
        <p className="notice">
          <Icon name="info" size={19} />
          {ar.review.manual}
        </p>
      )}
      {!view.editable && (
        <p className="notice">
          <Icon name="info" size={19} />
          {ar.review.readOnly}
        </p>
      )}
      {view.duplicate_of && (
        <p className="notice">
          <Icon name="alert" size={19} />
          {interpolate(ar.review.duplicate, { ref: view.duplicate_of.po_number })}
        </p>
      )}
      {review.save === "conflict" && (
        <ConflictComparison
          latest={review.conflictView}
          draft={draft}
          onReload={() => void review.reloadConflict()}
          onResolve={review.resolveConflict}
        />
      )}
      {review.save === "error" && (
        <StateMessage kind="error" error={review.error} retry={() => void review.flush()} />
      )}
      <div className="review-grid">
        <div className="review-form" onBlur={flushOnBlur}>
          <HeaderFields {...review} />
          <ItemsTable {...review} />
        </div>
        <aside className="review-original">
          <details className="review-card preview-card" open>
            <summary>
              <span className="document-icon">
                <Icon name="eye" size={17} />
              </span>
              {ar.review.file.title}
            </summary>
            {canViewFile ? (
              <FileViewer documentId={view.document_id} filename={filename ?? ar.review.title} />
            ) : (
              <StateMessage kind="empty" title={ar.review.file.restricted} />
            )}
          </details>
        </aside>
        <ValidationSummary
          validation={view.validation}
          warnings={review.warningCodes}
          acknowledged={review.acknowledged}
          editable={review.editable}
          onToggle={review.toggleAck}
        />
      </div>
      {view.editable && (
        <ActionBar
          canApprove={review.canApprove}
          canReject={review.editable}
          deciding={review.deciding}
          disabledReason={disabledReason}
          summary={decisionSummary}
          error={review.decisionError}
          onDecision={async (input) => {
            const success = await review.decide(input);
            if (success)
              void navigate(canViewFile ? "/documents" : "/", {
                state: { flash: input.kind === "approve" ? "approved" : "rejected" },
              });
            return success;
          }}
        />
      )}
      {blocker.state === "blocked" && (
        <Drawer title={ar.review.leaveTitle} onClose={blocker.reset}>
          <p>{ar.review.leave}</p>
          <div className="decision-actions">
            <Button onClick={blocker.reset}>{ar.common.cancel}</Button>
            <Button variant="danger" onClick={blocker.proceed}>
              {ar.review.leaveAnyway}
            </Button>
          </div>
        </Drawer>
      )}
    </div>
  );
}

function BackLink(): JSX.Element {
  const { hasPermission } = useSession();
  const canViewFile = hasPermission("view_documents");
  return (
    <Link className="back-link" to={canViewFile ? "/documents" : "/"}>
      <Icon name="chevron" size={17} />
      {canViewFile ? ar.review.back : ar.common.home}
    </Link>
  );
}

function isProcessingConflict(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.code === "STATE_CONFLICT" &&
    errorDetails(error.details).some(
      ({ current_status }) => current_status === "uploaded" || current_status === "extracting",
    )
  );
}
