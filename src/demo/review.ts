// Simulates review revision, validation, and approval rules for the fictional demo.
import type { PurchaseOrder, ReviewField, ReviewItemUpdate, ReviewView } from "../shared/api/types";
import { FLAG_SEVERITY, HEADER_FIELDS, isFlag, ITEM_FIELDS } from "../shared/contract";
import type { FlagCode, HeaderField, ItemField } from "../shared/contract";
import { integer, nullable, object, record, text, array, fields } from "../shared/api/decode";
import { decimalText, printable, scaled } from "./decimal";
import { DemoProblem } from "./problem";
import type { DemoInvoice, DemoTenant, InvoiceFields } from "./store";

const draftSchema = object({
  expected_revision: integer,
  header: fields(HEADER_FIELDS, nullable(text)),
  supplier_id: nullable(text),
  items: array(
    object({
      material_id: nullable(text),
      description: nullable(text),
      quantity: nullable(text),
      unit: nullable(text),
      unit_price: nullable(text),
      line_total: nullable(text),
    }),
  ),
});
const optionalMoney = ["tax_amount", "discount_amount", "paid_amount"] as const;
const moneyKeys = [...optionalMoney, "total_amount"] as const;
const approvalSchema = object({ expected_revision: integer, acknowledge: array(text) });
const rejectionSchema = object({ expected_revision: integer, reason: text });
const documentEditable = new Set(["needs_review", "failed"]);

export function searchKey(value: string): string {
  return value
    .normalize("NFKC")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .trim()
    .toLowerCase();
}

export function reviewView(invoice: DemoInvoice, tenant: DemoTenant): ReviewView {
  const { document, values, original } = invoice;
  if (document.status === "uploaded" || document.status === "extracting") conflict(invoice);
  const candidates = values.supplier_id
    ? []
    : supplierMatches(tenant, values.header.supplier_name ?? "");
  const validation = validateInvoice(invoice, tenant, candidates);
  const check = (field: string, value: string | null, prior: string | null): ReviewField => ({
    value,
    original: prior,
    flags: validation.byField.get(field) ?? [],
  });
  return {
    document_id: document.id,
    status: document.status,
    revision: invoice.revision,
    editable: documentEditable.has(document.status),
    manual_entry: original === null,
    header: mapFields(HEADER_FIELDS, (key) =>
      check(key, values.header[key], original?.header[key] ?? null),
    ),
    supplier: {
      id: values.supplier_id,
      candidates: candidates.map(({ id, name }) => ({ id, name })),
    },
    items: values.items.map((item, index) => ({
      index,
      material_id: item.material_id,
      fields: mapFields(ITEM_FIELDS, (key) =>
        check(index + "." + key, item[key], original?.items[index]?.[key] ?? null),
      ),
    })),
    validation: {
      blocking: validation.failed.filter((entry) => entry.severity === "blocking").length,
      warnings: validation.failed.filter((entry) => entry.severity === "warning").length,
      checks: Object.keys(FLAG_SEVERITY)
        .filter(isFlag)
        .map((code) => ({
          code,
          severity: FLAG_SEVERITY[code],
          ok: !validation.failed.some((entry) => entry.code === code),
        })),
    },
    duplicate_of: validation.duplicate
      ? { purchase_order_id: validation.duplicate.id, po_number: validation.duplicate.po_number }
      : null,
  };
}

export function updateReview(invoice: DemoInvoice, tenant: DemoTenant, body: unknown): ReviewView {
  const { expected_revision, ...values } = decodeBody(body, draftSchema);
  checkRevision(invoice, expected_revision);
  const errors = invalidFields(values, invoice.values, tenant);
  if (errors.length) throw new DemoProblem("VALIDATION_FAILED", errors);
  normalizeValues(values);
  if (JSON.stringify(values) !== JSON.stringify(invoice.values)) {
    invoice.values = values;
    invoice.revision++;
    invoice.document.updated_at = new Date().toISOString();
  }
  const view = reviewView(invoice, tenant);
  invoice.document.flags_summary = {
    blocking: view.validation.blocking,
    warnings: view.validation.warnings,
  };
  return view;
}

export function approveInvoice(
  invoice: DemoInvoice,
  tenant: DemoTenant,
  body: unknown,
): { document: DemoInvoice["document"]; purchase_order: PurchaseOrder } {
  const { expected_revision, acknowledge } = decodeBody(body, approvalSchema);
  checkRevision(invoice, expected_revision);
  if (acknowledge.some((flag) => !isFlag(flag) || FLAG_SEVERITY[flag] !== "warning"))
    throw new DemoProblem("VALIDATION_FAILED");
  const { validation } = reviewView(invoice, tenant);
  const blocking = validation.checks
    .filter(({ ok, severity }) => !ok && severity === "blocking")
    .map(({ code }) => code);
  const unacknowledged = validation.checks
    .filter(
      ({ ok, severity, code }) => !ok && severity === "warning" && !acknowledge.includes(code),
    )
    .map(({ code }) => code);
  if (blocking.length || unacknowledged.length)
    throw new DemoProblem("APPROVAL_BLOCKED", [{ blocking, unacknowledged }]);
  const purchase_order = createOrder(invoice, tenant);
  tenant.orders.push(purchase_order);
  invoice.document.purchase_order_id = purchase_order.id;
  finish(invoice, "approved");
  return { document: invoice.document, purchase_order };
}

export function rejectInvoice(invoice: DemoInvoice, body: unknown): DemoInvoice["document"] {
  const { expected_revision, reason } = decodeBody(body, rejectionSchema);
  checkRevision(invoice, expected_revision);
  if (reason.trim().length < 1 || reason.trim().length > 500) {
    throw new DemoProblem("VALIDATION_FAILED", [{ field: "reason", issue: "required" }]);
  }
  invoice.rejectionReason = reason.trim();
  finish(invoice, "rejected");
  return invoice.document;
}

function finish(invoice: DemoInvoice, status: "approved" | "rejected"): void {
  invoice.revision++;
  invoice.document.status = status;
  invoice.document.updated_at = new Date().toISOString();
  invoice.document.failure_code = null;
}

function checkRevision(invoice: DemoInvoice, revision: number): void {
  if (!documentEditable.has(invoice.document.status) || invoice.revision !== revision)
    conflict(invoice);
}

function conflict(invoice: DemoInvoice): never {
  throw new DemoProblem("STATE_CONFLICT", [
    { current_status: invoice.document.status, current_revision: invoice.revision },
  ]);
}

function validateInvoice(
  invoice: DemoInvoice,
  tenant: DemoTenant,
  candidates: DemoTenant["suppliers"],
) {
  const { values, document } = invoice;
  const codes = new Map<string, FlagCode[]>();
  const failed: { code: FlagCode; severity: "warning" | "blocking" }[] = [];
  function flag(field: string, code: FlagCode): void {
    codes.set(field, [...(codes.get(field) ?? []), code]);
    failed.push({ code, severity: FLAG_SEVERITY[code] });
  }
  const { header, items } = values;
  for (const key of [
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "currency",
    "total_amount",
  ] as const) {
    if (!header[key]) flag(key, "FIELD_MISSING");
  }
  if (!items.length) flag("items", "FIELD_MISSING");
  if (header.invoice_date && !validDate(header.invoice_date)) flag("invoice_date", "DATE_INVALID");
  if (
    header.invoice_date &&
    validDate(header.invoice_date) &&
    header.invoice_date >
      new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo" }).format(new Date())
  )
    flag("invoice_date", "DATE_FUTURE");
  if (header.currency && header.currency !== "EGP") flag("currency", "CURRENCY_UNSUPPORTED");
  if (header.supplier_name && !values.supplier_id) {
    if (candidates.length > 1) flag("supplier_name", "SUPPLIER_AMBIGUOUS");
    else flag("supplier_name", "SUPPLIER_UNKNOWN");
  }
  const total = scaled(header.total_amount, 2);
  const paid = scaled(header.paid_amount, 2);
  if (header.total_amount && total === null) flag("total_amount", "SUM_MISMATCH");
  if (paid !== null && total !== null && paid > total) flag("paid_amount", "PAID_EXCEEDS_TOTAL");

  let sum = 0n;
  let complete = items.length > 0;
  for (const [index, item] of items.entries()) {
    for (const key of ["description", "quantity", "unit_price"] as const)
      if (!item[key]) flag(index + "." + key, "FIELD_MISSING");
    const amount = itemAmount(item);
    if (amount === null) complete = false;
    else sum += amount;
    const line = scaled(item.line_total, 2);
    if (amount !== null && line !== null && absolute(amount - line) > 1n)
      flag(index + ".line_total", "LINE_TOTAL_MISMATCH");
    if (item.description && !item.material_id) flag(index + ".description", "MATERIAL_UNKNOWN");
    const material = tenant.materials.find(({ id }) => id === item.material_id);
    if (item.unit && material && searchKey(item.unit) !== searchKey(material.unit))
      flag(index + ".unit", "UNIT_MISMATCH");
  }
  if (complete && total !== null) {
    const expected =
      sum + (scaled(header.tax_amount, 2) ?? 0n) - (scaled(header.discount_amount, 2) ?? 0n);
    if (absolute(total - expected) > BigInt(items.length + 1)) flag("total_amount", "SUM_MISMATCH");
  }
  const duplicate = tenant.orders.find(
    (order) =>
      order.source_document_id !== document.id &&
      order.supplier.id === values.supplier_id &&
      order.po_number === header.invoice_number &&
      order.date === header.invoice_date,
  );
  if (duplicate) flag("invoice_number", "DUPLICATE_PO_KEY");
  return { byField: codes, failed, duplicate };
}

function invalidFields(
  next: InvoiceFields,
  before: InvoiceFields,
  tenant: DemoTenant,
): { field: string; issue: string }[] {
  const errors: { field: string; issue: string }[] = [];
  function validateNumber(
    field: string,
    value: string | null,
    old: string | null | undefined,
    digits: number,
  ): void {
    if (value && value !== old && scaled(value, digits) === null)
      errors.push({ field, issue: "not_a_decimal" });
  }
  if (next.items.length > 200) return [{ field: "items", issue: "too_many_items" }];
  if (next.supplier_id && !tenant.suppliers.some(({ id }) => id === next.supplier_id))
    errors.push({ field: "supplier_id", issue: "unknown_supplier" });
  if (
    next.header.invoice_date &&
    next.header.invoice_date !== before.header.invoice_date &&
    !validDate(next.header.invoice_date)
  )
    errors.push({ field: "header.invoice_date", issue: "not_a_date" });
  for (const key of moneyKeys)
    validateNumber("header." + key, next.header[key], before.header[key], 2);
  next.items.forEach((item, index) => {
    if (item.material_id && !tenant.materials.some(({ id }) => id === item.material_id))
      errors.push({ field: `items.${index}.material_id`, issue: "unknown_material" });
    validateNumber(`items.${index}.quantity`, item.quantity, before.items[index]?.quantity, 3);
    validateNumber(
      `items.${index}.unit_price`,
      item.unit_price,
      before.items[index]?.unit_price,
      2,
    );
    validateNumber(
      `items.${index}.line_total`,
      item.line_total,
      before.items[index]?.line_total,
      2,
    );
  });
  return errors;
}

function normalizeValues(values: InvoiceFields): void {
  for (const key of HEADER_FIELDS) values.header[key] = values.header[key]?.trim() || null;
  for (const key of moneyKeys) values.header[key] = decimalText(values.header[key]);
  for (const item of values.items) {
    for (const key of ITEM_FIELDS) item[key] = item[key]?.trim() || null;
    for (const key of ["quantity", "unit_price", "line_total"] as const)
      item[key] = decimalText(item[key]);
  }
}

function createOrder(invoice: DemoInvoice, tenant: DemoTenant): PurchaseOrder {
  const { values, document } = invoice;
  const { header } = values;
  let supplier = tenant.suppliers.find(({ id }) => id === values.supplier_id);
  if (!supplier) {
    supplier = { id: crypto.randomUUID(), name: header.supplier_name ?? "", aliases: [] };
    tenant.suppliers.push(supplier);
  }
  const total = scaled(header.total_amount, 2) ?? 0n;
  const paid = scaled(header.paid_amount, 2) ?? 0n;
  const items = values.items.map((item) => {
    let material = tenant.materials.find(({ id }) => id === item.material_id);
    if (!material) {
      material = {
        id: crypto.randomUUID(),
        name: item.description ?? "",
        unit: item.unit ?? "unit",
      };
      tenant.materials.push(material);
    }
    return {
      id: crypto.randomUUID(),
      material,
      quantity: printable(scaled(item.quantity, 3) ?? 0n, 3),
      unit: item.unit ?? material.unit,
      unit_price: printable(scaled(item.unit_price, 2) ?? 0n),
      line_total: printable(itemAmount(item) ?? 0n),
    };
  });
  return {
    id: crypto.randomUUID(),
    po_number: header.invoice_number ?? "",
    date: header.invoice_date ?? "",
    currency: header.currency ?? "EGP",
    supplier,
    tax_amount: header.tax_amount,
    discount_amount: header.discount_amount,
    total: printable(total),
    paid: printable(paid),
    remaining: printable(total - paid),
    items,
    source_document_id: document.id,
  };
}

function supplierMatches(tenant: DemoTenant, name: string): DemoTenant["suppliers"] {
  const query = searchKey(name);
  return query
    ? tenant.suppliers.filter((supplier) =>
        [supplier.name, ...supplier.aliases].some((label) => searchKey(label).includes(query)),
      )
    : [];
}

function validDate(value: string): boolean {
  const date = new Date(value + "T00:00:00Z");
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(date.getTime()) &&
    date.toISOString().slice(0, 10) === value
  );
}

function itemAmount(item: ReviewItemUpdate): bigint | null {
  const quantity = scaled(item.quantity, 3);
  const unitPrice = scaled(item.unit_price, 2);
  return quantity === null || unitPrice === null ? null : (quantity * unitPrice + 500n) / 1000n;
}

function absolute(value: bigint): bigint {
  return value < 0n ? -value : value;
}
function mapFields<K extends HeaderField | ItemField, V>(
  keys: readonly K[],
  map: (key: K) => V,
): Record<K, V> {
  return Object.fromEntries(keys.map((key) => [key, map(key)])) as Record<K, V>;
}

export function decodeBody<T>(value: unknown, decode: (value: unknown) => T): T {
  try {
    return decode(record(value));
  } catch {
    throw new DemoProblem("VALIDATION_FAILED");
  }
}
