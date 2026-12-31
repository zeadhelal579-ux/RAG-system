// Streams deterministic, tenant-scoped answers for the browser-only demo.
import type { ChatEvent } from "../shared/api/sse";
import type { Clarification, Identity, Message, PurchaseOrder, Source } from "../shared/api/types";
import { object, optional, text } from "../shared/api/decode";
import { selectionKind } from "../shared/api/types";
import { formatDecimal } from "../shared/format";
import { printable, scaled } from "./decimal";
import { DemoProblem } from "./problem";
import { decodeBody, searchKey } from "./review";
import { transactTenant } from "./store";
import type { DemoTenant } from "./store";

type Answer = { content: string; clarification: Clarification | null; sources: Source[] };
const chatInput = object({
  conversation_id: optional(text),
  message: text,
  selection: optional(object({ kind: selectionKind, id: text })),
});
const encoder = new TextEncoder();

export async function demoChat(
  request: Request,
  account: Identity,
  requestId: string,
): Promise<Response> {
  const body: unknown = await request.json().catch(() => null);
  const input = decodeBody(body, chatInput);
  const message = input.message.trim();
  if (!message || message.length > 2000) throw new DemoProblem("VALIDATION_FAILED");
  const userId = account.user.id;
  const tenantId = account.tenant.id;
  const conversationId = input.conversation_id ?? crypto.randomUUID();
  const user = makeMessage("user", { content: message, clarification: null, sources: [] });
  const answer = await transactTenant(tenantId, (tenant) => {
    let conversation = tenant.conversations.find(
      (entry) => entry.id === conversationId && entry.userId === userId,
    );
    if (input.conversation_id && !conversation) throw new DemoProblem("NOT_FOUND");
    if (input.selection) {
      const last = conversation?.messages.at(-1)?.clarification;
      if (
        !last ||
        last.kind !== input.selection.kind ||
        !last.options.some((option) => option.id === input.selection?.id)
      )
        throw new DemoProblem("VALIDATION_FAILED");
    }
    const answer = chooseAnswer(tenant, account, message, {
      selection: input.selection,
      messages: conversation?.messages ?? [],
    });
    if (!conversation) {
      conversation = {
        id: conversationId,
        userId,
        title: message.slice(0, 85),
        messages: [],
        updated_at: user.created_at,
      };
      tenant.conversations.push(conversation);
    }
    conversation.messages.push(user);
    conversation.updated_at = user.created_at;
    return answer;
  });

  const assistant = makeMessage("assistant", answer);
  const cancel = new AbortController();
  const signal = AbortSignal.any([request.signal, cancel.signal]);
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      function send(event: ChatEvent): void {
        signal.throwIfAborted();
        controller.enqueue(
          encoder.encode(`event: ${event.type}\ndata: ${JSON.stringify(event.data)}\n\n`),
        );
      }
      try {
        send({ type: "start", data: { conversation_id: conversationId, message_id: user.id } });
        send({ type: "status", data: { phase: "understanding", tool: undefined } });
        await pause(240, signal);
        send({ type: "status", data: { phase: "looking_up", tool: "search_suppliers" } });
        await pause(240, signal);
        if (answer.clarification) send({ type: "clarification", data: answer.clarification });
        else {
          send({ type: "status", data: { phase: "writing", tool: undefined } });
          for (const piece of answer.content.match(/\S+\s*(?:\S+\s*){0,4}/g) ?? [answer.content]) {
            await pause(45, signal);
            send({ type: "token", data: { text: piece } });
          }
          if (answer.sources.length) send({ type: "sources", data: { sources: answer.sources } });
        }
        await transactTenant(tenantId, (tenant) => {
          const conversation = tenant.conversations.find(
            (entry) => entry.id === conversationId && entry.userId === userId,
          );
          if (!conversation) throw new DemoProblem("NOT_FOUND");
          signal.throwIfAborted();
          conversation.messages.push(assistant);
          conversation.updated_at = assistant.created_at;
        });
        send({ type: "done", data: { conversation_id: conversationId, message_id: assistant.id } });
        controller.close();
      } catch (error) {
        if (cancel.signal.aborted) return;
        if (request.signal.aborted) {
          controller.error(error);
          return;
        }
        send({
          type: "error",
          data: {
            error: {
              code: "INTERNAL_ERROR",
              message: "Demo stream failed.",
              details: undefined,
              request_id: requestId,
            },
          },
        });
        controller.close();
      }
    },
    cancel() {
      cancel.abort();
    },
  });
  return new Response(stream, {
    headers: { "Content-Type": "text/event-stream; charset=utf-8", "X-Request-ID": requestId },
  });
}

function chooseAnswer(
  tenant: DemoTenant,
  account: Identity,
  message: string,
  context: {
    selection?: { kind: "supplier" | "material"; id: string };
    messages: Message[];
  },
): Answer {
  const question = searchKey(message);
  if (/عقد|عقود|بند|شروط السداد|غرام|تسليم|contract/.test(question) || /bayan-[a-z]+-2026-\d+/i.test(message)) {
    if(!account.user.permissions.includes("view_documents")) return plain("البحث في العقود غير متاح لصلاحيات الحساب ده.");
    return contractAnswer(tenant,question,message);
  }
  const analytics = /ملخص|تاريخ الاسعار|متوسط|اتجاه|مقارن/.test(question);
  if (analytics && !account.user.permissions.includes("view_analytics")) {
    return plain("عرض التحليلات غير متاح لصلاحيات الحساب ده.");
  }
  const materialQuery = /نحاس|حديد|المنيوم/.exec(question)?.[0];
  const matchesMaterial = (order: PurchaseOrder): boolean =>
    !materialQuery ||
    order.items.some((item) => searchKey(item.material.name).includes(materialQuery));
  const lastSource = [...context.messages]
    .reverse()
    .flatMap((entry) => entry.sources)
    .find((source) => source.type === "purchase_order");
  const followup = /^و?(المتبقي|المدفوع|الاجمالي|هو|كان)/.test(question);
  const candidates = tenant.suppliers.filter((supplier) => {
    if (context.selection?.kind === "supplier") return supplier.id === context.selection.id;
    const exactName = [supplier.name, ...supplier.aliases].some((name) =>
      question.includes(searchKey(name)),
    );
    const firstName = searchKey(supplier.name).split(" ")[0] ?? "";
    const isMentioned = exactName || (firstName.length > 2 && question.includes(firstName));
    const matchesPrevious = followup && lastSource?.snapshot.supplier_name === supplier.name;
    return (
      (isMentioned || matchesPrevious) &&
      tenant.orders.some((order) => order.supplier.id === supplier.id && matchesMaterial(order))
    );
  });
  const exact = candidates.filter((supplier) => question.includes(searchKey(supplier.name)));
  const eligible = exact.length > 0 ? exact : candidates;

  if (eligible.length > 1) {
    const options = eligible.map((supplier) => ({
      id: supplier.id,
      label: supplier.name,
      hint: tenant.orders.find((order) => order.supplier.id === supplier.id)?.items[0]?.material
        .name,
    }));
    const clarification = {
      kind: "supplier",
      question: "تقصد أنهي مورد؟",
      options,
    } satisfies Clarification;
    return { ...plain(clarification.question), clarification };
  }

  if (analytics && materialQuery && /تاريخ الاسعار|متوسط|اتجاه|مقارن/.test(question)) {
    return priceHistory(tenant, materialQuery, matchesMaterial);
  }
  const supplier = eligible[0];
  if (!supplier)
    return plain("لم أجد توريدات مطابقة للسؤال في سجلات شركتك. جرّب كتابة اسم المورد بالكامل.");
  const orders = tenant.orders
    .filter((order) => order.supplier.id === supplier.id && matchesMaterial(order))
    .toSorted((a, b) => b.date.localeCompare(a.date) || b.po_number.localeCompare(a.po_number));
  const latest = orders[0];
  if (!latest) return plain("لم أجد أمر توريد معتمد للمورد ده.");
  if (analytics) return supplierSummary(orders, latest);
  return purchaseAnswer(latest, question);
}

function contractAnswer(tenant: DemoTenant, question: string, message: string): Answer {
  const all=tenant.invoices.filter(item=>item.document.type==="contract" && item.document.status==="indexed");
  const ref=/bayan-[a-z]+-2026-\d+/i.exec(message)?.[0];
  const bySupplier=all.filter(item=>item.contractSupplier && question.includes(searchKey(item.contractSupplier)));
  const candidates=ref?all.filter(item=>item.document.filename.toLowerCase().includes(ref.toLowerCase())):bySupplier.length?bySupplier:all;
  const terms = /سداد|دفع|payment/.test(question)?["payment","سداد","دفع"]:
    /غرام|تاخير|penalty/.test(question)?["penalty","غرام","تاخير"]:
    /تسليم|توريد|delivery/.test(question)?["delivery","تسليم","توريد"]:[];
  const words=question.split(/\s+/).filter(word=>word.length>3 && !["عقد","العقد","التوريد","شروط","ماذا"].includes(word));
  const ranked=candidates.flatMap(item=>(item.contractPages??[]).map(page=>{
    const content=searchKey(page.section+" "+page.passage);
    const score=terms.length?terms.filter(term=>content.includes(term)).length:words.filter(word=>content.includes(word)).length;
    return {item,page,score};
  })).filter(entry=>entry.score>0).sort((a,b)=>b.score-a.score);
  const match=ranked[0];
  if(!match) return plain("لم أجد بندًا مطابقًا في العقود المفهرسة. حدّد رقم العقد أو اسأل عن السداد أو التسليم أو غرامة التأخير.");
  const {item,page}=match;
  const source:Source={type:"document",id:item.document.id,ref:item.document.filename,document_id:item.document.id,snapshot:{page:page.page,section:page.section,passage:page.passage}};
  return {content:`وجدت البند التالي في ${item.document.filename}، صفحة ${page.page}: ${page.passage}`,sources:[source],clarification:null};
}

function purchaseAnswer(order: PurchaseOrder, question: string): Answer {
  const source: Source = {
    id: order.id,
    ref: order.po_number,
    type: "purchase_order",
    document_id: order.source_document_id,
    snapshot: {
      po_number: order.po_number,
      date: order.date,
      supplier_name: order.supplier.name,
      currency: order.currency,
      total: order.total,
      paid: order.paid,
      remaining: order.remaining,
      items: order.items.map((item) => ({
        material_name: item.material.name,
        unit: item.unit,
        quantity: item.quantity,
        unit_price: item.unit_price,
      })),
    },
  };
  const money = (value: string): string => formatDecimal(value, 2) + " جنيه";
  const items = order.items.map(
    (item) =>
      `${formatDecimal(item.quantity)} ${item.unit === "kg" ? "كجم" : (item.unit ?? "وحدة")} من ${item.material.name} بسعر ${money(item.unit_price)} للوحدة`,
  );
  const content = /المتبقي|متبقي|باقي/.test(question)
    ? `المتبقي في آخر توريدة لـ${order.supplier.name} هو ${money(order.remaining)}. إجمالي التوريدة ${money(order.total)}، والمدفوع ${money(order.paid)}.`
    : `آخر توريدة لـ${order.supplier.name} كانت بتاريخ ${order.date}. ${items.join("، ")}. الإجمالي ${money(order.total)}، والمتبقي ${money(order.remaining)}.`;
  return { content, sources: [source], clarification: null };
}

function supplierSummary(orders: PurchaseOrder[], latest: PurchaseOrder): Answer {
  const total = printable(orders.reduce((sum, order) => sum + (scaled(order.total, 2) ?? 0n), 0n));
  const remaining = printable(
    orders.reduce((sum, order) => sum + (scaled(order.remaining, 2) ?? 0n), 0n),
  );
  const summary: Source = {
    type: "supplier_summary",
    ref: latest.supplier.name,
    id: latest.supplier.id,
    document_id: null,
    snapshot: {
      supplier_name: latest.supplier.name,
      po_count: orders.length,
      total_purchases: total,
      total_remaining: remaining,
      currency: "EGP",
    },
  };
  return {
    content: `لـ${latest.supplier.name} عدد ${orders.length} توريدة معتمدة، بإجمالي ${formatDecimal(total, 2)} جنيه. المتبقي ${formatDecimal(remaining, 2)} جنيه.`,
    sources: [summary],
    clarification: null,
  };
}

function priceHistory(
  tenant: DemoTenant,
  materialQuery: string,
  matchesMaterial: (order: PurchaseOrder) => boolean,
): Answer {
  const options = tenant.materials.filter((material) =>
    searchKey(material.name).includes(materialQuery),
  );
  const material = options[0];
  if (!material) return plain("لم أجد أسعارًا مسجلة للخامة دي.");
  const prices = tenant.orders
    .filter(matchesMaterial)
    .flatMap((order) =>
      order.items
        .filter((item) => item.material.id === material.id)
        .map((item) => ({
          date: order.date,
          unit_price: item.unit_price,
          supplier_name: order.supplier.name,
        })),
    );
  if (!prices.length) return plain("لم أجد أسعارًا مسجلة للخامة دي.");
  const source: Source = {
    type: "price_history",
    id: material.id,
    ref: material.name,
    document_id: null,
    snapshot: { material_name: material.name, prices, currency: "EGP" },
  };
  const history = prices
    .map((price) => `${price.date}: ${formatDecimal(price.unit_price, 2)} جنيه للوحدة`)
    .join("، ");
  return {
    content: `الأسعار المسجلة لـ${material.name}: ${history}.`,
    sources: [source],
    clarification: null,
  };
}

function plain(content: string): Answer {
  return { content, sources: [], clarification: null };
}
function makeMessage(role: Message["role"], answer: Answer): Message {
  return { id: crypto.randomUUID(), role, created_at: new Date().toISOString(), ...answer };
}
function pause(ms: number, signal: AbortSignal): Promise<void> {
  if (signal.aborted) return Promise.reject(signal.reason);
  return new Promise((resolve, reject) => {
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", abort);
      resolve();
    }, ms);
    function abort(): void {
      window.clearTimeout(timer);
      reject(signal.reason);
    }
    signal.addEventListener("abort", abort, { once: true });
  });
}
