import {test,expect} from '@playwright/test';
import {webCases,title} from './matrix/inventory.js';
import {Web,manager,assertOrder} from './matrix/web.js';
for(const c of webCases)test(title(c),async({page,request},info)=>{
 const web=new Web(page),customer='Fixture '+c.id;
 await web.login(manager(c.tenant));const id=await web.create(c.sku,c.quantity,customer);
 await web.filter(id,'processing');await web.check(id,c.sku,c.quantity,customer,'processing');
 await web.filter(id,'cancelled');await expect(page.getByTestId('empty-state')).toBeVisible();await expect(web.row(id)).toHaveCount(0);
 await web.filter(id,'processing');await web.cancel(id,true);
 // A status-filtered list drops cancelled rows immediately on reload; search cancelled then verify.
 await web.filter(id,'cancelled');await web.check(id,c.sku,c.quantity,customer,'cancelled');
 await expect(web.row(id).getByTestId('cancel-order')).toHaveCount(0);
 await web.filter(id,'processing');await expect(page.getByTestId('empty-state')).toBeVisible();await expect(web.row(id)).toHaveCount(0);
 await assertOrder(request,info,c.tenant,id,c.sku,c.quantity,customer,'cancelled','filtered-projection-final');
});
