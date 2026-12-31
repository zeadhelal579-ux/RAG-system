// Shows one editable field, extraction provenance and validation feedback.
import { useId } from "react";
import type { JSX } from "react";
import { FLAG_SEVERITY } from "../../shared/contract";
import type { ReviewField } from "../../shared/api/types";
import { ar } from "../../shared/i18n/ar";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";

type Props = {
  label: string;
  value: string | null;
  field?: ReviewField;
  error?: string;
  editable: boolean;
  kind?: "text" | "date" | "decimal" | "currency" | "identifier";
  onChange: (value: string | null) => void;
};
export function FieldInput({
  label,
  value,
  field,
  error,
  editable,
  kind = "text",
  onChange,
}: Props): JSX.Element {
  const id = useId();
  const flags = field?.flags ?? [];
  const blocking = Boolean(error) || flags.some((flag) => FLAG_SEVERITY[flag] === "blocking");
  const original = field?.original;
  const changed = original != null && original !== value;
  const isDate = kind === "date" && (!value || isValidDate(value));
  return (
    <div
      className={`review-field ${blocking ? "review-field--blocking" : flags.length ? "review-field--warning" : ""}`}
    >
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type={isDate ? "date" : "text"}
        dir={kind === "text" ? "auto" : "ltr"}
        value={value ?? ""}
        readOnly={!editable}
        inputMode={kind === "decimal" ? "decimal" : undefined}
        maxLength={kind === "currency" ? 3 : 250}
        aria-invalid={blocking}
        aria-describedby={error || flags.length || changed ? id + "-feedback" : undefined}
        onChange={(event) =>
          onChange(
            kind === "currency"
              ? event.currentTarget.value.toUpperCase()
              : event.currentTarget.value,
          )
        }
      />
      {(error || flags.length > 0 || changed) && (
        <div id={id + "-feedback"} className="field-feedback">
          {error && (
            <small className="field-error">
              <Icon name="alert" size={14} />
              {error}
            </small>
          )}
          {flags.map((flag) => (
            <small className={`field-${FLAG_SEVERITY[flag]}`} key={flag}>
              <Icon name="alert" size={14} />
              {ar.flags[flag]}
            </small>
          ))}
          {changed && (
            <small className="original-value">
              {ar.review.original} <bdi>{original}</bdi>
              {editable && (
                <Button variant="ghost" onClick={() => onChange(original)}>
                  {ar.review.restore}
                </Button>
              )}
            </small>
          )}
        </div>
      )}
    </div>
  );
}

function isValidDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(value + "T00:00:00Z");
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}
