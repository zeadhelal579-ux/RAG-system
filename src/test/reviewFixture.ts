// Builds a review snapshot with configurable total, revision and blocking state for tests.
import { FLAG_SEVERITY, HEADER_FIELDS, ITEM_FIELDS } from "../shared/contract";
import type { FlagCode } from "../shared/contract";
import type { ReviewField, ReviewView } from "../shared/api/types";
import { mapFields } from "../features/review/reviewDraft";

export function reviewFixture(
  options: { total?: string; revision?: number; blocking?: boolean } = {},
): ReviewView {
  const { total = "72590.00", revision = 3, blocking = true } = options;
  const header = {
    supplier_name: "أحمد حسن",
    invoice_number: "2026-0448",
    invoice_date: "2026-11-18",
    currency: "EGP",
    tax_amount: null,
    discount_amount: null,
    total_amount: total,
    paid_amount: "40000.00",
  };
  const line = {
    description: "نحاس أحمر",
    quantity: "250",
    unit: "kg",
    unit_price: "290.00",
    line_total: null,
  };
  const code: FlagCode = "SUM_MISMATCH";
  const field = (value: string | null, flags: FlagCode[] = []): ReviewField => ({
    value,
    original: value,
    flags,
  });
  return {
    document_id: "doc-1",
    status: "needs_review",
    revision,
    editable: true,
    manual_entry: false,
    header: mapFields(HEADER_FIELDS, (key) =>
      key === "total_amount"
        ? { value: total, original: "72590.00", flags: blocking ? [code] : [] }
        : field(header[key]),
    ),
    supplier: { id: "supplier-1", candidates: [] },
    items: [
      {
        index: 0,
        material_id: "material-1",
        fields: mapFields(ITEM_FIELDS, (key) => field(line[key])),
      },
    ],
    validation: {
      blocking: blocking ? 1 : 0,
      warnings: 0,
      checks: [{ code, severity: FLAG_SEVERITY[code], ok: !blocking }],
    },
    duplicate_of: null,
  };
}
