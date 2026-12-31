// Translates server review snapshots to stable editable rows and request bodies.
import { HEADER_FIELDS, ITEM_FIELDS } from "../../shared/contract";
import type { HeaderField, ItemField } from "../../shared/contract";
import type { ReviewItemUpdate, ReviewUpdate, ReviewView } from "../../shared/api/types";

export type DraftItem = ReviewItemUpdate & { key: string };
export type Draft = Omit<ReviewUpdate, "items" | "expected_revision"> & { items: DraftItem[] };

export function draftFromView(view: ReviewView, existing: DraftItem[] = []): Draft {
  const header = mapFields(HEADER_FIELDS, (key) => view.header[key].value);
  const items = view.items.map((item, index) => ({
    ...mapFields(ITEM_FIELDS, (key) => item.fields[key].value),
    material_id: item.material_id,
    key: existing[index]?.key ?? crypto.randomUUID(),
  }));
  return { header, supplier_id: view.supplier.id, items };
}

export function emptyItem(): DraftItem {
  return { ...mapFields(ITEM_FIELDS, () => null), material_id: null, key: crypto.randomUUID() };
}

export function reviewUpdate(draft: Draft, revision: number): ReviewUpdate {
  return {
    expected_revision: revision,
    supplier_id: draft.supplier_id,
    header: mapFields(HEADER_FIELDS, (key: HeaderField) => clean(draft.header[key])),
    items: draft.items.map((item) => ({
      ...mapFields(ITEM_FIELDS, (key: ItemField) => clean(item[key])),
      description: clean(item.description) ?? "",
      quantity: clean(item.quantity) ?? "",
      unit_price: clean(item.unit_price) ?? "",
      material_id: item.material_id,
    })),
  };
}

export function mapFields<const K extends string, V>(
  fields: readonly K[],
  getValue: (field: K) => V,
): Record<K, V> {
  // Each field in K is written exactly once.
  return Object.fromEntries(fields.map((field) => [field, getValue(field)])) as Record<K, V>;
}

function clean(value: string | null): string | null {
  return value?.trim() || null;
}
