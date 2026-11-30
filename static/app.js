"use strict";
const $=id=>document.getElementById(id);
const fieldNames=["invoice_id","issue_date","expected_net","expected_tax","expected_gross"];
const partyFields=["name","street","city","postcode","country","vat_id"];
let busy=false, validated=false;
function setBusy(value){busy=value; for(const id of ["demo","pdf","validate","add-line"]) $(id).disabled=value; $("export").disabled=value||!validated;for(const element of $("review-form").querySelectorAll("input,.remove"))element.disabled=value;}
function invalidate(){validated=false;$("export").disabled=true;$("result-chip").textContent="Not checked";for(const name of ["net","tax","gross"]) $(name).textContent="—";$("issues").replaceChildren();}
function addLine(data={}){
 const tr=document.createElement("tr");
 const fields=[["description","text","Description","",null],["quantity","number","Quantity","1",".001"],["unit_price","number","Unit price","0",".01"],["vat_rate","number","VAT rate","",".01"]];
 for(const [key,type,label,defaultValue,step] of fields){
  const td=document.createElement("td"),input=document.createElement("input");input.type=type;input.dataset.field=key;input.setAttribute("aria-label",label);input.value=data[key]??defaultValue;
  if(step){input.step=step;input.min=key==="unit_price"?"0":step;if(key==="vat_rate")input.max="100";}else input.maxLength=400;
  td.append(input);tr.append(td);
 }
 const td=document.createElement("td"),button=document.createElement("button");button.type="button";button.className="remove";button.textContent="×";button.setAttribute("aria-label","Remove line");button.addEventListener("click",()=>{tr.remove();$("confirmed").checked=false;invalidate();});td.append(button);tr.append(td);$("lines").append(tr);invalidate();
}
function formData(){
 const draft={currency:"EUR",confirmed:$("confirmed").checked};
 for(const f of fieldNames) draft[f]=$(f).value|| (f==="invoice_id"?"":null);
 for(const party of ["supplier","customer"]){draft[party]={};for(const f of partyFields) draft[party][f]=$(party+"_"+f).value.trim();}
 draft.lines=Array.from($("lines").children, tr=>Object.fromEntries(Array.from(tr.querySelectorAll("input"), i=>[i.dataset.field,i.value])));
 return draft;
}
function displaySource(result, title){
 $("source-status").textContent=title;
 $("evidence").replaceChildren();
 for(const item of result.evidence){const span=document.createElement("span");span.textContent=item.source; $("evidence").append(span);}
 $("raw").textContent=result.text;$("raw-area").hidden=false;
 // A newly imported invoice must not retain data from a previous invoice.
 const draft=result.draft||result.fields;
 for(const f of fieldNames) $(f).value=draft[f]??"";
 for(const party of ["supplier","customer"]) for(const f of partyFields) $(party+"_"+f).value=draft[party]?.[f]??(f==="country"?"DE":"");
 $("lines").replaceChildren();for(const line of draft.lines||[]) addLine(line);if(!$("lines").children.length)addLine();
 $("confirmed").checked=false;invalidate();
}
async function call(path,options={}){
 const response=await fetch(path,options);
 if(!response.ok){let detail;try{detail=(await response.json()).detail;}catch(_){}if(Array.isArray(detail))detail=detail.map(x=>x.loc.slice(1).join(".")+": "+x.msg).join("; ");throw new Error(typeof detail==="string"?detail:"Request failed.");}
 return response;
}
async function importSource(loader,title){
 if(busy)return;setBusy(true);$("confirmed").checked=false;invalidate();$("source-status").textContent="Reading source…";
 try{displaySource(await (await loader()).json(),title);}
 catch(e){$("source-status").textContent=e.message;}
 finally{setBusy(false);}
}
$("demo").addEventListener("click",()=>importSource(()=>call("/api/demo"),"Fictional example loaded — verify the source and confirm."));
function upload(file){if(!file||busy)return;if(file.size>10*1024*1024){$("source-status").textContent="The file exceeds 10 MB.";return;}importSource(()=>call("/api/extract",{method:"POST",body:file,headers:{"Content-Type":"application/pdf"}}),"Extracted "+file.name+" — verify all candidate values and add missing details.");}
$("pdf").addEventListener("change", e=>{upload(e.target.files[0]);e.target.value="";});
$("drop").addEventListener("keydown",e=>{if(["Enter"," "].includes(e.key)&&!busy){e.preventDefault();$("pdf").click();}});
for(const event of ["dragenter","dragover"])$("drop").addEventListener(event,e=>{e.preventDefault();$("drop").classList.add("dragover");});
for(const event of ["dragleave","drop"])$("drop").addEventListener(event,e=>{e.preventDefault();$("drop").classList.remove("dragover");});
$("drop").addEventListener("drop",e=>upload(e.dataTransfer.files[0]));
$("add-line").addEventListener("click",()=>{if($("lines").children.length<100){addLine();$("confirmed").checked=false;}});
$("review-form").addEventListener("input",e=>{if(e.target.id!=="confirmed") $("confirmed").checked=false;invalidate();});
function showIssue(message){$("issues").textContent=message;$("result-chip").textContent="Review needed";}
function formatAmount(value){return new Intl.NumberFormat("en-IE",{style:"currency",currency:"EUR"}).format(Number(value));}
async function check(){if(busy)return;setBusy(true);try{
 const response=await call("/api/validate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(formData())});
 const data=await response.json();validated=data.valid;
 for(const key of ["net","tax","gross"])$(key).textContent=formatAmount(data.totals[key]);
 $("result-chip").textContent=data.valid?"Checks passed":"Review needed";
 $("issues").replaceChildren();
 if(data.issues.length){const ul=document.createElement("ul");for(const issue of data.issues){const li=document.createElement("li");li.textContent=issue;ul.append(li);}$("issues").append(ul);}
 else $("issues").textContent="Selected arithmetic and completeness checks passed. This is not a standard-compliance validation.";
 }catch(e){validated=false;showIssue(e.message);}finally{setBusy(false);}}
$("review-form").addEventListener("submit",e=>{e.preventDefault();check();});
$("export").addEventListener("click",async()=>{if(busy||!validated)return;setBusy(true);try{
 const res=await call("/api/export",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(formData())});
 const blob=await res.blob(),url=URL.createObjectURL(blob),link=document.createElement("a");link.href=url;link.download="invoice-draft.xml";document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(e){validated=false;showIssue(e.message);}finally{setBusy(false);}});
addLine();
