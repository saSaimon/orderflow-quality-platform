"use strict";
const q=id=>document.querySelector('[data-testid="'+id+'"]');
const by=id=>document.getElementById(id);
let token=null,page=1,total=0,pending=null,filter="all",search="";
const pageSize=5;
function message(text){q("message").textContent=text;}
async function api(path,options={}){
 const res=await fetch(path,{...options,headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json",...(options.headers||{})}});
 const json=await res.json();if(!res.ok)throw new Error(json.error||"Request failed");return json;
}
function cell(row,value,id){const td=document.createElement("td");td.textContent=value;if(id)td.dataset.testid=id;row.append(td);return td;}
function rowFor(order){
 const row=document.createElement("tr");row.dataset.testid="order-row";row.dataset.orderId=order.id;
 cell(row,order.id,"order-id");cell(row,order.product,"order-product");cell(row,order.customer,"order-customer");cell(row,(order.total_cents/100).toFixed(2),"order-total");cell(row,order.status,"order-status");
 const action=cell(row,"");if(token.endsWith("-manager")&&order.status==="processing"){
 const b=document.createElement("button");b.type="button";b.dataset.testid="cancel-order";b.textContent="Cancel";b.addEventListener("click",()=>{pending=order.id;by("confirm-text").textContent="Cancel order "+order.id+"?";by("confirm-panel").hidden=false;});action.append(b);}
 return row;
}
async function load(){
 try{const params=new URLSearchParams({status:filter,search,page:String(page),limit:String(pageSize)});
 const data=await api("/api/orders?"+params);total=data.total;
 const body=q("order-table").querySelector("tbody");body.replaceChildren(...data.items.map(rowFor));
 q("empty-state").hidden=data.items.length!==0;q("previous-page").disabled=page<=1;q("next-page").disabled=page*pageSize>=total;
 q("page-label").textContent="Page "+page+" of "+Math.max(1,Math.ceil(total/pageSize))+" ("+total+" orders)";
 }catch(e){message(e.message);}
}
function hideConfirm(){pending=null;by("confirm-panel").hidden=true;}
q("login").addEventListener("click",async()=>{token=q("account").value;page=1;filter="all";search="";q("order-filter").value="all";q("order-search").value="";q("identity").textContent=token;
 by("login-panel").hidden=true;by("workspace").hidden=false;by("session").hidden=false;q("create-form").hidden=!token.endsWith("-manager");message("Signed in");await load();});
q("logout").addEventListener("click",()=>{token=null;hideConfirm();by("login-panel").hidden=false;by("workspace").hidden=true;by("session").hidden=true;q("order-table").querySelector("tbody").replaceChildren();message("Signed out");});
q("apply-filter").addEventListener("click",()=>{page=1;filter=q("order-filter").value;search=q("order-search").value;hideConfirm();load();});
q("previous-page").addEventListener("click",()=>{if(page>1){page--;hideConfirm();load();}});
q("next-page").addEventListener("click",()=>{if(page*pageSize<total){page++;hideConfirm();load();}});
q("create-form").addEventListener("submit",async e=>{e.preventDefault();try{
 const key=globalThis.crypto?.randomUUID?.()||"run-"+Date.now()+"-"+Math.random();
 const order=await api("/api/orders",{method:"POST",headers:{"Idempotency-Key":key},body:JSON.stringify({sku:q("product").value,quantity:Number(q("quantity").value),customer:q("customer").value})});
 page=1;filter="all";search="";q("order-filter").value="all";q("order-search").value="";q("customer").value="";message("Order created: "+order.id);await load();
 }catch(err){message(err.message);}});
q("confirm-cancel").addEventListener("click",async()=>{if(!pending)return;const id=pending;try{await api("/api/orders/"+encodeURIComponent(id)+"/cancel",{method:"POST",body:JSON.stringify({confirmed:true})});hideConfirm();message("Order cancelled: "+id);await load();}catch(e){hideConfirm();message(e.message);}});
q("dismiss-cancel").addEventListener("click",()=>{hideConfirm();message("Cancellation dismissed");});
