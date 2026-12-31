import { test, expect } from '@playwright/test';
import { OrderPage, assertState } from './helpers.js';

test('Web manager: create, dismiss cancellation, then confirm; independent API verifies persisted order and audit', async ({ page, request }, info) => {
  const ui = new OrderPage(page);
  const customer = 'Web smoke fixture';
  await ui.login('alpha-manager');
  const id = await ui.create(customer);
  await assertState(request,id,'processing',customer,['created'],info,'after-web-create');
  const row = await ui.expectStatus(id,'processing');
  await row.getByTestId('cancel-order').click();
  await expect(page.getByTestId('confirm-cancel')).toBeVisible();
  await page.getByTestId('dismiss-cancel').click();
  await ui.expectStatus(id,'processing');
  await assertState(request,id,'processing',customer,['created'],info,'after-dismiss');
  await row.getByTestId('cancel-order').click();
  await page.getByTestId('confirm-cancel').click();
  await ui.expectStatus(id,'cancelled');
  await assertState(request,id,'cancelled',customer,['created','cancelled'],info,'after-web-cancel');
  await info.attach('web-order-final',{ body: await page.screenshot(), contentType:'image/png' });
});

test('Viewer sees own seeded order but cannot create or cancel; cross-tenant order is not in UI or API', async ({ page,request }) => {
  const ui = new OrderPage(page);
  await ui.login('beta-viewer');
  await ui.search('ORD-B-1001');
  await ui.expectStatus('ORD-B-1001','processing');
  await expect(page.getByTestId('create-form')).toBeHidden();
  await expect(page.getByTestId('cancel-order')).toHaveCount(0);
  await ui.search('ORD-A-1001');
  await expect(page.getByTestId('order-row')).toHaveCount(0);
  await expect(page.getByTestId('empty-state')).toBeVisible();
  const r = await request.get('/api/orders/ORD-A-1001',{headers:{Authorization:'Bearer beta-viewer'}});
  expect(r.status()).toBe(404);
});
