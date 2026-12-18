import {fields,pos,extract,verify,readDocument} from './core.mjs';
const $=s=>document.querySelector(s), rows=[];
let active=null,busy=false;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const cash=n=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(n/100);
const samples=[
 ['matched.pdf','01 · Matched PDF'],['scan.png','02 · Scanned invoice'],['receipt-gap.pdf','03 · Goods receipt exception'],
 ['bad-total.pdf','04 · GST arithmetic exception'],['reused-number.pdf','05 · Same invoice, new file']
];
const notice=(s,error=false)=>{const el=$('#progress');el.hidden=!s;el.className='notice '+(error?'error':'ok');el.textContent=s;};
function dashboard(){
 $('#stats').innerHTML=[['Total ingested',rows.length],['Pending review',rows.filter(r=>r.status==='Pending review').length],['Approved',rows.filter(r=>r.status==='Approved').length]]
  .map(([a,b])=>'<div><span>'+a+'</span><strong>'+b+'</strong></div>').join('');
 $('#history').innerHTML=rows.length?'<div class="table"><table><thead><tr><th>Document</th><th>Vendor</th><th>Invoice</th><th>Amount (INR)</th><th>Status</th></tr></thead><tbody>'+
 [...rows].reverse().map(r=>'<tr><td><button type="button" class="secondary" data-review="'+r.id+'">#'+r.id+' · '+esc(r.name)+'</button></td><td>'+esc(r.values.vendor||'Not extracted')+'</td><td>'+esc(r.values.invoice_number||'—')+'</td><td>'+esc(r.values.total||'—')+'</td><td><span class="badge">'+r.status+'</span></td></tr>').join('')+'</tbody></table></div>':'<p>No invoices yet. Try the matched PDF to see a complete review.</p>';
}
$('#samples').innerHTML=samples.map(([file,label])=>'<button type="button" class="secondary" data-sample="'+file+'">'+label+'</button>').join('');
$('#register').innerHTML='<div class="table"><table><thead><tr><th>Purchase order</th><th>Vendor</th><th>Ordered</th><th>Received</th><th>Unit price</th><th>Receipt</th></tr></thead><tbody>'+
 Object.entries(pos).map(([id,p])=>'<tr><td>'+id+'</td><td>'+p.vendor+'</td><td>'+p.ordered+'</td><td>'+p.received+'</td><td>'+cash(p.unit)+'</td><td>'+p.receipt+'</td></tr>').join('')+'</tbody></table></div>';
function setBusy(on){busy=on;document.querySelectorAll('#upload button,#samples button').forEach(b=>b.disabled=on);}
async function ingest(load){
 if(busy)return;
 setBusy(true);
 try{
  notice('Reading invoice…');
  const file=await load();
  if(!file||file.size>10*1024*1024)throw new Error('Choose an invoice under 10 MB.');
  const buffer=await file.arrayBuffer();
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buffer)),b=>b.toString(16).padStart(2,'0')).join('');
  const {pages,method}=await readDocument(buffer,file,notice);
  const {values,evidence}=extract(pages);
  const row={id:rows.length+1,name:file.name,hash,values,evidence,originals:{...values},method,
   status:'Pending review',audit:[['Extracted',Object.keys(values).length+' of '+Object.keys(fields).length+' fields captured.']]};
  rows.push(row);active=row;dashboard();notice('');renderReview('',true);
 }catch(e){notice(e?.name==='PasswordException'?'Use an unlocked PDF.':e instanceof Error?e.message:'Could not read the document.',true);$('#progress').scrollIntoView({block:'center'});}
 finally{setBusy(false);}
}
function renderReview(message='',scroll=false,error=false){
 const section=$('#review');
 if(!active){section.hidden=true;return;}
 const r=active, {errors,po}=verify(r.values,r,rows), pending=r.status==='Pending review';
 const form=Object.entries(fields).map(([k,[label]])=>{
  const evidence=r.evidence[k], edited=(r.originals[k]??'')!==(r.values[k]??'');
  return '<div class="field"><label for="'+k+'">'+label+'</label><input id="'+k+'" name="'+k+'" maxlength="120" value="'+esc(r.values[k])+'"'+(pending?'':' readonly')+'>'+
   (evidence?'<small>Page '+evidence.page+' · '+esc(r.method)+(edited?' · edited':'')+'<br><q>'+esc(evidence.quote)+'</q></small>':'<small>No automatic evidence. Verify against the source.</small>')+'</div>';
 }).join('');
 section.hidden=false;
 section.innerHTML='<section class="hero review-hero"><a href="#app">↑ Review queue</a><div class="eyebrow">DOCUMENT #'+r.id+' / '+esc(r.method.toUpperCase())+'</div><h1>Review invoice</h1><p>'+esc(r.name)+' · <span class="badge">'+r.status+'</span></p></section>'+
 (message?'<p class="notice '+(error?'error':'ok')+'" role="status">'+esc(message)+'</p>':'')+
 '<div class="grid review"><section class="card"><h2>Invoice fields</h2><p>Check values against the displayed evidence. Editing a field does not alter its original evidence.</p><form id="review-form">'+form+
 (pending?'<label for="reason">Rejection reason (only if rejecting)</label><input id="reason" name="reason" maxlength="240"><div class="actions"><button name="action" value="save" class="secondary">Save changes</button><button name="action" value="approve">Approve invoice</button><button name="action" value="reject" class="danger">Reject invoice</button></div>':'')+
 '</form>'+(r.status==='Approved'?'<button type="button" data-export>Download ERP staging JSON</button>':'')+'</section><div class="stack"><section class="card"><h2>Validation</h2>'+
 (errors.length?'<p class="notice error"><strong>'+errors.length+' exception'+(errors.length===1?'':'s')+' to review</strong></p><ul>'+errors.map(e=>'<li>'+esc(e)+'</li>').join('')+'</ul>':'<p class="notice ok">No exceptions in the current checks.</p>')+
 '</section><section class="card"><h2>Three-way match</h2><p>Invoice → Purchase order → Goods receipt</p>'+
 (po?'<dl><dt>PO vendor</dt><dd>'+po.vendor+'</dd><dt>Ordered</dt><dd>'+po.ordered+' units</dd><dt>Received</dt><dd>'+po.received+' units</dd><dt>Receipt</dt><dd>'+po.receipt+'</dd><dt>PO unit price</dt><dd>'+cash(po.unit)+'</dd></dl>':'<p>No purchase order linked.</p>')+
 '</section><section class="card"><h2>Audit history</h2><ol class="audit">'+[...r.audit].reverse().map(([action,detail])=>'<li><strong>'+esc(action)+'</strong><br>'+esc(detail)+'</li>').join('')+'</ol></section></div></div>';
 if(scroll)section.scrollIntoView({block:'start'});
}
$('#upload').addEventListener('submit',e=>{e.preventDefault();const f=$('#invoice').files[0];ingest(async()=>f);});
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.sample)ingest(async()=>{
  const n=b.dataset.sample,response=await fetch('/samples/'+n);
  if(!response.ok)throw new Error('This sample could not load. Try uploading a file.');
  const blob=await response.blob();return new File([blob],n,{type:blob.type});
 });
 if(b.dataset.review){active=rows.find(r=>r.id===Number(b.dataset.review));renderReview('',true);}
 if('export' in b.dataset&&active?.status==='Approved'){
  const r=active,payload={mode:'simulation-only',schema_version:1,currency:'INR',review_id:r.id,supplier_invoice:r.values,goods_receipt:pos[r.values.po_number].receipt};
  const u=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=u;a.download='staging-invoice-'+r.id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
});
$('#review').addEventListener('submit',e=>{
 e.preventDefault();if(!active||active.status!=='Pending review')return;
 const data=new FormData(e.target),action=e.submitter?.value??'save',r=active;
 let message='',error=false;
 if(action==='reject'){
  const reason=String(data.get('reason')??'').trim();
  if(!reason){renderReview('Enter a reason before rejecting.',true,true);return;}
  r.status='Rejected';r.audit.push(['Rejected',reason]);message='Invoice rejected. Nothing was exported.';
 }else{
  const raw=Object.fromEntries(Object.keys(fields).map(k=>[k,String(data.get(k)??'').trim()]));
  const {v,errors}=verify(raw,r,rows);
  const next={...raw,...v},changed=Object.keys(fields).filter(k=>(r.values[k]??'')!==next[k]);
  if(changed.length)r.audit.push(['Fields edited',changed.map(k=>fields[k][0]).join(', ')]);
  r.values=next;
  if(action==='approve'&&errors.length){r.audit.push(['Approval blocked',errors.length+' exception(s) remain.']);message='Changes saved, but approval is blocked.';error=true;}
  else if(action==='approve'){r.status='Approved';r.audit.push(['Approved','Checks passed. Ready for simulated staging.']);message='Approved for simulated ERP staging.';}
  else message='Review changes saved.';
 }
 dashboard();renderReview(message,true,error);
});
dashboard();
