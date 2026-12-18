export const fields = {
 invoice_number:['Invoice number','invoice\\s*(?:no\\.?|number|id|#)'],
 vendor:['Vendor','vendor(?:\\s*name)?|supplier(?:\\s*name)?|seller'],
 invoice_date:['Invoice date','invoice\\s*date|issued\\s*on|date'],
 gstin:['Vendor GSTIN','(?:vendor\\s*|supplier\\s*)?GSTIN'],
 po_number:['Purchase order','PO(?:\\s*(?:no\\.?|number|#))?|purchase\\s*order(?:\\s*(?:no\\.?|number|#))?'],
 quantity:['Billed quantity','(?:billed\\s+)?(?:quantity|qty)'],
 subtotal:['Subtotal (INR)','sub\\s*total|taxable\\s*(?:value|amount)'],
 tax:['GST (INR)','(?:total\\s*)?(?:GST|tax)(?:\\s+amount)?'],
 total:['Grand total (INR)','(?:grand\\s+|invoice\\s+)?total(?:\\s+amount)?|amount\\s+due']
};
export const pos={
 'PO-1042':{vendor:'Acme Office Supply',ordered:10,received:10,unit:100000,receipt:'GR-20051'},
 'PO-2098':{vendor:'Deccan Office Supplies',ordered:25,received:25,unit:50000,receipt:'GR-20052'},
 'PO-3071':{vendor:'Riverline Logistics',ordered:24,received:18,unit:10000,receipt:'GR-20053'}
};
const norm=s=>String(s??'').toLowerCase().replace(/[^a-z0-9]/g,'');
const cash=new Set(['subtotal','tax','total']);
const cents=s=>Math.round(Number(s)*100);
export function clean(k, input) {
 let s=String(input??'').trim(); if(!s||s.length>120)return '';
 if(cash.has(k)){
  s=s.replace(/^(?:INR|Rs\.?|₹)\s*/i,'');
  if(!/^\d[\d,]*(?:\.\d{1,2})?$/.test(s))return '';
  const n=Number(s.replaceAll(',','')); return Number.isFinite(n)&&n<=1e9?n.toFixed(2):'';
 }
 if(k==='quantity') return /^[0-9]{1,7}$/.test(s)&&Number(s)>0?String(Number(s)):'';
 if(k==='gstin') {s=s.toUpperCase().replaceAll(' ','');return /^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z1-9]Z[A-Z0-9]$/.test(s)?s:'';}
 if(k==='invoice_number'||k==='po_number')return /^[A-Z0-9_/-]{1,40}$/i.test(s)?s.toUpperCase():'';
 if(k==='invoice_date'){
  if(/^\d{2}[/-]\d{2}[/-]\d{4}$/.test(s))s=s.split(/[/-]/).reverse().join('-');
  if(!/^\d{4}-\d{2}-\d{2}$/.test(s))return '';
  const dt=new Date(s+'T00:00:00Z');
  return !Number.isNaN(dt.getTime())&&dt.toISOString().slice(0,10)===s?s:'';
 }
 return s;
}
export function extract(pages){
 const values={}, evidence={};
 for(const [k,[,pattern]] of Object.entries(fields)) {
  const result=new Map(), sep=k==='vendor'?'\\s*[:=]\\s*':'(?:\\s*[:=]\\s*|\\s+)';
  const inline=new RegExp('^(?:'+pattern+')'+sep+'(.+)$','i');
  const label=new RegExp('^(?:'+pattern+')\\s*:?$','i');
  pages.forEach((page,index)=>{
   const lines=page.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
   lines.forEach((line,i)=>{
    const m=inline.exec(line); let quote=line, value=m?.[1];
    if(!m&&label.test(line)&&lines[i+1]&&!(k==='vendor'&&lines[i+1].includes(':'))) {value=lines[i+1];quote+='\n'+value;}
    const v=clean(k,value); if(v&&!result.has(v))result.set(v,{page:index+1,quote});
   });
  });
  if(result.size===1){const [v,e]=result.entries().next().value;values[k]=v;evidence[k]=e;}
 }
 return {values,evidence};
}
export function verify(raw, row, rows) {
 const v={}, errors=[];
 for(const [k,[label]] of Object.entries(fields)){const s=clean(k,raw[k]); if(s)v[k]=s;else errors.push('Missing or invalid '+label+'.');}
 if([...cash].every(k=>v[k])&&Math.abs(cents(v.subtotal)+cents(v.tax)-cents(v.total))>1)errors.push('Subtotal + GST does not equal grand total.');
 const po=pos[v.po_number];
 const active=rows.filter(o=>o.id!==row.id&&o.status!=='Rejected');
 if(!po) errors.push('No matching purchase order in the simulated register.');
 else {
  if(v.vendor&&norm(v.vendor)!==norm(po.vendor))errors.push('Vendor does not match the purchase order.');
  const qty=Number(v.quantity);
  const approvedQty=active.filter(o=>o.status==='Approved'&&o.values.po_number===v.po_number).reduce((sum,o)=>sum+Number(o.values.quantity),0);
  if(qty>po.ordered)errors.push('Billed quantity exceeds ordered quantity.');
  if(qty>po.received)errors.push('Billed quantity exceeds received quantity.');
  else if(qty+approvedQty>po.received)errors.push('Billed quantity exceeds the remaining receipt balance.');
  if(qty&&v.subtotal&&cents(v.subtotal)!==qty*po.unit)errors.push('Subtotal does not match billed quantity × PO unit price.');
 }
 const candidates=active.filter(o=>o.id<row.id||o.status==='Approved');
 const dup=candidates.find(o=>o.hash===row.hash||(v.vendor&&v.invoice_number&&norm(o.values.vendor)===norm(v.vendor)&&norm(o.values.invoice_number)===norm(v.invoice_number)));
 if(dup)errors.push(dup.hash===row.hash?'Identical file already exists (review #'+dup.id+').':'Same vendor and invoice number as review #'+dup.id+'.');
 return {v,errors,po};
}

let tesseract;
async function ocr(input, report) {
 if(!tesseract) {
  tesseract=new Promise((resolve,reject)=>{
   const tag=document.createElement('script'); tag.src='/vendor/tesseract.min.js';
   tag.onload=()=>resolve(window.Tesseract); tag.onerror=()=>reject(new Error('OCR engine could not load.'));document.head.append(tag);
  }).catch(e=>{tesseract=null;throw e;});
 }
 const engine=await tesseract;
 const worker=await engine.createWorker('eng',1,{workerPath:'/vendor/worker.min.js',
  corePath:'/vendor/core',langPath:'/vendor',workerBlobURL:false,cacheMethod:'none',
  logger:m=>{if(m.status==='recognizing text')report('Reading scan… '+Math.round(m.progress*100)+'%');}});
 try {
  await worker.setParameters({tessedit_pageseg_mode:'6'});
  return (await worker.recognize(input)).data.text.slice(0,16000);
 } finally {await worker.terminate();}
}
export async function readDocument(buffer, file, report){
 const header=new Uint8Array(buffer.slice(0,8)), giflessPNG=header[0]===137&&header[1]===80&&header[2]===78&&header[3]===71, jpeg=header[0]===255&&header[1]===216;
 if(new TextDecoder().decode(header).startsWith('%PDF-')){
  const lib=await import('/vendor/pdf.mjs');
  lib.GlobalWorkerOptions.workerSrc='/vendor/pdf.worker.mjs';
  const task=lib.getDocument({data:new Uint8Array(buffer.slice(0)),isEvalSupported:false,
   standardFontDataUrl:'/vendor/standard_fonts/',cMapUrl:'/vendor/cmaps/',wasmUrl:'/vendor/wasm/'});
  const pages=[], methods=new Set();
  try{
   const doc=await task.promise;
   if(doc.numPages>8)throw new Error('Use a PDF with no more than 8 pages.');
   for(let i=1;i<=doc.numPages;i++){
    const p=await doc.getPage(i), content=await p.getTextContent();
    let lastY, text='';
    for(const line of content.items){
     if(typeof line.str!=='string')continue;
     const y=line.transform[5]; if(lastY!==undefined&&Math.abs(y-lastY)>2)text+='\n';
     text+=line.str+(line.hasEOL?'\n':' '); lastY=y;
    }
    if((text.match(/\w/g)||[]).length<35){
     const size=p.getViewport({scale:1});
     const viewport=p.getViewport({scale:Math.min(2.5,1800/Math.max(size.width,size.height))});
     const canvas=document.createElement('canvas');canvas.width=Math.ceil(viewport.width);canvas.height=Math.ceil(viewport.height);
     await p.render({canvas,viewport}).promise; text=await ocr(canvas,report); methods.add('OCR');
    } else methods.add('PDF text');
    pages.push(text.slice(0,16000));
   }
   return {pages,method:[...methods].join(' + ')};
  }finally{await task.destroy();}
 }
 if(!giflessPNG&&!jpeg)throw new Error('Choose an unlocked PDF, PNG or JPEG.');
 const bitmap=await createImageBitmap(file);
 try{
  if(bitmap.width*bitmap.height>16000000)throw new Error('Use an image under 16 megapixels.');
  const scale=Math.min(1,2100/Math.max(bitmap.width,bitmap.height));
  const canvas=document.createElement('canvas');canvas.width=Math.ceil(bitmap.width*scale);canvas.height=Math.ceil(bitmap.height*scale);
  canvas.getContext('2d',{alpha:false}).drawImage(bitmap,0,0,canvas.width,canvas.height);
  return {pages:[await ocr(canvas,report)],method:'OCR'};
 }finally{bitmap.close();}
}
