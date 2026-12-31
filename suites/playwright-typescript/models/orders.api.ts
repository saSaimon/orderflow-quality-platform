import { expect, type APIRequestContext } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import type { Order } from './orders.page';

export const unique = (prefix: string) => `${prefix}-${randomUUID().slice(0, 8)}`;
export interface AuditEvent { order_id: string; event: 'created' | 'cancelled'; tenant: string; }

export class OrdersAPI {
  constructor(readonly ctx: APIRequestContext, readonly token = 'alpha-manager') {}
  call(method: string, path: string, data?: unknown, key?: string) {
    const headers: Record<string,string> = { Authorization: `Bearer ${this.token}` };
    if (key !== undefined) headers['Idempotency-Key'] = key;
    return this.ctx.fetch(path, { method, headers, data: data as object | undefined });
  }
  create(customer: string, sku = 'MUG', quantity = 1, key = randomUUID()) {
    return this.call('POST', '/api/orders', {sku, quantity, customer}, key);
  }
  async seed(customer: string, sku = 'MUG', quantity = 1): Promise<Order> {
    const res = await this.create(customer, sku, quantity);
    expect(res.status(), await res.text()).toBe(201);
    return res.json();
  }
  async order(id: string): Promise<Order> {
    const res = await this.call('GET', `/api/orders/${id}`);
    expect(res.ok(), await res.text()).toBeTruthy();
    return res.json();
  }
  async events(id: string): Promise<AuditEvent[]> {
    const res = await this.call('GET', `/api/orders/${id}/events`);
    expect(res.ok(), await res.text()).toBeTruthy();
    return (await res.json()).items;
  }
  async list(query: Record<string,string> = {}): Promise<{items:Order[];total:number;page:number;limit:number}> {
    const q = new URLSearchParams(query).toString();
    const res = await this.call('GET', '/api/orders' + (q ? '?' + q : ''));
    expect(res.ok(), await res.text()).toBeTruthy();
    return res.json();
  }
}
