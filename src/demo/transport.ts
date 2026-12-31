// Serves the application's HTTP contract from local fictional data in demo builds.
import type { Transport } from "../shared/api/client";
import type { Identity, InvoiceDocument, Page } from "../shared/api/types";
import type { Permission } from "../shared/contract";
import { object, text } from "../shared/api/decode";
import { config } from "../shared/config";
import { demoAccounts } from "./accounts";
import { demoChat } from "./chat";
import { readContractPDF } from "./contracts";
import { checksum, drawInvoice, getDemoInvoice } from "./invoiceSample";
import { DemoProblem } from "./problem";
import {
  approveInvoice,
  decodeBody,
  rejectInvoice,
  reviewView,
  searchKey,
  updateReview,
} from "./review";
import { blankInvoice, purchaseExample, transactTenant } from "./store";
import type { DemoInvoice, DemoTenant } from "./store";

const accounts = Object.values(demoAccounts);
const loginSchema = object({ email: text, password: text });
const sessionSeconds = 480 * 60;
const processingDuration = 1500;

export const demoTransport: Transport = async (request) => {
  request.signal.throwIfAborted();
  const requestId = request.headers.get("X-Request-ID") ?? crypto.randomUUID();
  const url = new URL(request.url);
  const path = url.pathname.replace(/^\/api(?=\/)/, "");
  const { method } = request;
  const respond = (body: unknown, status = 200) =>
    Response.json(body, { status, headers: { "X-Request-ID": requestId } });

  try {
    if (method === "POST" && path === "/auth/login") {
      const { email, password } = decodeBody(await jsonBody(request), loginSchema);
      const publicLogin = email.toLowerCase() === "zeadtest@gmail.com";
      const account = publicLogin
        ? demoAccounts.owner
        : accounts.find((entry) => entry.user.email === email.toLowerCase());
      if (!account || password !== (publicLogin ? "12345" : ""))
        throw new DemoProblem("INVALID_CREDENTIALS");
      const now = Math.floor(Date.now() / 1000);
      return respond({
        ...account,
        access_token: `demo:${account.user.id}:${now + sessionSeconds}`,
        token_type: "bearer",
        expires_in: sessionSeconds,
      });
    }
    if (method === "GET" && path === "/health") return respond({ status: "ok", db: "ok" });
    const identity = authenticate(request);
    if (method === "GET" && path === "/auth/me") return respond(identity);
    if (method === "POST" && path === "/chat") {
      requirePermission(identity, "ask_data");
      return await demoChat(request, identity, requestId);
    }
    const session = { tenantId: identity.tenant.id, userId: identity.user.id };
    if (path.startsWith("/conversations")) {
      requirePermission(identity, "ask_data");
      const result = await transactTenant(session.tenantId, (tenant) =>
        conversationResponse(tenant, { url, path, userId: session.userId }),
      );
      return respond(result);
    }
    if (path === "/documents" && method === "GET") {
      requirePermission(identity, "view_documents");
      return respond(
        await transactTenant(session.tenantId, (tenant) => listedDocuments(tenant, url)),
      );
    }
    if (path === "/documents" && method === "POST") {
      requirePermission(identity, "upload_documents");
      return respond(await upload(request, identity), 202);
    }
    const documentPath = /^\/documents\/([^/]+)(?:\/(file|reprocess))?$/.exec(path);
    if (
      documentPath &&
      ((method === "GET" && documentPath[2] !== "reprocess") ||
        (method === "POST" && documentPath[2] === "reprocess"))
    ) {
      const id = decodeURIComponent(documentPath[1] ?? "");
      const action = documentPath[2];
      requirePermission(identity, action === "reprocess" ? "upload_documents" : "view_documents");
      const invoice = await transactTenant(session.tenantId, (tenant) => {
        const item = findInvoice(tenant, id);
        updateExtraction(item, tenant);
        if (action === "reprocess") restartExtraction(item);
        return item;
      });
      if (action === "file") {
        const original =
          invoice.file ?? (invoice.contractAsset ? await fetch(invoice.contractAsset).then(response=>response.blob()) : await drawInvoice(invoice.sourceValues ?? invoice.values));
        if (!original) throw new DemoProblem("NOT_FOUND");
        return new Response(original, {
          headers: { "Content-Type": original.type, "X-Request-ID": requestId },
        });
      }
      return respond(invoice.document, action === "reprocess" ? 202 : 200);
    }
    if (path === "/suppliers" || path === "/materials") {
      requirePermission(identity, "review_extractions");
      return respond(await transactTenant(session.tenantId, (tenant) => lookup(tenant, url, path)));
    }
    const reviewPath = /^\/review\/([^/]+)(?:\/(fields|approve|reject))?$/.exec(path);
    if (reviewPath) {
      requirePermission(identity, "review_extractions");
      const id = decodeURIComponent(reviewPath[1] ?? "");
      const action = reviewPath[2];
      const body = method === "POST" || method === "PUT" ? await jsonBody(request) : undefined;
      return respond(
        await transactTenant(session.tenantId, (tenant) => {
          const invoice = findInvoice(tenant, id);
          updateExtraction(invoice, tenant);
          if (invoice.document.type !== "purchase_invoice") throw new DemoProblem("NOT_FOUND");
          if (method === "GET" && !action) return reviewView(invoice, tenant);
          if (method === "PUT" && action === "fields") return updateReview(invoice, tenant, body);
          if (method === "POST" && action === "approve")
            return approveInvoice(invoice, tenant, body);
          if (method === "POST" && action === "reject") return rejectInvoice(invoice, body);
          throw new DemoProblem("NOT_FOUND");
        }),
      );
    }
    throw new DemoProblem("NOT_FOUND");
  } catch (error) {
    request.signal.throwIfAborted();
    const problem = error instanceof DemoProblem ? error : new DemoProblem("INTERNAL_ERROR");
    return respond(
      {
        error: {
          code: problem.code,
          message: problem.code,
          details: problem.details,
          request_id: requestId,
        },
      },
      problem.status,
    );
  }
};

function authenticate(request: Request): Identity {
  const token = /^Bearer demo:([^:]+):(\d+)$/.exec(request.headers.get("Authorization") ?? "");
  if (!token) throw new DemoProblem("UNAUTHENTICATED");
  if (Number(token[2]) < Math.floor(Date.now() / 1000)) throw new DemoProblem("TOKEN_EXPIRED");
  const account = accounts.find(({ user }) => user.id === token[1]);
  if (!account) throw new DemoProblem("UNAUTHENTICATED");
  return account;
}

function requirePermission(identity: Identity, permission: Permission): void {
  if (!identity.user.permissions.includes(permission))
    throw new DemoProblem("FORBIDDEN", [{ required_permission: permission }]);
}

function getPage<T>(items: T[], search: URLSearchParams): Page<T> {
  const page = Number(search.get("page") ?? 1);
  const pageSize = Number(search.get("page_size") ?? 20);
  if (
    !Number.isSafeInteger(page) ||
    page < 1 ||
    !Number.isSafeInteger(pageSize) ||
    pageSize < 1 ||
    pageSize > 100
  )
    throw new DemoProblem("VALIDATION_FAILED");
  return {
    items: items.slice((page - 1) * pageSize, page * pageSize),
    page,
    page_size: pageSize,
    total: items.length,
  };
}

function conversationResponse(
  tenant: DemoTenant,
  request: { url: URL; path: string; userId: string },
): unknown {
  const conversations = tenant.conversations
    .filter((entry) => entry.userId === request.userId)
    .toSorted((a, b) => b.updated_at.localeCompare(a.updated_at));
  if (request.path === "/conversations")
    return getPage(
      conversations.map(({ id, title, updated_at }) => ({ id, title, updated_at })),
      request.url.searchParams,
    );
  const id = request.path.split("/")[2];
  const conversation = conversations.find((entry) => entry.id === id);
  if (!conversation || request.path.split("/").length !== 3) throw new DemoProblem("NOT_FOUND");
  return { id: conversation.id, title: conversation.title, messages: conversation.messages };
}

function listedDocuments(tenant: DemoTenant, url: URL): Page<InvoiceDocument> {
  const filter = url.searchParams.get("status");
  const sort = url.searchParams.get("sort") === "created_at" ? 1 : -1;
  const documents = tenant.invoices
    .map((invoice) => {
      updateExtraction(invoice, tenant);
      return invoice.document;
    })
    .filter((item) => !filter || item.status === filter)
    .toSorted((a, b) => sort * a.created_at.localeCompare(b.created_at));
  return getPage(documents, url.searchParams);
}

function lookup(tenant: DemoTenant, url: URL, path: string): unknown {
  const query = searchKey(url.searchParams.get("q") ?? "");
  const limit = Number(url.searchParams.get("limit") ?? 10);
  if (!query || query.length > 80 || !Number.isSafeInteger(limit) || limit < 1 || limit > 20)
    throw new DemoProblem("VALIDATION_FAILED");
  const items =
    path === "/suppliers"
      ? tenant.suppliers.filter(({ name, aliases }) =>
          [name, ...aliases].some((value) => searchKey(value).includes(query)),
        )
      : tenant.materials.filter(({ name }) => searchKey(name).includes(query));
  return { items: items.slice(0, limit) };
}

async function upload(request: Request, identity: Identity): Promise<InvoiceDocument> {
  const form = await request.formData().catch(() => null);
  const file = form?.get("file");
  if (!(file instanceof File) || !file.size) throw new DemoProblem("VALIDATION_FAILED");
  if (file.size > config.uploadMaxBytes) throw new DemoProblem("FILE_TOO_LARGE", [{ max_mb: 10 }]);
  const kind=form?.get("document_type");
  if (kind !== "purchase_invoice" && kind !== "contract") throw new DemoProblem("VALIDATION_FAILED");
  const mime = await detectType(file);
  if (!mime || (kind==="contract" && mime!=="application/pdf")) throw new DemoProblem("UNSUPPORTED_FILE_TYPE");
  const blob = file.slice(0, file.size, mime);
  const fingerprint = await checksum(blob);
  const example = kind==="purchase_invoice" && mime === "image/png" && fingerprint === (await getDemoInvoice()).digest;
  const contractPages=kind==="contract" ? await readContractPDF(blob).catch(()=>[]) : undefined;
  const supersedes=form?.get("supersedes_id");
  const supersedesId=typeof supersedes==="string" ? supersedes : undefined;
  request.signal.throwIfAborted();
  return transactTenant(identity.tenant.id, (tenant) => {
    const duplicate = tenant.invoices.find((item) => item.checksum === fingerprint);
    if (duplicate)
      throw new DemoProblem("DUPLICATE_DOCUMENT", [
        { existing_document_id: duplicate.document.id },
      ]);
    if(supersedesId && (kind!=="contract" || !tenant.invoices.some(item=>item.document.id===supersedesId && item.document.type==="contract" && item.document.status==="indexed")))
      throw new DemoProblem("STATE_CONFLICT");
    const timestamp = new Date().toISOString();
    const document: InvoiceDocument = {
      id: crypto.randomUUID(),
      type: kind,
      filename: file.name,
      status: "uploaded",
      created_at: timestamp,
      updated_at: timestamp,
      failure_code: null,
      flags_summary: null,
      purchase_order_id: null,
      uploaded_by: { id: identity.user.id, display_name: identity.user.display_name },
    };
    tenant.invoices.push({
      document,
      checksum: fingerprint,
      file: blob,
      example,
      contractPages,
      supersedesId,
      revision: 1,
      original: null,
      values: blankInvoice(),
      readyAt: Date.now() + processingDuration,
      extractAt: Date.now() + 260,
    });
    return document;
  });
}

async function detectType(file: File): Promise<string | undefined> {
  const bytes = new Uint8Array(await file.slice(0, 8).arrayBuffer());
  if ([137, 80, 78, 71, 13, 10, 26, 10].every((byte, index) => byte === bytes[index]))
    return "image/png";
  if (bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255) return "image/jpeg";
  if ([37, 80, 68, 70, 45].every((byte, index) => byte === bytes[index])) return "application/pdf";
  return undefined;
}

function findInvoice(tenant: DemoTenant, id: string): DemoInvoice {
  const invoice = tenant.invoices.find((entry) => entry.document.id === id);
  if (!invoice) throw new DemoProblem("NOT_FOUND");
  return invoice;
}

function updateExtraction(invoice: DemoInvoice, tenant: DemoTenant): void {
  if (!invoice.readyAt) return;
  const now = Date.now();
  if (now < invoice.readyAt) {
    if (now >= (invoice.extractAt ?? 0)) invoice.document.status = "extracting";
    return;
  }
  invoice.readyAt = undefined;
  if(invoice.document.type==="contract"){
    const previous=invoice.supersedesId ? tenant.invoices.find(item=>item.document.id===invoice.supersedesId) : undefined;
    const conflict=Boolean(invoice.supersedesId && previous?.document.status!=="indexed");
    const indexed=Boolean(invoice.contractPages?.length) && !conflict;
    invoice.document.status=indexed?"indexed":"failed";
    invoice.document.failure_code=indexed?null:conflict?"CONTRACT_VERSION_CONFLICT":"NO_SEARCHABLE_TEXT";
    invoice.document.updated_at=new Date().toISOString();
    if(indexed && previous){
      previous.document.status="superseded";
      previous.document.updated_at=invoice.document.updated_at;
    }
    return;
  }
  const extracted = invoice.example ? sampleForTenant(tenant) : invoice.sourceValues;
  invoice.original = extracted ? structuredClone(extracted) : null;
  invoice.values = extracted ? structuredClone(extracted) : blankInvoice();
  invoice.document.status = extracted ? "needs_review" : "failed";
  invoice.document.failure_code = extracted ? null : "INVALID_MODEL_OUTPUT";
  invoice.document.updated_at = new Date().toISOString();
  const { validation } = reviewView(invoice, tenant);
  invoice.document.flags_summary = { blocking: validation.blocking, warnings: validation.warnings };
}

function sampleForTenant(tenant: DemoTenant): typeof purchaseExample {
  const sample = structuredClone(purchaseExample);
  sample.supplier_id =
    tenant.suppliers.find(({ name }) => name === sample.header.supplier_name)?.id ?? null;
  sample.items = sample.items.map((item) => ({
    ...item,
    material_id: tenant.materials.find(({ name }) => name === item.description)?.id ?? null,
  }));
  return sample;
}

function restartExtraction(invoice: DemoInvoice): void {
  if (invoice.document.status !== "failed")
    throw new DemoProblem("STATE_CONFLICT", [
      { current_status: invoice.document.status, current_revision: invoice.revision },
    ]);
  invoice.document.status = "uploaded";
  invoice.document.failure_code = null;
  invoice.document.flags_summary = null;
  invoice.document.updated_at = new Date().toISOString();
  invoice.revision++;
  invoice.readyAt = Date.now() + processingDuration;
  invoice.extractAt = Date.now() + 260;
}

async function jsonBody(request: Request): Promise<unknown> {
  return request.json().catch(() => null);
}
