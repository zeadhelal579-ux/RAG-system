// Draws a legible fictional source invoice for the local demonstration.
import { exampleFilename, purchaseExample } from "./store";
import type { InvoiceFields } from "./store";

type Sample = { blob: Blob; digest: string };
let sample: Promise<Sample> | undefined;

export async function downloadDemoInvoice(): Promise<void> {
  const { blob } = await getDemoInvoice();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = exampleFilename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function getDemoInvoice(): Promise<Sample> {
  sample ??= drawInvoice(purchaseExample).then(async (blob) => ({
    blob,
    digest: await checksum(blob),
  }));
  return sample;
}

export async function checksum(blob: Blob): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function drawInvoice(fields: InvoiceFields): Promise<Blob> {
  await document.fonts.ready;
  const canvas = document.createElement("canvas");
  canvas.width = 750;
  canvas.height = 900;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Canvas is unavailable.");
  const { header, items } = fields;
  context.fillStyle = "#fff";
  context.fillRect(0, 0, 750, 900);
  context.fillStyle = "#183f35";
  context.fillRect(0, 0, 750, 132);
  context.direction = "rtl";
  context.textAlign = "right";
  context.fillStyle = "#f5fff6";
  context.font = '700 38px "Cairo", sans-serif';
  context.fillText("فاتورة توريد", 690, 60);
  context.font = '400 22px "Cairo", sans-serif';
  context.fillText("مستند تجريبي · بيان", 690, 101);
  context.fillStyle = "#23433a";
  context.font = '700 24px "Cairo", sans-serif';
  context.fillText("المورد: " + (header.supplier_name || "أحمد حسن"), 690, 203);
  context.font = '400 21px "Cairo", sans-serif';
  context.fillText("رقم الفاتورة: " + (header.invoice_number || "—"), 690, 255);
  context.fillText("التاريخ: " + (header.invoice_date || "—"), 690, 296);
  context.fillStyle = "#edf5ee";
  context.fillRect(60, 350, 630, 56);
  context.fillStyle = "#23433a";
  for (const [index, heading] of ["الخامة", "الكمية", "سعر الوحدة"].entries())
    context.fillText(heading, 665 - index * 210, 387);
  for (const [index, item] of items.entries()) {
    const height = 449 + index * 37;
    context.fillText(item.description || "—", 665, height);
    context.fillText([item.quantity, item.unit].filter(Boolean).join(" "), 455, height);
    context.fillText(item.unit_price || "—", 245, height);
  }
  context.strokeStyle = "#b8cfc0";
  context.beginPath();
  context.moveTo(60, 600);
  context.lineTo(690, 600);
  context.stroke();
  context.font = '700 24px "Cairo", sans-serif';
  context.fillText("الإجمالي: " + (header.total_amount || "—") + " EGP", 680, 656);
  context.font = '400 22px "Cairo", sans-serif';
  context.fillText("المدفوع: " + (header.paid_amount || "0.00") + " EGP", 680, 707);
  context.font = '400 18px "Cairo", sans-serif';
  context.fillText("عينة للاختبار ببيانات غير حقيقية", 680, 839);
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Demo invoice could not be drawn."))),
      "image/png",
    ),
  );
}
