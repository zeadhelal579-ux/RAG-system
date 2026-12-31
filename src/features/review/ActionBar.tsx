// Confirms approval or rejection and surfaces server decision feedback.
import { useState } from "react";
import type { JSX } from "react";
import { ApiError, errorDetails } from "../../shared/api/client";
import { isFlag } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { Button } from "../../shared/ui/Button";
import { Drawer } from "../../shared/ui/Drawer";
import { Icon } from "../../shared/ui/Icon";
import { StateMessage } from "../../shared/ui/StateMessage";

type Decision = { kind: "approve" } | { kind: "reject"; reason: string };
type Props = {
  canApprove: boolean;
  canReject: boolean;
  deciding: boolean;
  disabledReason: string;
  summary: string;
  error?: unknown;
  onDecision: (decision: Decision) => Promise<boolean>;
};
export function ActionBar({
  canApprove,
  canReject,
  deciding,
  disabledReason,
  summary,
  error,
  onDecision,
}: Props): JSX.Element {
  const [confirmation, setConfirmation] = useState<Decision>();
  const detail =
    error instanceof ApiError && error.code === "APPROVAL_BLOCKED"
      ? errorDetails(error.details)[0]
      : undefined;
  const flags = [detail?.blocking, detail?.unacknowledged].flatMap((value) =>
    Array.isArray(value) ? value.filter(isFlag) : [],
  );

  async function confirm(): Promise<void> {
    if (!confirmation || deciding) return;
    if (await onDecision(confirmation)) setConfirmation(undefined);
  }

  return (
    <section className="action-bar" aria-label={ar.review.decision}>
      {error !== undefined && (
        <StateMessage kind="error" error={error}>
          {flags.length > 0 && (
            <ul>
              {[...new Set(flags)].map((code) => (
                <li key={code}>{ar.flags[code]}</li>
              ))}
            </ul>
          )}
        </StateMessage>
      )}
      <div className="action-bar-row">
        <span>{!canApprove ? disabledReason : ar.review.decision}</span>
        <div>
          <Button
            variant="danger"
            disabled={!canReject || deciding}
            onClick={() => setConfirmation({ kind: "reject", reason: "" })}
          >
            {ar.review.reject}
          </Button>
          <Button
            variant="primary"
            disabled={!canApprove || deciding}
            onClick={() => setConfirmation({ kind: "approve" })}
          >
            <Icon name="check" size={17} />
            {ar.review.approve}
          </Button>
        </div>
      </div>
      {confirmation && (
        <Drawer
          title={
            confirmation.kind === "approve" ? ar.review.confirmApprove : ar.review.confirmReject
          }
          onClose={() => {
            if (!deciding) setConfirmation(undefined);
          }}
        >
          <div className="decision-body">
            {confirmation.kind === "approve" ? (
              <p>{summary}</p>
            ) : (
              <label className="review-field">
                {ar.review.reason}
                <textarea
                  value={confirmation.reason}
                  maxLength={500}
                  rows={4}
                  disabled={deciding}
                  placeholder={ar.review.reasonPlaceholder}
                  onChange={(event) =>
                    setConfirmation({ kind: "reject", reason: event.currentTarget.value })
                  }
                />
                <small>
                  <bdi>{confirmation.reason.length} / 500</bdi>
                </small>
              </label>
            )}
            {error !== undefined && <StateMessage kind="error" error={error} />}
            <div className="decision-actions">
              <Button disabled={deciding} onClick={() => setConfirmation(undefined)}>
                {ar.common.cancel}
              </Button>
              <Button
                variant={confirmation.kind === "approve" ? "primary" : "danger"}
                disabled={
                  deciding ||
                  (confirmation.kind === "approve"
                    ? !canApprove
                    : !canReject || !confirmation.reason.trim())
                }
                onClick={() => void confirm()}
              >
                {deciding
                  ? ar.review.deciding
                  : confirmation.kind === "approve"
                    ? ar.review.confirmApprove
                    : ar.review.confirmReject}
              </Button>
            </div>
          </div>
        </Drawer>
      )}
    </section>
  );
}
