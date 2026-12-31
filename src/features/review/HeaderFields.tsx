// Renders the invoice header fields and supplier selection.
import type { JSX } from "react";
import { HEADER_FIELDS } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { Icon } from "../../shared/ui/Icon";
import { EntityPicker } from "./EntityPicker";
import { FieldInput } from "./FieldInput";
import type { useReview } from "./useReview";

type Props = Pick<
  ReturnType<typeof useReview>,
  "draft" | "view" | "fields" | "editable" | "setHeader" | "setSupplier"
>;
export function HeaderFields({
  draft,
  view,
  fields,
  editable,
  setHeader,
  setSupplier,
}: Props): JSX.Element {
  return (
    <section className="review-card">
      <header className="review-card-heading">
        <span className="document-icon">
          <Icon name="file" size={17} />
        </span>
        <h2>{ar.review.details}</h2>
      </header>
      <div className="header-fields">
        <div className="supplier-field">
          <EntityPicker
            kind="supplier"
            label={ar.review.field.supplier_name}
            valueText={draft.header.supplier_name ?? ""}
            valueId={draft.supplier_id}
            editable={editable}
            candidates={view.supplier.candidates}
            field={view.header.supplier_name}
            error={fields["header.supplier_name"] ?? fields.supplier_id}
            onSelect={(option) => setSupplier(option.id, option.name)}
            onTextChange={(name) => setSupplier(null, name)}
          />
        </div>
        {HEADER_FIELDS.filter((field) => field !== "supplier_name").map((field) => (
          <FieldInput
            key={field}
            label={ar.review.field[field]}
            kind={
              field === "invoice_date"
                ? "date"
                : field === "invoice_number"
                  ? "identifier"
                  : field === "currency"
                    ? "currency"
                    : "decimal"
            }
            value={draft.header[field]}
            field={view.header[field]}
            error={fields["header." + field]}
            editable={editable}
            onChange={(value) => setHeader(field, value)}
          />
        ))}
      </div>
    </section>
  );
}
