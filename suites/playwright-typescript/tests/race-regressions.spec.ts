/** Deterministic network-response ordering regression for the fictional OrderFlow UI. */
import {test,expect,type Page,type Request,type APIResponse} from '@playwright/test';
import {randomUUID} from 'node:crypto';
import {OrdersAPI} from '../models/orders.api';
function deferred<T>(){let resolve!:(v:T)=>void;const promise=new Promise<T>(r=>{resolve=r});return {promise,resolve};}
const endpoint='**/api/orders**';
function list(req:Request,token:string,status?:string){
  const url=new URL(req.url());
  return req.method()==='GET'&&url.pathname==='/api/orders'&&req.headers().authorization==='Bearer '+token&&
    (status===undefined||url.searchParams.get('status')===status);
}
async function gate(page:Page,match:(r:Request)=>boolean,fail=false){
  const hit=deferred<APIResponse>(),release=deferred<void>();
  let taken=false;
  await page.route(endpoint,async route=>{
    if(taken||!match(route.request()))return route.continue();
    taken=true;
    const actual=await route.fetch();hit.resolve(actual);
    await release.promise;
    if(fail)await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:'Controlled delayed list failure'})});
    else await route.fulfill({response:actual});
  });
  return {hit:hit.promise,release:()=>release.resolve()};
}
const by=(page:Page,id:string)=>page.getByTestId(id);
async function open(page:Page){await page.goto('/');await expect(by(page,'login')).toBeVisible();}
async function login(page:Page,token:string,wait=true){
  await by(page,'account').selectOption(token);
  if(wait)await Promise.all([page.waitForResponse(r=>list(r.request(),token)),by(page,'login').click()]);
  else await by(page,'login').click();
  await expect(by(page,'identity')).toHaveText(token);
}
async function apply(page:Page,token:string,status:string,wait=true){
  await by(page,'order-filter').selectOption(status);
  if(wait)await Promise.all([page.waitForResponse(r=>list(r.request(),token,status)),by(page,'apply-filter').click()]);
  else await by(page,'apply-filter').click();
}
async function settle(page:Page){
  // Two animation frames after the held response finishes: gives its async body parse and render
  // a deterministic chance to reach the DOM, not a timing-based arbitrary wait.
  await page.evaluate(()=>new Promise<void>(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))));
}
async function deliver(page:Page,pending:{release:()=>void},match:(r:Request)=>boolean){
  const response=page.waitForResponse(r=>match(r.request()));pending.release();const actual=await response;
  await actual.finished();await settle(page);
}
async function rowIds(page:Page){return await by(page,'order-row').evaluateAll(rows=>rows.map(r=>(r as HTMLElement).dataset.orderId!));}
async function attachShot(page:Page,info:import('@playwright/test').TestInfo,name:string){
  const path=info.outputPath(name+'.png');await page.screenshot({path,fullPage:true});
  await info.attach(name,{path,contentType:'image/png'});
}
test('MQ-034 | Delayed Alpha response cannot render under Beta identity',async({page},info)=>{
  await open(page);const hold=await gate(page,r=>list(r,'alpha-manager'));
  try{
    await login(page,'alpha-manager',false);const alphaResponse=await hold.hit;expect(alphaResponse.ok()).toBeTruthy();
    const oldIds=(await alphaResponse.json()).items.map((x:{id:string})=>x.id);
    expect(oldIds.length).toBeGreaterThan(0);
    await by(page,'logout').click();await login(page,'beta-manager');
    await expect(by(page,'order-row').first()).toBeVisible();await settle(page);
    const betaIds=await rowIds(page);expect(betaIds.every(id=>id.startsWith('ORD-B-'))).toBeTruthy();
    await attachShot(page,info,'MQ-034-before-release');
    await deliver(page,hold,r=>list(r,'alpha-manager'));
    await attachShot(page,info,'MQ-034-after-release');
    const shown=await rowIds(page);
    await info.attach('MQ-034-observation',{body:JSON.stringify({oldIds,betaIds,shown,identity:await by(page,'identity').innerText()},null,2),contentType:'application/json'});
    expect(shown).toEqual(betaIds);
    expect(shown.some(id=>oldIds.includes(id))).toBeFalsy();
    await expect(by(page,'identity')).toHaveText('beta-manager');
  }finally{hold.release();}
});
test('MQ-035 | Earlier processing response cannot overwrite latest shipped filter',async({page},info)=>{
  await open(page);await login(page,'alpha-manager');
  const hold=await gate(page,r=>list(r,'alpha-manager','processing'));
  try{
    await apply(page,'alpha-manager','processing',false);const old=await hold.hit;
    const oldIds=(await old.json()).items.map((x:{id:string})=>x.id);expect(oldIds.length).toBeGreaterThan(0);
    await apply(page,'alpha-manager','shipped');
    await expect(by(page,'order-row')).toHaveCount(1);
    const shippedIds=await rowIds(page);expect(shippedIds).toEqual(['ORD-A-1001']);
    await attachShot(page,info,'MQ-035-before-release');
    await deliver(page,hold,r=>list(r,'alpha-manager','processing'));
    await attachShot(page,info,'MQ-035-after-release');
    const shown=await rowIds(page);
    await info.attach('MQ-035-observation',{body:JSON.stringify({oldIds,shippedIds,shown,selected:await by(page,'order-filter').inputValue()},null,2),contentType:'application/json'});
    await expect(by(page,'order-filter')).toHaveValue('shipped');
    expect(shown).toEqual(shippedIds);
    await expect(by(page,'order-status')).toHaveText('shipped');
  }finally{hold.release();}
});
test('RACE-03 | Stale Alpha error cannot overwrite Beta session status or list',async({page})=>{
  await open(page);const hold=await gate(page,r=>list(r,'alpha-manager'),true);
  try{
    await login(page,'alpha-manager',false);await hold.hit;
    await by(page,'logout').click();await login(page,'beta-viewer');
    await expect(by(page,'order-row').first()).toBeVisible();await settle(page);
    const shown=await rowIds(page),message=await by(page,'message').innerText();
    await deliver(page,hold,r=>list(r,'alpha-manager'));
    expect(await rowIds(page)).toEqual(shown);
    await expect(by(page,'identity')).toHaveText('beta-viewer');
    await expect(by(page,'message')).toHaveText(message);
    await expect(by(page,'list-status')).toHaveText('');
  }finally{hold.release();}
});
test('RACE-04 | Stale earlier filter error cannot overwrite newer success',async({page})=>{
  await open(page);await login(page,'alpha-manager');const hold=await gate(page,r=>list(r,'alpha-manager','processing'),true);
  try{
    await apply(page,'alpha-manager','processing',false);await hold.hit;
    await apply(page,'alpha-manager','shipped');await expect(by(page,'order-row')).toHaveCount(1);
    const message=await by(page,'message').innerText();
    await deliver(page,hold,r=>list(r,'alpha-manager','processing'));
    expect(await rowIds(page)).toEqual(['ORD-A-1001']);
    await expect(by(page,'order-filter')).toHaveValue('shipped');
    await expect(by(page,'message')).toHaveText(message);
    await expect(by(page,'list-status')).toHaveText('');
  }finally{hold.release();}
});
test('RACE-05 | Logout invalidates held list, no hidden previous-tenant rows remain',async({page})=>{
  await open(page);const hold=await gate(page,r=>list(r,'alpha-manager'));
  try{
    await login(page,'alpha-manager',false);await hold.hit;
    await by(page,'logout').click();await expect(by(page,'login')).toBeVisible();
    await deliver(page,hold,r=>list(r,'alpha-manager'));
    await expect(by(page,'order-row')).toHaveCount(0);
    await expect(by(page,'message')).toHaveText('Signed out');
    await expect(by(page,'order-table')).toHaveAttribute('aria-busy','false');
  }finally{hold.release();}
});
test('RACE-06 | Active failed list is distinct from empty success and clears stale rows',async({page})=>{
  await open(page);await login(page,'alpha-manager');await expect(by(page,'order-row').first()).toBeVisible();
  const hold=await gate(page,r=>list(r,'alpha-manager','shipped'),true);
  try{
    await apply(page,'alpha-manager','shipped',false);await hold.hit;
    await expect(by(page,'order-table')).toHaveAttribute('aria-busy','true');
    await expect(by(page,'order-row')).toHaveCount(0);
    await expect(by(page,'empty-state')).not.toBeVisible();
    await expect(by(page,'next-page')).toBeDisabled();
    await expect(by(page,'list-status')).toContainText('Loading');
    await deliver(page,hold,r=>list(r,'alpha-manager','shipped'));
    await expect(by(page,'order-table')).toHaveAttribute('aria-busy','false');
    await expect(by(page,'list-status')).toContainText('Controlled delayed list failure');
    await expect(by(page,'empty-state')).not.toBeVisible();
    await expect(by(page,'order-row')).toHaveCount(0);
    await apply(page,'alpha-manager','shipped');
    await expect(by(page,'order-row')).toHaveCount(1);
    await expect(by(page,'list-status')).toHaveText('');
    expect(await rowIds(page)).toEqual(['ORD-A-1001']);
  }finally{hold.release();}
});
test('RACE-07 | Delayed Alpha creation cannot change Beta UI but persisted Alpha write is retained',async({page,request})=>{
  await open(page);await login(page,'alpha-manager');const customer='RACE-'+randomUUID();
  const match=(r:Request)=>r.method()==='POST'&&new URL(r.url()).pathname==='/api/orders';
  const hold=await gate(page,match);
  try{
    await by(page,'customer').fill(customer);await by(page,'create-order').click();
    const original=await hold.hit;expect(original.status()).toBe(201);const record=await original.json();
    await by(page,'logout').click();await login(page,'beta-manager');
    await expect(by(page,'order-row').first()).toBeVisible();await settle(page);
    const rows=await rowIds(page),message=await by(page,'message').innerText();
    await deliver(page,hold,match);
    expect(await rowIds(page)).toEqual(rows);
    await expect(by(page,'message')).toHaveText(message);
    await expect(by(page,'identity')).toHaveText('beta-manager');
    const alpha=new OrdersAPI(request,'alpha-manager'),beta=new OrdersAPI(request,'beta-manager');
    expect((await alpha.order(record.id)).customer).toBe(customer);
    expect((await beta.call('GET','/api/orders/'+record.id)).status()).toBe(404);
  }finally{hold.release();}
});
test('RACE-08 | Same-account re-login invalidates prior session response',async({page})=>{
  await open(page);const hold=await gate(page,r=>list(r,'alpha-viewer'));
  try{
    await login(page,'alpha-viewer',false);await hold.hit;
    await by(page,'logout').click();await login(page,'alpha-viewer');
    await apply(page,'alpha-viewer','shipped');await expect(by(page,'order-row')).toHaveCount(1);
    await deliver(page,hold,r=>list(r,'alpha-viewer','all'));
    expect(await rowIds(page)).toEqual(['ORD-A-1001']);
    await expect(by(page,'order-filter')).toHaveValue('shipped');
    await expect(by(page,'identity')).toHaveText('alpha-viewer');
  }finally{hold.release();}
});
test('RACE-09 | Delayed Alpha cancellation cannot overwrite Beta UI or authorization',async({page,request})=>{
  const alpha=new OrdersAPI(request,'alpha-manager'),beta=new OrdersAPI(request,'beta-manager');
  const record=await alpha.seed('RACE-CANCEL-'+randomUUID());
  await open(page);await login(page,'alpha-manager');
  await by(page,'order-search').fill(record.id);await apply(page,'alpha-manager','all');
  await by(page,'order-row').filter({hasText:record.id}).getByTestId('cancel-order').click();
  const match=(r:Request)=>r.method()==='POST'&&new URL(r.url()).pathname==='/api/orders/'+record.id+'/cancel';
  const hold=await gate(page,match);
  try{
    await by(page,'confirm-cancel').click();const original=await hold.hit;expect(original.status()).toBe(200);
    await by(page,'logout').click();await login(page,'beta-manager');
    await expect(by(page,'order-row').first()).toBeVisible();await settle(page);
    const rows=await rowIds(page),message=await by(page,'message').innerText();
    await deliver(page,hold,match);
    expect(await rowIds(page)).toEqual(rows);
    await expect(by(page,'message')).toHaveText(message);
    await expect(by(page,'identity')).toHaveText('beta-manager');
    await expect(by(page,'confirm-cancel')).not.toBeVisible();
    expect((await alpha.order(record.id)).status).toBe('cancelled');
    expect((await beta.call('GET','/api/orders/'+record.id)).status()).toBe(404);
    expect((await alpha.events(record.id)).map(e=>e.event)).toEqual(['created','cancelled']);
  }finally{hold.release();}
});
test('RACE-10 | Delayed creation preserves a filter applied after submission',async({page,request})=>{
  await open(page);await login(page,'alpha-manager');const customer='RACE-FILTER-'+randomUUID();
  const match=(r:Request)=>r.method()==='POST'&&new URL(r.url()).pathname==='/api/orders';
  const hold=await gate(page,match);
  try{
    await by(page,'customer').fill(customer);await by(page,'create-order').click();
    const original=await hold.hit;expect(original.status()).toBe(201);const record=await original.json();
    await apply(page,'alpha-manager','shipped');await expect(by(page,'order-row')).toHaveCount(1);
    await deliver(page,hold,match);
    await expect(by(page,'order-filter')).toHaveValue('shipped');await expect(by(page,'order-row')).toHaveCount(1);
    expect(await rowIds(page)).toEqual(['ORD-A-1001']);
    const alpha=new OrdersAPI(request,'alpha-manager');expect((await alpha.order(record.id)).customer).toBe(customer);
    await expect(by(page,'message')).toContainText('Order created: '+record.id);
  }finally{hold.release();}
});
test('RACE-11 | Superseded response cannot clear the active loading state',async({page})=>{
  await open(page);await login(page,'alpha-manager');
  const old=await gate(page,r=>list(r,'alpha-manager','processing'));
  let latest:Awaited<ReturnType<typeof gate>>|undefined;
  try{
    await apply(page,'alpha-manager','processing',false);await old.hit;
    latest=await gate(page,r=>list(r,'alpha-manager','shipped'));
    await apply(page,'alpha-manager','shipped',false);await latest.hit;
    await deliver(page,old,r=>list(r,'alpha-manager','processing'));
    await expect(by(page,'order-table')).toHaveAttribute('aria-busy','true');
    await expect(by(page,'list-status')).toContainText('Loading');
    await expect(by(page,'order-row')).toHaveCount(0);
    await deliver(page,latest,r=>list(r,'alpha-manager','shipped'));
    await expect(by(page,'order-table')).toHaveAttribute('aria-busy','false');
    expect(await rowIds(page)).toEqual(['ORD-A-1001']);
  }finally{old.release();latest?.release();}
});
