import { test, expect, request, type APIRequestContext } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { OrdersPage, type Order } from '../models/orders.page';
import { OrdersAPI, unique } from '../models/orders.api';
interface RiskCase { id:string; category:string; risk:string; parameters:{tenant:string; role?:string; sku?:string; qty?:number|string; kind?:string; state?:string; count?:number} }
const cases:RiskCase[]=JSON.parse(fs.readFileSync(path.join(__dirname,'risk_cases.json'),'utf8'));
const prices:Record<string,number>={LAMP:2500,MUG:1500,CABLE:800};
async function audit(api:OrdersAPI,id:string,expected:string[]) {expect((await api.events(id)).map(e=>e.event)).toEqual(expected);}
async function row(ui:OrdersPage,order:Order) {
  const r=ui.row(order.id); await expect(r).toBeVisible();
  for(const [field,value] of [['product',order.product],['customer',order.customer],['total',(order.total_cents/100).toFixed(2)],['status',order.status]])
    await expect(r.getByTestId('order-'+field)).toHaveText(value);
}
async function ids(ui:OrdersPage,wanted:string[]) {
  await expect(ui.rows).toHaveCount(wanted.length);
  for(let i=0;i<wanted.length;i++) await expect(ui.rows.nth(i)).toHaveAttribute('data-order-id',wanted[i]);
}
async function invalid(ui:OrdersPage,sku:string,qty:string,customer:string) {
  await ui.by('product').selectOption(sku);
  await ui.by('quantity').fill(qty);
  await ui.by('customer').fill(customer);
  const [result]=await Promise.all([
    ui.page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/orders')),
    ui.by('create-order').click()
  ]);
  expect(result.status()).toBe(400);
  await expect(ui.by('message')).toContainText('Valid product');
  expect((await result.json()).id).toBeUndefined();
}
async function cancel(api:OrdersAPI,id:string,status=200) {
  const res=await api.call('POST','/api/orders/'+id+'/cancel',{confirmed:true});
  expect(res.status(),await res.text()).toBe(status);
}
for(const c of cases) {
  test(c.id+' | '+c.category+' | '+Object.values(c.parameters).join(' / '),async({page,baseURL})=>{
    const p=c.parameters, tenant=p.tenant, other=tenant==='alpha'?'beta':'alpha',sku=p.sku??'LAMP',tag=unique(c.id);
    const ui=new OrdersPage(page);
    const contexts:APIRequestContext[]=[];
    const make=async(token:string)=>{const ctx=await request.newContext({baseURL});contexts.push(ctx);return new OrdersAPI(ctx,token);};
    try {
      const manager=await make(tenant+'-manager'), api=await make(tenant+'-'+(p.role??'manager')), foreign=await make(other+'-manager');
      switch(c.category) {
        case 'create-quantity': {
          const qty=Number(p.qty);await ui.login(tenant+'-manager');
          const order=await ui.create(sku,qty,tag);
          const stored=await manager.order(order.id);
          expect(stored).toEqual(order);
          expect(stored).toMatchObject({tenant,sku,quantity:qty,total_cents:prices[sku]*qty,customer:tag,status:'processing'});
          await row(ui,stored);await audit(manager,order.id,['created']);
          expect((await foreign.call('GET','/api/orders/'+order.id)).status()).toBe(404);
          break;
        }
        case 'invalid-quantity': {
          await ui.login(tenant+'-manager');await invalid(ui,sku,String(p.qty),tag);
          expect((await manager.list({search:tag})).total).toBe(0);
          const order=await ui.create(sku,1,tag), stored=await manager.order(order.id);
          expect(stored).toMatchObject({quantity:1,total_cents:prices[sku]});
          expect((await manager.list({search:tag})).total).toBe(1);await audit(manager,order.id,['created']);await row(ui,stored);
          break;
        }
        case 'customer-validation': {
          await ui.login(tenant+'-manager');
          const kind=p.kind!, values:Record<string,string>={'one-character':'Z','max-120':(tag+'A'.repeat(120)).slice(0,120),
            'trim-spaces':'  '+tag+'  ','unicode':tag+' বাংলা é','blank':'','spaces-only':'   '};
          const customer=values[kind];
          if(kind==='blank'||kind==='spaces-only') {
            await invalid(ui,sku,'1',customer);
            expect((await manager.call('POST','/api/orders',{sku,quantity:1,customer},randomUUID())).status()).toBe(400);
            const fixed=await ui.create(sku,1,tag);
            expect((await manager.list({search:tag})).total).toBe(1);await audit(manager,fixed.id,['created']);
          }else{
            const order=await ui.create(sku,1,customer), stored=await manager.order(order.id);
            expect(stored).toMatchObject({customer:customer.trim(),total_cents:prices[sku]});
            await row(ui,stored);await audit(manager,order.id,['created']);
          }
          break;
        }
        case 'search': {
          const customer=tag+'-MixedCase',order=await manager.seed(customer,'LAMP'), hidden=await foreign.seed(customer,'LAMP');
          const terms:Record<string,string>={'customer-exact':customer,'customer-partial':tag,'customer-upcase':customer.toUpperCase(),
            'customer-lowcase':customer.toLowerCase(),'customer-trimmed':'  '+customer+'  ','id-exact':order.id,
            'id-partial':order.id.slice(6),'no-match':tag+'-Absent'};
          const term=terms[p.kind!];await ui.login(tenant+'-'+p.role);await ui.filter('all',term);
          const wanted=p.kind==='no-match'?[]:[order.id];
          await ids(ui,wanted);expect((await api.list({search:term})).total).toBe(wanted.length);
          expect((await api.call('GET','/api/orders/'+hidden.id)).status()).toBe(404);
          if(wanted.length)await row(ui,order);else await expect(ui.by('empty-state')).toBeVisible();
          break;
        }
        case 'role-state': {
          const order=await manager.seed(tag,sku);
          if(p.state==='cancelled')await cancel(manager,order.id);
          const stored=await manager.order(order.id);
          await ui.login(tenant+'-'+p.role);await ui.filter('all',order.id);await row(ui,stored);
          const action=ui.row(order.id).getByTestId('cancel-order');
          if(p.role==='viewer'){
            await expect(ui.by('create-form')).not.toBeVisible();await expect(action).not.toBeVisible();
            expect((await api.create(tag+'-denied',sku)).status()).toBe(403);await cancel(api,order.id,403);
          }else if(p.state==='processing'){
            await expect(ui.by('create-form')).toBeVisible();await expect(action).toBeVisible();
          }else{
            await expect(action).not.toBeVisible();await cancel(api,order.id,409);
          }
          expect((await foreign.call('GET','/api/orders/'+order.id)).status()).toBe(404);
          expect((await foreign.call('GET','/api/orders/'+order.id+'/events')).status()).toBe(404);
          expect((await manager.order(order.id)).status).toBe(p.state);
          await audit(manager,order.id,p.state==='cancelled'?['created','cancelled']:['created']);
          break;
        }
        case 'cancel-lifecycle': {
          const order=await manager.seed(tag,sku), id=order.id;
          await ui.login(tenant+'-manager');await ui.filter('all',id);await ui.beginCancel(id);
          if(p.kind!=='confirm'){
            if(p.kind==='dismiss-confirm')await ui.dismissCancel();
            else if(p.kind==='filter-abandons')await ui.filter('all',id);
            else if(p.kind==='logout-abandons'){await ui.logout();await ui.login(tenant+'-manager');await ui.filter('all',id);}
            await expect(ui.by('confirm-cancel')).not.toBeVisible();
            expect((await manager.order(id)).status).toBe('processing');await audit(manager,id,['created']);
            await ui.beginCancel(id);
          }
          await ui.confirmCancel(id);
          const stored=await manager.order(id);expect(stored.status).toBe('cancelled');
          await row(ui,stored);await audit(manager,id,['created','cancelled']);
          await expect(ui.row(id).getByTestId('cancel-order')).not.toBeVisible();await cancel(manager,id,409);
          break;
        }
        case 'pagination': {
          const count=p.count!, wanted:string[]=[];
          for(let i=0;i<count;i++)wanted.push((await manager.seed(tag+'-'+i)).id);
          wanted.reverse();const pages:string[][]=[];
          for(let i=0;i<count;i+=5)pages.push(wanted.slice(i,i+5));
          if(!pages.length)pages.push([]);
          await ui.login(tenant+'-'+p.role);await ui.filter('all',tag);
          for(let i=0;i<pages.length;i++){
            await ids(ui,pages[i]);
            const res=await api.list({search:tag,page:String(i+1),limit:'5'});
            expect(res.total).toBe(count);expect(res.items.map(o=>o.id)).toEqual(pages[i]);
            await expect(ui.by('page-label')).toHaveText('Page '+(i+1)+' of '+pages.length+' ('+count+' orders)');
            if(i===0)await expect(ui.by('previous-page')).toBeDisabled();
            if(i<pages.length-1)await ui.move('next');else await expect(ui.by('next-page')).toBeDisabled();
          }
          if(pages.length>1){await ui.move('previous');await ids(ui,pages[pages.length-2]);}
          break;
        }
        case 'idempotency': {
          const key=randomUUID(), first=await manager.create(tag,sku,1,key);
          expect(first.status()).toBe(201);const order:Order=await first.json();
          if(p.kind==='replay'){
            const reply=await manager.create(tag,sku,1,key);expect(reply.status()).toBe(200);expect(await reply.json()).toEqual(order);
          }else if(p.kind==='payload-conflict')expect((await manager.create(tag,sku,2,key)).status()).toBe(409);
          else {
            const reply=await foreign.create(tag,sku,1,key);expect(reply.status()).toBe(201);const hidden:Order=await reply.json();
            expect(hidden.id).not.toBe(order.id);expect((await manager.call('GET','/api/orders/'+hidden.id)).status()).toBe(404);
            await audit(foreign,hidden.id,['created']);
          }
          await ui.login(tenant+'-manager');await ui.filter('all',tag);
          await ids(ui,[order.id]);expect((await manager.list({search:tag})).total).toBe(1);
          await row(ui,order);await audit(manager,order.id,['created']);
          break;
        }
        default: throw new Error('Unsupported category '+c.category);
      }
    }finally{for(const ctx of contexts)await ctx.dispose();}
  });
}
