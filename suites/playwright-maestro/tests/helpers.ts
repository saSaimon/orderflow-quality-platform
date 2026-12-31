import { expect, type APIRequestContext, type Page, type TestInfo, type Locator } from '@playwright/test';
export type Order = {
  id: string; tenant: string; customer: string; sku: string; product: string;
  quantity: number; total_cents: number; status: string;
};
export type Audit = { order_id: string; event: string; tenant: string };
const auth = (token: string) => ({ Authorization: 'Bearer ' + token });

export class OrderPage {
  constructor(private readonly page: Page) {}
  async login(token: string) {
    await this.page.goto('/');
    await this.page.getByTestId('account').selectOption(token);
    await this.page.getByTestId('login').click();
    await expect(this.page.getByTestId('identity')).toContainText(token);
    await expect(this.page.getByTestId('order-table')).toBeVisible();
  }
  async search(customer: string) {
    await this.page.getByTestId('order-filter').selectOption('all');
    await this.page.getByTestId('order-search').fill(customer);
    await this.page.getByTestId('apply-filter').click();
  }
  rowById(id: string): Locator { return this.page.getByTestId('order-row').filter({ has: this.page.getByTestId('order-id').getByText(id,{exact:true}) }); }
  async create(customer: string, sku='LAMP', quantity=2): Promise<string> {
    await this.page.getByTestId('product').selectOption(sku);
    await this.page.getByTestId('quantity').fill(String(quantity));
    await this.page.getByTestId('customer').fill(customer);
    const createResponse = this.page.waitForResponse(response => response.request().method() === 'POST' && new URL(response.url()).pathname === '/api/orders');
    await this.page.getByTestId('create-order').click();
    const response = await createResponse;
    expect(response.status()).toBe(201);
    const order = await response.json() as Order;
    expect(order.customer).toBe(customer);
    expect(order.id).toMatch(/^ORD-A-/);
    await this.search(customer);
    const row = this.page.locator('[data-testid="order-row"][data-order-id="' + order.id + '"]');
    await expect(row).toBeVisible();
    await expect(row.getByTestId('order-customer')).toHaveText(customer);
    await expect(row.getByTestId('order-status')).toHaveText(/processing/i);
    return order.id;
  }
  async expectStatus(id: string, expected: string) {
    const row = this.page.locator('[data-testid="order-row"][data-order-id="' + id + '"]');
    await expect(row).toBeVisible();
    await expect(row.getByTestId('order-status')).toHaveText(new RegExp('^'+expected+'$', 'i'));
    return row;
  }
}

export async function readState(api: APIRequestContext, id: string): Promise<{ order: Order; events: Audit[] }> {
  // API context has a separate authentication header, not UI state.
  const r = await api.get('/api/orders/'+encodeURIComponent(id),{headers:auth('alpha-manager')});
  expect(r.status()).toBe(200);
  const order = await r.json() as Order;
  const a = await api.get('/api/orders/'+encodeURIComponent(id)+'/events',{headers:auth('alpha-manager')});
  expect(a.status()).toBe(200);
  const events = (await a.json() as {items: Audit[]}).items;
  const outsider = await api.get('/api/orders/'+encodeURIComponent(id),{headers:auth('beta-manager')});
  expect(outsider.status()).toBe(404);
  const outsiderAudit = await api.get('/api/orders/'+encodeURIComponent(id)+'/events',{headers:auth('beta-manager')});
  expect(outsiderAudit.status()).toBe(404);
  return { order, events };
}

export async function assertState(api:APIRequestContext, id:string, status:string, customer:string, expectedEvents:string[], info:TestInfo, name:string) {
  const state = await readState(api,id);
  expect(state.order).toMatchObject({id,tenant:'alpha',customer,sku:'LAMP',product:'Desk Lamp',quantity:2,total_cents:5000,status});
  expect(state.events.map(e=>e.event)).toEqual(expectedEvents);
  for (const event of state.events) expect(event).toMatchObject({order_id:id,tenant:'alpha'});
  await info.attach(name, { body: JSON.stringify(state, null, 2), contentType:'application/json' });
}
