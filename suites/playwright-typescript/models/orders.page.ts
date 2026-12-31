import { expect, type Page, type Locator, type Response } from '@playwright/test';

export interface Order {
  id: string; tenant: string; customer: string; sku: string; product: string;
  quantity: number; total_cents: number; status: string;
}

/** Contract IDs instead of CSS structure coupled to current layout. */
export class OrdersPage {
  constructor(readonly page: Page) {}

  by(id: string): Locator { return this.page.getByTestId(id); }
  get rows(): Locator { return this.by('order-row'); }
  row(id: string): Locator {
    return this.page.locator(`[data-testid="order-row"][data-order-id="${id}"]`);
  }

  private async loadOrders(action: () => Promise<void>) {
    const [response] = await Promise.all([
      this.page.waitForResponse(r => r.url().includes('/api/orders') && r.request().method() === 'GET'),
      action(),
    ]);
    expect(response.ok(), `Order list HTTP ${response.status()}`).toBeTruthy();
  }

  async login(token: string) {
    await this.page.goto('/');
    await expect(this.page).toHaveTitle('OrderFlow QA Platform');
    await expect(this.by('login')).toBeVisible();
    await this.by('account').selectOption(token);
    await this.loadOrders(() => this.by('login').click());
    await expect(this.by('identity')).toContainText(token);
    await expect(this.by('order-table')).toBeVisible();
  }

  async logout() {
    await this.by('logout').click();
    await expect(this.by('login')).toBeVisible();
  }

  async filter(status = 'all', search = '') {
    await this.by('order-filter').selectOption(status);
    await this.by('order-search').fill(search);
    await this.loadOrders(() => this.by('apply-filter').click());
  }

  async move(page: 'next' | 'previous') {
    await this.loadOrders(() => this.by(`${page}-page`).click());
  }

  async create(sku: string, quantity: number, customer: string): Promise<Order> {
    await this.by('product').selectOption(sku);
    await this.by('quantity').fill(String(quantity));
    await this.by('customer').fill(customer);
    const [response] = await Promise.all([
      this.page.waitForResponse(r => r.url().endsWith('/api/orders') && r.request().method() === 'POST'),
      this.by('create-order').click(),
    ]);
    expect(response.status(), await response.text()).toBe(201);
    const order: Order = await response.json();
    await expect(this.row(order.id)).toBeVisible();
    return order;
  }

  async beginCancel(id: string) {
    await this.row(id).getByTestId('cancel-order').click();
    await expect(this.by('confirm-cancel')).toBeVisible();
  }
  async dismissCancel() {
    await this.by('dismiss-cancel').click();
    await expect(this.by('confirm-cancel')).not.toBeVisible();
  }
  async confirmCancel(id: string) {
    const [response] = await Promise.all([
      this.page.waitForResponse(r => r.url().endsWith(`/api/orders/${id}/cancel`) && r.request().method() === 'POST'),
      this.by('confirm-cancel').click(),
    ]);
    expect(response.status(), await response.text()).toBe(200);
    await expect(this.row(id).getByTestId('order-status')).toHaveText(/cancelled/i);
    return response.json() as Promise<Order>;
  }
}
