import {test,expect} from '@playwright/test';
import {crossCases,title,PRODUCTS} from './matrix/inventory.js';
import {Web,manager,other,createFixture,list,assertOrder,headers} from './matrix/web.js';
import {native} from './matrix/native.js';

for(const c of crossCases) test(title(c),async({page,request},info)=>{
 await info.attach('case-definition',{body:JSON.stringify(c,null,2),contentType:'application/json'});
 const web=new Web(page);const customer='Fixture '+c.id;
 const auth=manager(c.tenant);const sku=c.sku;const qty=c.quantity;
 const details=(who:string)=>PRODUCTS[sku].name+' · '+who;
 const assertState=(id:string,status:'processing'|'cancelled',tag:string,who=customer,q=qty,tenant=c.tenant)=>assertOrder(request,info,tenant,id,sku,q,who,status,tag);
 const mobileVars=(id:string,status:string,account=auth,who=customer)=>({ACCOUNT:account,ORDER_ID:id,STATUS:status,DETAILS:details(who)});
 const denyCancel=async(id:string,token:string,status:number)=>{const r=await request.post('/api/orders/'+id+'/cancel',{headers:headers(token),data:{confirmed:true}});expect(r.status()).toBe(status);};
 if(c.workflow==='native-web-manager-cancel'||c.workflow==='native-web-own-viewer'){
  await test.step('Native Android creates via Maestro; API resolves real order and verifies persisted values',async()=>{
   expect((await list(request,c.tenant,customer)).total).toBe(0);
   await native('create',{ACCOUNT:auth,SKU:sku,QTY:String(qty),CUSTOMER:customer},info);
  });
  const result=await list(request,c.tenant,customer);expect(result.total).toBe(1);const id=result.items[0].id;
  await assertState(id,'processing','after-native-create');
  if(c.workflow==='native-web-manager-cancel'){
   await web.login(auth);await web.filter(id);await web.check(id,sku,qty,customer,'processing');await web.cancel(id);
   await assertState(id,'cancelled','after-web-cancel');await native('cancelled-manager',mobileVars(id,'cancelled'),info);
   await assertState(id,'cancelled','after-native-reload');
  } else {
   await web.login(c.tenant+'-viewer');await web.filter(id);await web.check(id,sku,qty,customer,'processing');await web.viewer(id);
   await denyCancel(id,c.tenant+'-viewer',403);
   await assertState(id,'processing','after-web-viewer');
  }
 } else if(c.workflow==='web-invalid-native-check'||c.workflow==='native-invalid-web-check'){
  // A current marker demonstrates successful list retrieval rather than treating an empty UI as proof.
  const marker='Marker '+c.id;const id=await createFixture(request,c.tenant,sku,1,marker);
  const before=(await list(request,c.tenant)).total;
  const input=c.invalid==='blank-customer'?'':customer;
  await assertState(id,'processing','marker-before',marker,1);
  if(c.workflow==='web-invalid-native-check'){
   await web.login(auth);await web.invalid(sku,qty,input);
   await native('processing-manager',mobileVars(id,'processing',auth,marker),info);
  } else {
   await native(c.invalid==='blank-customer'?'invalid-blank':'invalid',{ACCOUNT:auth,SKU:sku,QTY:String(qty),CUSTOMER:input},info);
   await web.login(auth);await web.filter(id);await web.check(id,sku,1,marker,'processing');
  }
  expect((await list(request,c.tenant)).total).toBe(before);
  expect((await list(request,c.tenant,customer)).total).toBe(0);
  await assertState(id,'processing','marker-after',marker,1);
 } else {
  await web.login(auth);const id=await web.create(sku,qty,customer);
  await assertState(id,'processing','after-web-create');
  if(c.workflow==='web-native-dismiss'||c.workflow==='web-native-cancel'){
   const isCancel=c.workflow==='web-native-cancel';
   await native(isCancel?'cancel':'dismiss',mobileVars(id,'processing'),info);
   const expected=isCancel?'cancelled':'processing';await assertState(id,expected,'after-native-action');
   await web.filter(id);await web.check(id,sku,qty,customer,expected);
   if(isCancel)await expect(web.row(id).getByTestId('cancel-order')).toHaveCount(0);else await expect(web.row(id).getByTestId('cancel-order')).toBeVisible();
  } else if(c.workflow==='web-other-manager'||c.workflow==='web-other-viewer'){
   const outsider=other(c.tenant);const marker='Marker '+c.id;const ownId=await createFixture(request,outsider,sku,qty,marker);
   const viewer=c.workflow==='web-other-viewer';await native(viewer?'foreign-viewer':'foreign-manager',{...mobileVars(ownId,'processing',outsider+'-'+(viewer?'viewer':'manager'),marker),FOREIGN_ID:id},info);
   expect((await list(request,outsider,id)).total).toBe(0);
   await denyCancel(id,outsider+'-'+(viewer?'viewer':'manager'),viewer?403:404);
   await assertState(id,'processing','foreign-target-unchanged');await assertState(ownId,'processing','own-marker-unchanged',marker,qty,outsider);
  } else {
   const cancelled=c.workflow==='web-own-viewer-cancelled'||c.workflow==='web-cancel-native-manager';
   if(cancelled)await web.cancel(id);
   const status=cancelled?'cancelled':'processing';
   const viewer=c.workflow!=='web-cancel-native-manager';
   await native(viewer?'viewer':'cancelled-manager',mobileVars(id,status,viewer?c.tenant+'-viewer':auth),info);
   if(viewer)await denyCancel(id,c.tenant+'-viewer',403);
   await assertState(id,status,'after-native-read');await web.filter(id);await web.check(id,sku,qty,customer,status);
  }
 }
 await info.attach('web-final',{body:await page.screenshot(),contentType:'image/png'});
});
