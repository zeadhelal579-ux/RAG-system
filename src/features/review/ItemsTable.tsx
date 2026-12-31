// Edits invoice line items with stable row identity through insertion and deletion.
import type { JSX } from "react";
import { ITEM_FIELDS } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import { EntityPicker } from "./EntityPicker";
import { FieldInput } from "./FieldInput";
import type { useReview } from "./useReview";

type Props = Pick<
  ReturnType<typeof useReview>,
  "draft" | "view" | "fields" | "editable" | "setItem" | "addItem" | "removeItem"
>;
export function ItemsTable({
  draft,
  view,
  fields,
  editable,
  setItem,
  addItem,
  removeItem,
}: Props): JSX.Element {
  return (
    <section className="review-card">
      <header className="review-card-heading">
        <span className="document-icon">
          <Icon name="package" size={17} />
        </span>
        <h2>{ar.review.items}</h2>
        {editable && (
          <Button className="button--small" onClick={addItem} disabled={draft.items.length >= 200}>
            <Icon name="plus" size={16} />
            {ar.review.addItem}
          </Button>
        )}
      </header>
      {fields.items && (
        <p className="field-error items-error" role="alert">
          {fields.items}
        </p>
      )}
      {draft.items.length ? (
        <ol className="item-list">
          {draft.items.map((item, index) => {
            const original = view.items[index]?.fields;
            const prefix = `items.${index}.`;
            return (
              <li key={item.key}>
                <fieldset className="line-item">
                  <legend>{interpolate(ar.review.item, { n: index + 1 })}</legend>
                  {editable && (
                    <Button
                      className="icon-button remove-item"
                      variant="ghost"
                      onClick={() => removeItem(item.key)}
                      aria-label={interpolate(ar.review.deleteItem, { n: index + 1 })}
                    >
                      <Icon name="trash" size={17} />
                    </Button>
                  )}
                  <div className="line-fields">
                    <div className="item-material">
                      <EntityPicker
                        kind="material"
                        label={ar.review.field.description}
                        valueText={item.description ?? ""}
                        valueId={item.material_id}
                        editable={editable}
                        field={original?.description}
                        error={fields[prefix + "description"] ?? fields[prefix + "material_id"]}
                        onTextChange={(description) =>
                          setItem(item.key, { description, material_id: null })
                        }
                        onSelect={(option) =>
                          setItem(item.key, {
                            material_id: option.id,
                            description: option.name,
                            unit: item.unit || option.unit || null,
                          })
                        }
                      />
                    </div>
                    {ITEM_FIELDS.filter((field) => field !== "description").map((field) => (
                      <FieldInput
                        key={field}
                        label={ar.review.field[field]}
                        kind={field === "unit" ? "text" : "decimal"}
                        value={item[field]}
                        field={original?.[field]}
                        error={fields[prefix + field]}
                        editable={editable}
                        onChange={(value) => setItem(item.key, { [field]: value })}
                      />
                    ))}
                  </div>
                </fieldset>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="review-empty">{ar.review.emptyItems}</p>
      )}
    </section>
  );
}
