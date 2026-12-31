// Fictional contract corpus and local PDF text extraction for the public showcase.
import type { DemoInvoice } from "./store";
import type { Identity } from "../shared/api/types";

export type ContractPage = { page: number; section: string; passage: string };
export type ContractSample = { ref: string; supplier: string; tenant: "copper" | "nile"; days: number; delivery: number; penalty: string };
export const contractSamples: ContractSample[] = [
  {ref:"BAYAN-CU-2026-01",supplier:"أحمد حسن",tenant:"copper",days:30,delivery:14,penalty:"1%"},
  {ref:"BAYAN-ST-2026-02",supplier:"أحمد سعيد",tenant:"copper",days:45,delivery:21,penalty:"0.5%"},
  {ref:"BAYAN-AL-2026-03",supplier:"شركة المدار للألمنيوم",tenant:"copper",days:60,delivery:10,penalty:"1%"},
  {ref:"BAYAN-PK-2026-04",supplier:"شركة الأفق للتعبئة",tenant:"copper",days:30,delivery:7,penalty:"0.5%"},
  {ref:"BAYAN-NL-2026-01",supplier:"خالد إبراهيم",tenant:"nile",days:30,delivery:14,penalty:"1%"},
  {ref:"BAYAN-NL-2026-02",supplier:"شركة المدار للألمنيوم",tenant:"nile",days:45,delivery:21,penalty:"0.5%"},
];

export function samplePages(sample: ContractSample): ContractPage[] {
  return [
    {page:1,section:"Payment terms / شروط السداد",passage:"Payment is due within "+sample.days+" calendar days of receipt and approval of a valid invoice. All payments are in EGP."},
    {page:2,section:"Delivery / التسليم",passage:"The supplier shall deliver within "+sample.delivery+" calendar days of the purchase order. Goods must meet the agreed specifications and pass inspection."},
    {page:3,section:"Late delivery / غرامة التأخير",passage:"Late delivery is subject to a penalty of "+sample.penalty+" of the delayed order value per week, subject to a maximum of 5%."},
  ];
}

export function seedContracts(account: Identity, tenant: ContractSample["tenant"]): DemoInvoice[] {
  return contractSamples.filter(sample=>sample.tenant===tenant).map((sample,index)=>{
    const date = "2026-10-"+String(20+index).padStart(2,"0")+"T10:00:00.000Z";
    return {
      document:{id:`contract-${sample.ref}`,filename:sample.ref+".pdf",type:"contract",status:"indexed",created_at:date,
        updated_at:date,uploaded_by:{id:account.user.id,display_name:account.user.display_name},failure_code:null,flags_summary:null,purchase_order_id:null},
      revision:1,values:{header:{supplier_name:null,invoice_number:null,invoice_date:null,currency:"EGP",tax_amount:null,discount_amount:null,total_amount:null,paid_amount:null},supplier_id:null,items:[]},
      original:null,contractPages:samplePages(sample),contractSupplier:sample.supplier,contractAsset:"/contracts/"+sample.ref+".pdf"
    };
  });
}

export async function readContractPDF(file: Blob): Promise<ContractPage[]> {
  const {pdfjs}=await import("react-pdf");
  const {default:workerUrl}=await import("pdfjs-dist/build/pdf.worker.min.mjs?url");
  pdfjs.GlobalWorkerOptions.workerSrc=workerUrl;
  const task=pdfjs.getDocument({data:new Uint8Array(await file.arrayBuffer())});
  try {
    const doc=await task.promise;
    if(doc.numPages>80) return [];
    const pages:ContractPage[]=[];
    for(let page=1;page<=doc.numPages;page++){
      const pdfPage=await doc.getPage(page);
      const content=await pdfPage.getTextContent();
      const passage=content.items.map(item=>"str" in item?item.str:"").join(" ").trim();
      if(passage) pages.push({page,section:"صفحة "+page,passage});
    }
    return pages;
  } finally { await task.destroy(); }
}
