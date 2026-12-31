// Shows blocking validation and lets reviewers acknowledge individual warnings.
import type { JSX } from "react";
import type { ReviewView } from "../../shared/api/types";
import type { FlagCode } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Icon } from "../../shared/ui/Icon";

type Props = {
  validation: ReviewView["validation"];
  warnings: FlagCode[];
  acknowledged: Set<FlagCode>;
  editable: boolean;
  onToggle: (code: FlagCode) => void;
};
export function ValidationSummary({
  validation,
  warnings,
  acknowledged,
  editable,
  onToggle,
}: Props): JSX.Element {
  const blocking = [
    ...new Set(
      validation.checks
        .filter((check) => !check.ok && check.severity === "blocking")
        .map((check) => check.code),
    ),
  ];
  const passed = validation.checks.filter((check) => check.ok);
  return (
    <section className="review-card validation-summary" aria-label={ar.review.validation}>
      <header className="review-card-heading">
        <span className="document-icon">
          <Icon name="shield" size={17} />
        </span>
        <h2>{ar.review.validation}</h2>
      </header>
      <div className="validation-content">
        <div className="validation-counts">
          <span>{interpolate(ar.review.blocking, { count: validation.blocking })}</span>
          <span>{interpolate(ar.review.warnings, { count: validation.warnings })}</span>
        </div>
        {!blocking.length && !warnings.length && (
          <p className="validation-clear">
            <Icon name="checkCircle" size={18} />
            {ar.review.clear}
          </p>
        )}
        {blocking.length > 0 && (
          <ul className="validation-blocking">
            {blocking.map((code) => (
              <li key={code}>
                <Icon name="alert" size={17} />
                {ar.flags[code]}
              </li>
            ))}
          </ul>
        )}
        {warnings.length > 0 && (
          <ul className="validation-warnings">
            {warnings.map((code) => (
              <li key={code}>
                <label>
                  {editable ? (
                    <input
                      type="checkbox"
                      checked={acknowledged.has(code)}
                      onChange={() => onToggle(code)}
                    />
                  ) : (
                    <Icon name="info" size={17} />
                  )}
                  {editable
                    ? interpolate(ar.review.ack, { warning: ar.flags[code] })
                    : ar.flags[code]}
                </label>
              </li>
            ))}
          </ul>
        )}
        {passed.length > 0 && (
          <details className="passed-checks">
            <summary>{interpolate(ar.review.passed, { count: passed.length })}</summary>
            <ul>
              {passed.map((check, index) => (
                <li key={check.code + index}>
                  <Icon name="check" size={15} />
                  {ar.checks[check.code]}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </section>
  );
}
