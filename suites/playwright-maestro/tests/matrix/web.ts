import { expect, type Page, type APIRequestContext, type TestInfo } from '@playwright/test';
import { PRODUCTS, type Sku, type Tenant } from './inventory.js';
import type { Order, Audit } from '../helpers.js';
export const headers=(token:string)=>({Authorization:'Bearer '+token});
export const other=(tenant:Tenant):Tenant=>tenant==='alpha'?'beta':'alpha';
export const manager=(tenant:Tenant)=>tenant+'-manager';
export class Web {
 constructor(readonly page:Page){}
 async login(token:string){
  await this.page.goto('/'); await this.page.getByTestId('account').selectOption(token);
  const loaded=this.wait('GET','/api/orders'); await this.page.getByTestId('login').click(); expect((await loaded).ok()).toBeTruthy();
  await expect(this.page.getByTestId('identity')).toHaveText(token);
 }
 wait(method:string,pathname:string){ return this.page.waitForResponse(r=>r.request().method()===method && new URL(r.url()).pathname===pathname); }
 row(id:string){return this.page.locator('[data-testid="order-row"][data-order-id="'+id+'"]');}
 async filter(search:string,status='all'){
  await this.page.getByTestId('order-filter').selectOption(status); await this.page.getByTestId('order-search').fill(search);
  const done=this.wait('GET','/api/orders'); await this.page.getByTestId('apply-filter').click();expect((await done).ok()).toBeTruthy();
 }
 async submit(sku:Sku,qty:number,customer:string){
  await this.page.getByTestId('product').selectOption(sku); await this.page.getByTestId('quantity').fill(String(qty)); await this.page.getByTestId('customer').fill(customer);
  const done=this.wait('POST','/api/orders');await this.page.getByTestId('create-order').click();return await done;
 }
 async create(sku:Sku,qty:number,customer:string){const r=await this.submit(sku,qty,customer);expect(r.status()).toBe(201);const order=await r.json() as Order;await this.filter(order.id);await this.check(order.id,sku,qty,customer,'processing');return order.id;}
 async invalid(sku:Sku,qty:number,customer:string){const r=await this.submit(sku,qty,customer);expect(r.status()).toBe(400);await expect(this.page.getByTestId('message')).toContainText('Valid product, quantity');}
 async check(id:string,sku:Sku,qty:number,customer:string,status:string){const row=this.row(id);await expect(row).toBeVisible();await expect(row.getByTestId('order-id')).toHaveText(id);await expect(row.getByTestId('order-product')).toHaveText(PRODUCTS[sku].name);await expect(row.getByTestId('order-customer')).toHaveText(customer);await expect(row.getByTestId('order-status')).toHaveText(status);await expect(row.getByTestId('order-total')).toHaveText((PRODUCTS[sku].price*qty/100).toFixed(2));}
 async cancel(id:string, filtered=false){await this.row(id).getByTestId('cancel-order').click();await expect(this.page.getByTestId('confirm-cancel')).toBeVisible();const done=this.wait('POST','/api/orders/'+id+'/cancel');await this.page.getByTestId('confirm-cancel').click();expect((await done).status()).toBe(200);if(filtered)await expect(this.row(id)).toHaveCount(0);else await expect(this.row(id).getByTestId('order-status')).toHaveText('cancelled');}
 async viewer(id:string){await expect(this.page.getByTestId('create-form')).toBeHidden();await expect(this.row(id).getByTestId('cancel-order')).toHaveCount(0);}
}
export async function createFixture(api:APIRequestContext,tenant:Tenant,sku:Sku,qty:number,customer:string){const r=await api.post('/api/orders',{headers:{...headers(manager(tenant)),'Idempotency-Key':customer},data:{sku,quantity:qty,customer}});expect(r.status()).toBe(201);return (await r.json() as Order).id;}
export async function list(api:APIRequestContext,tenant:Tenant,search=''){
 const r=await api.get('/api/orders',{headers:headers(manager(tenant)),params:{search,limit:'50'}});expect(r.status()).toBe(200);return await r.json() as {items:Order[];total:number};
}
export async function assertOrder(api:APIRequestContext,info:TestInfo,tenant:Tenant,id:string,sku:Sku,qty:number,customer:string,status:'processing'|'cancelled',tag:string){
 const r=await api.get('/api/orders/'+id,{headers:headers(manager(tenant))});expect(r.status()).toBe(200);const order=await r.json() as Order;
 expect(order).toMatchObject({id,tenant,sku,quantity:qty,customer,product:PRODUCTS[sku].name,total_cents:PRODUCTS[sku].price*qty,status});
 const a=await api.get('/api/orders/'+id+'/events',{headers:headers(manager(tenant))});expect(a.status()).toBe(200);const events=(await a.json() as {items:Audit[]}).items;
 expect(events.map(e=>e.event)).toEqual(status==='processing'?['created']:['created','cancelled']);
 for(const event of events)expect(event).toMatchObject({order_id:id,tenant});
 for(const role of ['manager','viewer']) for(const resource of [id,id+'/events']){
  const foreign=await api.get('/api/orders/'+resource,{headers:headers(other(tenant)+'-'+role)});expect(foreign.status()).toBe(404);
 }
 await info.attach(tag,{body:JSON.stringify({order,events,foreignManagerAndViewer:'404 order and events'},null,2),contentType:'application/json'});
}
