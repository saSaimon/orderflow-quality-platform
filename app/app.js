"use strict";
const q=id=>document.querySelector('[data-testid="'+id+'"]');
const by=id=>document.getElementById(id);
let token=null,page=1,total=0,pending=null,filter="all",search="";
let sessionGeneration=0,listGeneration=0,confirmationGeneration=0,lastListError=null;
const pageSize=5;
function message(text){q("message").textContent=text;}
function ownsSession(owner,generation){return owner!==null&&token===owner&&sessionGeneration===generation;}
async function api(path,options={},owner=token){
 const res=await fetch(path,{...options,headers:{"Authorization":"Bearer "+owner,"Content-Type":"application/json",...(options.headers||{})}});
 const json=await res.json();if(!res.ok)throw new Error(json.error||"Request failed");return json;
}
function clearList(loading=false){
 total=0;q("order-table").querySelector("tbody").replaceChildren();
 q("order-table").setAttribute("aria-busy",String(loading));
 q("empty-state").hidden=true;q("previous-page").disabled=true;q("next-page").disabled=true;
 q("page-label").textContent="";q("list-status").textContent=loading?"Loading orders…":"";
}
function clearPreviousListError(){
 if(lastListError!==null&&q("message").textContent===lastListError)message("");
 lastListError=null;
}
function cell(row,value,id){const td=document.createElement("td");td.textContent=value;if(id)td.dataset.testid=id;row.append(td);return td;}
function rowFor(order,owner,generation,requestGeneration){
 const row=document.createElement("tr");row.dataset.testid="order-row";row.dataset.orderId=order.id;
 cell(row,order.id,"order-id");cell(row,order.product,"order-product");cell(row,order.customer,"order-customer");cell(row,(order.total_cents/100).toFixed(2),"order-total");cell(row,order.status,"order-status");
 const action=cell(row,"");if(owner.endsWith("-manager")&&order.status==="processing"){
 const b=document.createElement("button");b.type="button";b.dataset.testid="cancel-order";b.textContent="Cancel";b.addEventListener("click",()=>{
 if(!ownsSession(owner,generation)||requestGeneration!==listGeneration||!row.isConnected)return;
 confirmationGeneration++;pending=order.id;by("confirm-text").textContent="Cancel order "+order.id+"?";by("confirm-panel").hidden=false;
 });action.append(b);}
 return row;
}
async function load(){
 if(token===null)return;
 // Capture an immutable request identity. A token alone is insufficient when the same
 // account signs out and back in; a monotonically increasing session ID handles that.
 const owner=token,generation=sessionGeneration,requestGeneration=++listGeneration;
 const requestedPage=page,requestedFilter=filter,requestedSearch=search;
 const current=()=>ownsSession(owner,generation)&&requestGeneration===listGeneration;
 clearPreviousListError();clearList(true);
 try{
 const params=new URLSearchParams({status:requestedFilter,search:requestedSearch,page:String(requestedPage),limit:String(pageSize)});
 const data=await api("/api/orders?"+params,{},owner);
 // A delayed result (including an earlier request in the same session) must never
 // render, change pagination, clear loading state or emit an error for the latest request.
 if(!current())return;
 total=data.total;
 q("order-table").querySelector("tbody").replaceChildren(...data.items.map(order=>rowFor(order,owner,generation,requestGeneration)));
 q("empty-state").hidden=data.items.length!==0;q("previous-page").disabled=requestedPage<=1;q("next-page").disabled=requestedPage*pageSize>=total;
 q("page-label").textContent="Page "+requestedPage+" of "+Math.max(1,Math.ceil(total/pageSize))+" ("+total+" orders)";
 q("list-status").textContent="";
 }catch(e){
 if(!current())return;
 clearList(false);lastListError=e.message;message(e.message);q("list-status").textContent="Could not load orders: "+e.message;
 }finally{
 if(current())q("order-table").setAttribute("aria-busy","false");
 }
}
function hideConfirm(){confirmationGeneration++;pending=null;by("confirm-panel").hidden=true;}
q("login").addEventListener("click",async()=>{
 sessionGeneration++;listGeneration++;token=q("account").value;page=1;filter="all";search="";hideConfirm();
 q("order-filter").value="all";q("order-search").value="";q("identity").textContent=token;
 by("login-panel").hidden=true;by("workspace").hidden=false;by("session").hidden=false;q("create-form").hidden=!token.endsWith("-manager");message("Signed in");await load();
});
q("logout").addEventListener("click",()=>{
 sessionGeneration++;listGeneration++;token=null;hideConfirm();clearPreviousListError();clearList(false);
 by("login-panel").hidden=false;by("workspace").hidden=true;by("session").hidden=true;q("identity").textContent="";
 q("customer").value="";q("quantity").value="1";q("product").value="LAMP";message("Signed out");
});
q("apply-filter").addEventListener("click",()=>{if(!token)return;page=1;filter=q("order-filter").value;search=q("order-search").value;hideConfirm();load();});
q("previous-page").addEventListener("click",()=>{if(token&&page>1){page--;hideConfirm();load();}});
q("next-page").addEventListener("click",()=>{if(token&&page*pageSize<total){page++;hideConfirm();load();}});
q("create-form").addEventListener("submit",async e=>{
 e.preventDefault();const owner=token,generation=sessionGeneration,requestAtSubmit=listGeneration;
 if(!owner||!owner.endsWith("-manager"))return;
 try{
 const key=globalThis.crypto?.randomUUID?.()||"run-"+Date.now()+"-"+Math.random();
 const order=await api("/api/orders",{method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify({sku:q("product").value,quantity:Number(q("quantity").value),customer:q("customer").value})},owner);
 if(!ownsSession(owner,generation))return;
 // Preserve a filter applied after submit, rather than replacing a user's newer selection.
 if(requestAtSubmit===listGeneration){page=1;filter="all";search="";q("order-filter").value="all";q("order-search").value="";}
 q("customer").value="";hideConfirm();message("Order created: "+order.id);await load();
 }catch(err){if(ownsSession(owner,generation))message(err.message);}
});
q("confirm-cancel").addEventListener("click",async()=>{
 const owner=token,generation=sessionGeneration,requestConfirmation=confirmationGeneration,id=pending;
 if(!owner||!owner.endsWith("-manager")||!id)return;
 try{
 await api("/api/orders/"+encodeURIComponent(id)+"/cancel",{method:"POST",body:JSON.stringify({confirmed:true})},owner);
 if(!ownsSession(owner,generation))return;
 if(requestConfirmation===confirmationGeneration)hideConfirm();
 message("Order cancelled: "+id);await load();
 }catch(e){
 if(!ownsSession(owner,generation))return;
 if(requestConfirmation===confirmationGeneration)hideConfirm();message(e.message);
 }
});
q("dismiss-cancel").addEventListener("click",()=>{hideConfirm();message("Cancellation dismissed");});
