import { test as base, expect, request, type APIRequestContext } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { OrdersPage } from '../models/orders.page';
import { OrdersAPI, unique } from '../models/orders.api';

const test = base.extend<{ ui: OrdersPage; apiFor: (token?: string) => Promise<OrdersAPI> }>({
  ui: async ({ page }, use) => { await use(new OrdersPage(page)); },
  apiFor: async ({ baseURL }, use) => {
    const contexts: APIRequestContext[] = [];
    await use(async (token = 'alpha-manager') => {
      const ctx = await request.newContext({baseURL});
      contexts.push(ctx);
      return new OrdersAPI(ctx, token);
    });
    for (const ctx of contexts) await ctx.dispose();
  },
});

test('TS-01 | Manager sign-in displays seeded order and shipped action restriction', async ({ui, apiFor}) => {
  await ui.login('alpha-manager');
  await ui.filter('all','ORD-A-1001');
  await expect(ui.row('ORD-A-1001')).toBeVisible();
  await expect(ui.row('ORD-A-1001').getByTestId('order-status')).toHaveText(/shipped/i);
  await expect(ui.row('ORD-A-1001').getByTestId('cancel-order')).not.toBeVisible();
  expect((await (await apiFor()).order('ORD-A-1001')).status).toBe('shipped');
});

test('TS-02 | UI-created order reconciles computed backend amount and audit', async ({ui, apiFor}, info) => {
  const customer = unique('TS-CREATE');
  const api = await apiFor();
  await ui.login('alpha-manager');
  const order = await test.step('Submit order via browser', () => ui.create('CABLE', 3, customer));
  await test.step('Independently verify state and event', async () => {
    const stored = await api.order(order.id);
    expect(stored).toMatchObject({ customer, quantity: 3, total_cents: 2400, status: 'processing' });
    expect((await api.events(order.id)).map(e => e.event)).toEqual(['created']);
    await expect(ui.row(order.id).getByTestId('order-customer')).toHaveText(customer);
  });
  const screenshot = info.outputPath('browser-order-created.png');
  await ui.page.screenshot({path:screenshot, fullPage:true});
  await info.attach('Created order (synthetic browser evidence)', {path:screenshot, contentType:'image/png'});
});

test('TS-03 | Confirmed cancel writes, dismissed cancel does not', async ({ui, apiFor}) => {
  const api = await apiFor();
  const order = await api.seed(unique('TS-CANCEL'));
  await ui.login('alpha-manager');
  await ui.filter('all', order.id);
  await expect(ui.row(order.id)).toBeVisible();
  await ui.beginCancel(order.id);
  await ui.dismissCancel();
  expect((await api.order(order.id)).status).toBe('processing');
  expect((await api.events(order.id)).map(e=>e.event)).toEqual(['created']);
  await ui.beginCancel(order.id);
  await ui.confirmCancel(order.id);
  expect((await api.order(order.id)).status).toBe('cancelled');
  expect((await api.events(order.id)).map(e=>e.event)).toEqual(['created','cancelled']);
});

test('TS-04 | Viewer has read permission only; unauthorized writes leave state intact', async ({ui, apiFor}) => {
  const manager = await apiFor();
  const order = await manager.seed(unique('TS-VIEW'));
  await ui.login('alpha-viewer');
  await ui.filter('all', order.id);
  await expect(ui.row(order.id)).toBeVisible();
  await expect(ui.by('create-form')).not.toBeVisible();
  await expect(ui.row(order.id).getByTestId('cancel-order')).not.toBeVisible();
  const viewer = await apiFor('alpha-viewer');
  expect((await viewer.create(unique('TS-NO-WRITE'))).status()).toBe(403);
  expect((await viewer.call('POST', `/api/orders/${order.id}/cancel`, {confirmed:true})).status()).toBe(403);
  expect((await manager.order(order.id)).status).toBe('processing');
  expect(await manager.events(order.id)).toHaveLength(1);
});

test('TS-05 | Tenant boundaries survive account switch and direct API lookup', async ({ui, apiFor}) => {
  const alpha = await apiFor();
  const order = await alpha.seed(unique('TS-TENANT'));
  await ui.login('alpha-manager');
  await ui.filter('all',order.id);
  await expect(ui.row(order.id)).toBeVisible();
  await ui.logout();
  await ui.login('beta-manager');
  await ui.filter('all',order.id);
  await expect(ui.by('empty-state')).toBeVisible();
  await expect(ui.rows).toHaveCount(0);
  const beta = await apiFor('beta-manager');
  expect((await beta.call('GET',`/api/orders/${order.id}`)).status()).toBe(404);
  expect((await beta.call('GET',`/api/orders/${order.id}/events`)).status()).toBe(404);
  await ui.filter('all','ORD-B-1001');
  await expect(ui.row('ORD-B-1001')).toBeVisible();
});

test('TS-06 | Status and text filtering reconcile with API result set', async ({ui, apiFor}) => {
  const api = await apiFor();
  const prefix = unique('TS-FILTER');
  const a = await api.seed(prefix+'-01');
  const b = await api.seed(prefix+'-02');
  expect((await api.call('POST', `/api/orders/${a.id}/cancel`, {confirmed:true})).status()).toBe(200);
  await ui.login('alpha-manager');
  await ui.filter('processing',prefix);
  await expect(ui.rows).toHaveCount(1);
  await expect(ui.row(b.id)).toBeVisible();
  await ui.filter('cancelled',prefix);
  await expect(ui.rows).toHaveCount(1);
  await expect(ui.row(a.id)).toBeVisible();
  expect((await api.list({status:'cancelled',search:prefix})).items.map(x=>x.id)).toEqual([a.id]);
});

test('TS-07 | Empty search can recover to original record without reload', async ({ui}) => {
  await ui.login('alpha-manager');
  await ui.filter('all',unique('TS-NONE'));
  await expect(ui.by('empty-state')).toBeVisible();
  await expect(ui.rows).toHaveCount(0);
  await ui.filter('all','ORD-A-1001');
  await expect(ui.row('ORD-A-1001')).toBeVisible();
  await expect(ui.by('empty-state')).not.toBeVisible();
});

test('TS-08 | Pagination aligns with backend ordering; boundary transitions', async ({ui, apiFor}) => {
  const api = await apiFor();
  const prefix = unique('TS-PAGE');
  for (let i=0;i<7;i++) await api.seed(prefix+'-'+i);
  const first = (await api.list({search:prefix,page:'1',limit:'5'})).items.map(x=>x.id);
  const second = (await api.list({search:prefix,page:'2',limit:'5'})).items.map(x=>x.id);
  expect(first).toHaveLength(5);
  expect(second).toHaveLength(2);
  await ui.login('alpha-manager');
  await ui.filter('all',prefix);
  await expect(ui.rows).toHaveCount(5);
  expect(await ui.rows.evaluateAll(rows=>rows.map(r=>(r as HTMLElement).dataset.orderId))).toEqual(first);
  await ui.move('next');
  await expect(ui.rows).toHaveCount(2);
  expect(await ui.rows.evaluateAll(rows=>rows.map(r=>(r as HTMLElement).dataset.orderId))).toEqual(second);
  await expect(ui.by('next-page')).toBeDisabled();
  await ui.move('previous');
  await expect(ui.rows).toHaveCount(5);
  await expect(ui.by('previous-page')).toBeDisabled();
});

test('TS-09 | Duplicate request creates one visible order; conflicting payload rejected', async ({ui, apiFor}) => {
  const api = await apiFor();
  const customer = unique('TS-IDEM'), key = randomUUID();
  const first = await api.create(customer, 'LAMP', 1, key);
  expect(first.status()).toBe(201);
  const order = await first.json();
  const repeat = await api.create(customer, 'LAMP', 1, key);
  expect(repeat.status()).toBe(200);
  expect((await repeat.json()).id).toBe(order.id);
  expect((await api.create(customer,'LAMP',2,key)).status()).toBe(409);
  await ui.login('alpha-manager');
  await ui.filter('all',customer);
  await expect(ui.rows).toHaveCount(1);
  await expect(ui.row(order.id)).toBeVisible();
  expect((await api.events(order.id)).map(e=>e.event)).toEqual(['created']);
});

test('TS-10 | Invalid quantities and unconfirmed cancellation leave system unchanged', async ({ui, apiFor}) => {
  const api = await apiFor();
  const customer = unique('TS-INVALID');
  expect((await api.create(customer,'LAMP',0)).status()).toBe(400);
  expect((await api.create(customer,'LAMP',11)).status()).toBe(400);
  const order = await api.seed(unique('TS-UNCONFIRMED'));
  expect((await api.call('POST',`/api/orders/${order.id}/cancel`, {confirmed:false})).status()).toBe(400);
  await ui.login('alpha-manager');
  await ui.filter('all',customer);
  await expect(ui.by('empty-state')).toBeVisible();
  expect((await api.list({search:customer})).total).toBe(0);
  await ui.filter('all',order.id);
  await expect(ui.row(order.id).getByTestId('order-status')).toHaveText(/processing/i);
  expect((await api.events(order.id)).map(e=>e.event)).toEqual(['created']);
});

test('TS-11 | Invalid browser form produces feedback, correction creates one order', async ({ui, apiFor}) => {
  const api = await apiFor();
  const customer = unique('TS-VALIDATE');
  await ui.login('alpha-manager');
  await ui.by('product').selectOption('MUG');
  await ui.by('customer').fill(customer);
  await ui.by('quantity').fill('0');
  const [invalid] = await Promise.all([
    ui.page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/orders')),
    ui.by('create-order').click(),
  ]);
  expect(invalid.status()).toBe(400);
  await expect(ui.by('message')).toContainText(/quantity/i);
  expect((await api.list({search:customer})).total).toBe(0);
  const created = await ui.create('MUG',2,customer);
  expect(await api.order(created.id)).toMatchObject({customer,quantity:2,total_cents:3000,status:'processing'});
  expect((await api.events(created.id)).map(e=>e.event)).toEqual(['created']);
});
