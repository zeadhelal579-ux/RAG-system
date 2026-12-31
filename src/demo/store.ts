// Persists fictional tenants, invoices and conversation history in browser-local transactions.
import type {
  Conversation,
  InvoiceDocument,
  PurchaseOrder,
  ReviewUpdate,
} from "../shared/api/types";
import { demoAccounts, demoCompanies } from "./accounts";
import { seedContracts } from "./contracts";
import type { ContractPage } from "./contracts";

type Supplier = { id: string; name: string; aliases: string[] };
type Material = { id: string; name: string; unit: string };
export type InvoiceFields = Omit<ReviewUpdate, "expected_revision">;
export type DemoInvoice = {
  document: InvoiceDocument;
  revision: number;
  values: InvoiceFields;
  original: InvoiceFields | null;
  readyAt?: number;
  extractAt?: number;
  example?: boolean;
  file?: Blob;
  checksum?: string;
  sourceValues?: InvoiceFields;
  rejectionReason?: string;
  contractPages?: ContractPage[];
  contractSupplier?: string;
  contractAsset?: string;
  supersedesId?: string;
};
export type DemoTenant = {
  suppliers: Supplier[];
  materials: Material[];
  invoices: DemoInvoice[];
  orders: PurchaseOrder[];
  conversations: (Conversation & { userId: string; updated_at: string })[];
};
type Store = Record<string, DemoTenant>;

const storeName = "workspace";
const storeKey = "v2";
let database: Promise<IDBDatabase> | undefined;

export async function transactTenant<T>(
  tenantId: string,
  transaction: (tenant: DemoTenant) => T,
): Promise<T> {
  const connection = await openStore();
  return new Promise((resolve, reject) => {
    const write = connection.transaction(storeName, "readwrite");
    const table = write.objectStore(storeName);
    const read = table.get(storeKey);
    let output: T | undefined;
    let failure: unknown;
    read.onsuccess = () => {
      try {
        const data = read.result as Store | undefined;
        const store = data ?? createStore();
        const tenant = store[tenantId];
        if (!tenant) throw new Error("Unknown demo tenant.");
        output = transaction(tenant);
        table.put(store, storeKey);
      } catch (error) {
        failure = error;
        write.abort();
      }
    };
    write.oncomplete = () => resolve(output as T);
    write.onabort = () => reject(failure ?? write.error ?? new Error("Demo transaction aborted."));
  });
}

function openStore(): Promise<IDBDatabase> {
  database ??= new Promise((resolve, reject) => {
    const request = indexedDB.open("bayan-frontend-demo-v1", 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(storeName);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error("Demo database is blocked."));
  });
  return database;
}

const copperSupplier = {
  id: "31000000-0000-4000-8000-000000000001",
  name: "أحمد حسن",
  aliases: ["عم أحمد", "أحمد النحاس"],
};
const steelSupplier = {
  id: "31000000-0000-4000-8000-000000000002",
  name: "أحمد سعيد",
  aliases: ["أحمد الحديد"],
};
const otherSupplier = {
  id: "32000000-0000-4000-8000-000000000001",
  name: "خالد إبراهيم",
  aliases: ["خالد"],
};
const copperMaterial = {
  id: "41000000-0000-4000-8000-000000000001",
  name: "نحاس أحمر",
  unit: "kg",
};
const steelMaterial = { id: "41000000-0000-4000-8000-000000000002", name: "حديد", unit: "kg" };
const aluminumSupplier = {id:"31000000-0000-4000-8000-000000000003",name:"شركة المدار للألمنيوم",aliases:["المدار"]};
const packagingSupplier = {id:"31000000-0000-4000-8000-000000000004",name:"شركة الأفق للتعبئة",aliases:["الأفق"]};
const aluminumMaterial = {id:"41000000-0000-4000-8000-000000000003",name:"ألواح ألمنيوم",unit:"kg"};
const packagingMaterial = {id:"41000000-0000-4000-8000-000000000004",name:"عبوات كرتون",unit:"قطعة"};
const otherMaterial = {
  id: "42000000-0000-4000-8000-000000000001",
  name: "ألواح ألمنيوم",
  unit: "kg",
};

export const exampleFilename = "BAYAN-INV-0500.png";
export const purchaseExample: InvoiceFields = {
  header: {
    supplier_name: "أحمد حسن",
    invoice_number: "2026-0500",
    invoice_date: "2026-11-20",
    currency: "EGP",
    tax_amount: null,
    discount_amount: null,
    total_amount: "84000.00",
    paid_amount: "50000.00",
  },
  items: [
    {
      description: copperMaterial.name,
      material_id: copperMaterial.id,
      quantity: "300",
      unit: "kg",
      unit_price: "280.00",
      line_total: null,
    },
  ],
  supplier_id: copperSupplier.id,
};

export function blankInvoice(): InvoiceFields {
  return {
    header: {
      supplier_name: null,
      invoice_number: null,
      invoice_date: null,
      currency: "EGP",
      tax_amount: null,
      discount_amount: null,
      total_amount: null,
      paid_amount: null,
    },
    supplier_id: null,
    items: [],
  };
}

function createStore(): Store {
  const copperOrder = seedInvoice({
    account: demoAccounts.owner,
    id: "51000000-0000-4000-8000-000000000001",
    filename: "INV-CU-0412.png",
    status: "approved",
    values: seedFields(
      copperSupplier,
      copperMaterial,
      "2026-0412",
      "2026-11-03",
      "450",
      "280.00",
      "126000.00",
      "80000.00",
    ),
  });
  const steelOrder = seedInvoice({
    account: demoAccounts.owner,
    id: "51000000-0000-4000-8000-000000000002",
    filename: "INV-ST-0318.png",
    status: "approved",
    values: seedFields(
      steelSupplier,
      steelMaterial,
      "2026-0318",
      "2026-10-26",
      "150",
      "65.00",
      "9750.00",
      "5000.00",
    ),
  });
  const needsReview = seedInvoice({
    account: demoAccounts.reviewer,
    id: "51000000-0000-4000-8000-000000000003",
    filename: "INV-CU-0448.png",
    status: "needs_review",
    values: seedFields(
      copperSupplier,
      copperMaterial,
      "2026-0448",
      "2026-11-18",
      "250",
      "290.00",
      "72500.00",
      "40000.00",
    ),
  });
  needsReview.values = {
    ...needsReview.values,
    supplier_id: null,
    header: { ...needsReview.values.header, supplier_name: "أحمد", total_amount: "72590.00" },
  };
  needsReview.original = structuredClone(needsReview.values);
  needsReview.document.flags_summary = { blocking: 2, warnings: 0 };
  const rejected = seedInvoice({
    account: demoAccounts.reviewer,
    id: "51000000-0000-4000-8000-000000000004",
    filename: "INV-CU-0401.png",
    status: "rejected",
    values: seedFields(
      copperSupplier,
      copperMaterial,
      "2026-0401",
      "2026-11-01",
      "130",
      "282.00",
      "36660.00",
      "15000.00",
    ),
  });
  const failed = seedInvoice({
    account: demoAccounts.reviewer,
    id: "51000000-0000-4000-8000-000000000005",
    filename: "INV-CU-0490.png",
    status: "failed",
    values: seedFields(
      copperSupplier,
      copperMaterial,
      "2026-0490",
      "2026-11-19",
      "100",
      "285.00",
      "28500.00",
      "10000.00",
    ),
  });
  const otherOrder = seedInvoice({
    account: demoAccounts.other,
    id: "52000000-0000-4000-8000-000000000001",
    filename: "INV-AL-0101.png",
    status: "approved",
    values: seedFields(
      otherSupplier,
      otherMaterial,
      "2026-0101",
      "2026-11-01",
      "200",
      "215.00",
      "43000.00",
      "12000.00",
    ),
  });
  const additional = Array.from({length:26},(_,index)=>{
    const suppliers=[copperSupplier,steelSupplier,aluminumSupplier,packagingSupplier];
    const materials=[copperMaterial,steelMaterial,aluminumMaterial,packagingMaterial];
    const group=index%4;
    const supplier=suppliers[group]!;
    const material=materials[group]!;
    const quantity=80+index*17;
    const price=[280,65,215,18][group]!+index%5;
    const total=quantity*price;
    const paid=Math.floor(total*0.65);
    const status=index%7===0?"needs_review":"approved";
    const invoice=seedInvoice({account:demoAccounts.owner,id:`demo-invoice-${index+10}`,filename:`INV-${String(index+601).padStart(4,"0")}.png`,status,
      values:seedFields(supplier,material,`2026-${601+index}`,`2026-${String(7+Math.floor(index/10)).padStart(2,"0")}-${String(index%10+5).padStart(2,"0")}`,String(quantity),price.toFixed(2),total.toFixed(2),paid.toFixed(2))});
    return {invoice,order:status==="approved"?seedOrder(invoice,supplier,material,(total-paid).toFixed(2)):null};
  });
  return {
    [demoCompanies.copper.id]: {
      suppliers: [copperSupplier, steelSupplier, aluminumSupplier, packagingSupplier],
      materials: [copperMaterial, steelMaterial, aluminumMaterial, packagingMaterial],
      invoices: [copperOrder, steelOrder, needsReview, rejected, failed, ...additional.map(({invoice})=>invoice), ...seedContracts(demoAccounts.owner,"copper")],
      orders: [
        seedOrder(copperOrder, copperSupplier, copperMaterial, "46000.00"),
        seedOrder(steelOrder, steelSupplier, steelMaterial, "4750.00"),
        ...additional.flatMap(({order})=>order?[order]:[]),
      ],
      conversations: [],
    },
    [demoCompanies.nile.id]: {
      suppliers: [otherSupplier],
      materials: [otherMaterial],
      invoices: [otherOrder,...seedContracts(demoAccounts.other,"nile")],
      orders: [seedOrder(otherOrder, otherSupplier, otherMaterial, "31000.00")],
      conversations: [],
    },
  };
}

function seedFields(
  supplier: Supplier,
  material: Material,
  ref: string,
  date: string,
  quantity: string,
  price: string,
  total: string,
  paid: string,
): InvoiceFields {
  return {
    header: {
      supplier_name: supplier.name,
      invoice_number: ref,
      invoice_date: date,
      currency: "EGP",
      tax_amount: null,
      discount_amount: null,
      total_amount: total,
      paid_amount: paid,
    },
    supplier_id: supplier.id,
    items: [
      {
        material_id: material.id,
        description: material.name,
        unit: material.unit,
        quantity,
        unit_price: price,
        line_total: null,
      },
    ],
  };
}

function seedInvoice(params: {
  account: typeof demoAccounts.owner | typeof demoAccounts.reviewer | typeof demoAccounts.other;
  id: string;
  filename: string;
  status: InvoiceDocument["status"];
  values: InvoiceFields;
}): DemoInvoice {
  const { account, id, filename, status, values } = params;
  const date = (values.header.invoice_date ?? "2026-11-14") + "T09:15:00.000Z";
  const document: InvoiceDocument = {
    id,
    filename,
    type: "purchase_invoice",
    status,
    created_at: date,
    updated_at: date,
    uploaded_by: { id: account.user.id, display_name: account.user.display_name },
    failure_code: status === "failed" ? "INVALID_MODEL_OUTPUT" : null,
    flags_summary: null,
    purchase_order_id: null,
  };
  return {
    document,
    revision: 1,
    sourceValues: structuredClone(values),
    values: status === "failed" ? blankInvoice() : structuredClone(values),
    original: status === "failed" ? null : structuredClone(values),
  };
}

function seedOrder(
  invoice: DemoInvoice,
  supplier: Supplier,
  material: Material,
  remaining: string,
): PurchaseOrder {
  const header = invoice.values.header;
  const id = crypto.randomUUID();
  invoice.document.purchase_order_id = id;
  return {
    id,
    supplier,
    source_document_id: invoice.document.id,
    currency: "EGP",
    po_number: header.invoice_number ?? "",
    date: header.invoice_date ?? "",
    total: header.total_amount ?? "0.00",
    paid: header.paid_amount ?? "0.00",
    remaining,
    tax_amount: null,
    discount_amount: null,
    items: invoice.values.items.map((item) => ({
      id: crypto.randomUUID(),
      material,
      quantity: item.quantity ?? "0",
      unit: item.unit,
      unit_price: item.unit_price ?? "0.00",
      line_total: header.total_amount ?? "0.00",
    })),
  };
}
