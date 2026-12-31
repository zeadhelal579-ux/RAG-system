// Compares server and local field values before the reviewer resolves a stale revision.
import type { JSX } from "react";
import type { ReviewView } from "../../shared/api/types";
import { HEADER_FIELDS, ITEM_FIELDS } from "../../shared/contract";
import { ar } from "../../shared/i18n/ar";
import { interpolate } from "../../shared/i18n";
import { Button } from "../../shared/ui/Button";
import { Icon } from "../../shared/ui/Icon";
import type { Draft } from "./reviewDraft";

type Props = {
  latest?: ReviewView;
  draft: Draft;
  onReload: () => void;
  onResolve: (choice: "keep" | "discard") => void;
};
type Row = { key: string; label: string; current?: string | null; local?: string | null };
export function ConflictComparison({ latest, draft, onReload, onResolve }: Props): JSX.Element {
  const rows = latest ? comparisonRows(latest, draft) : [];

  return (
    <section className="conflict-panel" aria-label={ar.review.comparison}>
      <p role="alert">
        <Icon name="alert" size={19} />
        {ar.review.conflicts}
      </p>
      {latest ? (
        <>
          {rows.length > 0 && (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">{ar.review.comparison}</th>
                    <th scope="col">{ar.review.changed}</th>
                    <th scope="col">{ar.review.yours}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.key}>
                      <th scope="row">{row.label}</th>
                      <td>
                        <bdi>{row.current || ar.common.none}</bdi>
                      </td>
                      <td>
                        <bdi>{row.local || ar.common.none}</bdi>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="decision-actions">
            <Button onClick={() => onResolve("discard")}>{ar.review.discard}</Button>
            {latest.editable && (
              <Button variant="primary" onClick={() => onResolve("keep")}>
                {ar.review.keep}
              </Button>
            )}
          </div>
        </>
      ) : (
        <Button onClick={onReload}>{ar.common.retry}</Button>
      )}
    </section>
  );
}

function comparisonRows(latest: ReviewView, draft: Draft): Row[] {
  const rows: Row[] = HEADER_FIELDS.map((key) => ({
    key,
    label: ar.review.field[key],
    current: latest.header[key].value,
    local: draft.header[key],
  }));
  const selection = (id: string | null | undefined, name: string | null | undefined): string =>
    id ? `${name ?? ""} · ${ar.review.selectedEntity}` : ar.review.newEntityValue;
  if (latest.supplier.id !== draft.supplier_id)
    rows.push({
      key: "supplier-selection",
      label: ar.review.supplierSelection,
      current: selection(latest.supplier.id, latest.header.supplier_name.value),
      local: selection(draft.supplier_id, draft.header.supplier_name),
    });
  const items = Array.from({ length: Math.max(latest.items.length, draft.items.length) }).flatMap(
    (_, index): Row[] => {
      const current = latest.items[index];
      const local = draft.items[index];
      const label = interpolate(ar.review.item, { n: index + 1 });
      const fields: Row[] = ITEM_FIELDS.map((key) => ({
        key: `${index}-${key}`,
        label: `${label} · ${ar.review.field[key]}`,
        current: current?.fields[key].value,
        local: local?.[key],
      }));
      if (current?.material_id !== local?.material_id)
        fields.push({
          key: `${index}-id`,
          label: `${label} · ${ar.review.materialSelection}`,
          current: selection(current?.material_id, current?.fields.description.value),
          local: selection(local?.material_id, local?.description),
        });
      return fields;
    },
  );
  return [...rows, ...items].filter((row) => (row.current || null) !== (row.local || null));
}
