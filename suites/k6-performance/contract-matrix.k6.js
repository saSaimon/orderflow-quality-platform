// Independent sequential contract-validation matrix.
// This is functional/contract coverage executed by k6, not 278 load profiles.
import http from 'k6/http';
import { check, sleep, fail } from 'k6';
import { Rate, Counter, Trend } from 'k6/metrics';

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8788';
if (!/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}$/.test(BASE) ||
    Number(BASE.split(':').pop()) > 65535) {
  throw new Error('BASE_URL must be literal http://127.0.0.1:<port>; external targets forbidden.');
}
if (__ENV.ALLOW_SYNTHETIC_WRITES !== '1') {
  throw new Error('Explicit ALLOW_SYNTHETIC_WRITES=1 is required for disposable fixture contract testing.');
}
const REPORT = __ENV.REPORT_PATH || 'evidence/contract-local-k6.json';
if (!/^evidence\/[a-zA-Z0-9][a-zA-Z0-9._-]*\.json$/.test(REPORT)) {
  throw new Error('REPORT_PATH must name a JSON file directly inside evidence/.');
}
const matrix = JSON.parse(open('./contract-cases.json'));
const cases = matrix.cases;
const unique = new Set(cases.map(c => c.id));
if (cases.length !== unique.size || cases.length < 200 || cases.length > 300) {
  throw new Error('The declared contract matrix must contain 200–300 unique case IDs.');
}
const casePass = new Rate('contract_case_pass');
const caseCount = new Counter('contract_case_count');
const caseTime = new Trend('contract_case_duration', true);
export const options = {
  scenarios: {
    contract_matrix: { executor: 'shared-iterations', vus: 1, iterations: 1, maxDuration: '3m' },
  },
  maxRedirects: 0,
  discardResponseBodies: false,
  summaryTrendStats: ['min', 'avg', 'med', 'p(90)', 'p(95)', 'max'],
  thresholds: {
    checks: ['rate==1'],
    contract_case_pass: ['rate==1'],
    contract_case_count: ['count==' + cases.length],
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
  },
  tags: { target: 'orderflow-local-synthetic', suite: 'contract-matrix' },
};

function matches(a, b) {
  // Exact documented shape and value, independent of serialized object-key order.
  if (a === b) return true;
  if (a === null || b === null || typeof a !== typeof b || typeof a !== 'object') return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  if (Array.isArray(a)) return a.length === b.length && a.every((x, i) => matches(x, b[i]));
  const ak = Object.keys(a).sort(), bk = Object.keys(b).sort();
  return matches(ak, bk) && ak.every(k => matches(a[k], b[k]));
}

function createResult(c) {
  return {
    id: c.id, category: c.category, title: c.title, kind: c.kind,
    assertions: [], requests: [],
  };
}
function assert(result, label, predicate) {
  const passed = predicate === true;
  check(passed, { 'contract assertion': v => v === true }, { category: result.category });
  result.assertions.push({ name: label, passed });
  return passed;
}
function call(method, path, authHeader, body, key, expected, category, step, result = null) {
  if (!(path === '/health' || /^\/api\//.test(path)) || path.startsWith('//')) {
    throw new Error('Unexpected request path');
  }
  const headers = { Accept: 'application/json' };
  if (authHeader !== undefined) headers.Authorization = authHeader;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (key !== undefined) headers['Idempotency-Key'] = key;
  const r = http.request(method, BASE + path, body === undefined ? null : body, {
    headers, redirects: 0, timeout: '3s',
    responseCallback: http.expectedStatuses(expected),
    tags: { name: step, category },
  });
  let data = null;
  try { data = r.json(); } catch (_) { /* checked safely */ }
  if (result) {
    result.requests.push({ step, method, expected_status: expected, actual_status: r.status,
      duration_ms: r.timings.duration });
    assert(result, step + ': exact expected HTTP status ' + expected, r.status === expected);
    assert(result, step + ': JSON object', data !== null && typeof data === 'object' && !Array.isArray(data));
  }
  // Maximum one in-flight request, paced to <= 10 calls/second independently of app speed.
  sleep(0.10);
  return { status: r.status, data: data || {} };
}
function errorOnly(data) {
  return typeof data.error === 'string' && data.error.length > 0 &&
    Object.keys(data).length === 1;
}
function expectedBody(c, got, result) {
  const e = c.expected;
  if (e.type === 'error') {
    assert(result, 'error response contains no order/customer fields', errorOnly(got));
  } else if (e.type === 'health') {
    assert(result, 'public health is ok', matches(got, { status: 'ok' }));
  } else if (e.type === 'products') {
    // Catalog ordering is not an asserted contract; exact SKU/name/price is.
    const bySku = xs => xs.slice().sort((a, b) => a.sku.localeCompare(b.sku));
    assert(result, 'exact catalog product set and prices',
      Array.isArray(got.items) && got.items.every(x => x && typeof x.sku === 'string') &&
      matches(bySku(got.items), bySku(e.value)));
  } else if (e.type === 'list') {
    assert(result, 'exact seeded items, ordering, filter and page metadata', matches(got, e.value));
    assert(result, 'returned rows belong only to authorized tenant', Array.isArray(got.items) &&
      got.items.every(x => x.tenant === e.tenant));
  } else {
    assert(result, 'exact documented persisted order/audit payload', matches(got, e.value));
  }
}
const bearer = actor => 'Bearer ' + actor;
const asBody = x => JSON.stringify(x);
function ownedOrder(data, opts, status) {
  return data && typeof data.id === 'string' && /^[a-zA-Z0-9_-]+$/.test(data.id) &&
    data.tenant === opts.tenant && data.sku === opts.sku && data.quantity === opts.quantity &&
    data.total_cents === opts.total_cents && data.customer === opts.customer.trim() &&
    data.status === status;
}
function create(opts, key, result, label='create') {
  const body = { sku: opts.sku, quantity: opts.quantity, customer: opts.customer };
  const created = call('POST', '/api/orders', bearer(opts.tenant+'-manager'), asBody(body),
    key, 201, result.category, label, result).data;
  assert(result, label + ': correct owner, pricing and initial status', ownedOrder(created, opts, 'processing'));
  if (typeof created.id !== 'string' || !/^[a-zA-Z0-9_-]+$/.test(created.id)) {
    throw new Error('Create did not provide a usable synthetic order ID');
  }
  return { id: created.id, body };
}
function replay(opts, key, created, result, normalize=false, label='same-key replay') {
  const payload = { ...created.body };
  if (normalize) payload.customer = payload.customer.trim();
  const returned = call('POST', '/api/orders', bearer(opts.tenant+'-manager'), asBody(payload),
    key, 200, result.category, label, result).data;
  assert(result, label + ': same persisted ID and correct total',
    returned.id === created.id && ownedOrder(returned, opts, 'processing'));
}
function readOrder(opts, created, status, result, label) {
  const r = call('GET', '/api/orders/'+created.id, bearer(opts.tenant+'-viewer'),
    undefined, undefined, 200, result.category, label, result).data;
  assert(result, label + ': independent viewer sees exact owner and persisted state',
    r.id === created.id && ownedOrder(r, opts, status));
}
function cancel(opts, created, result, label='cancel') {
  const r = call('POST', '/api/orders/'+created.id+'/cancel',
    bearer(opts.tenant+'-manager'), '{"confirmed":true}', undefined,
    200, result.category, label, result).data;
  assert(result, label + ': exact persisted state change', r.id === created.id && ownedOrder(r, opts, 'cancelled'));
}
function audit(opts, created, result, label='audit') {
  const a = call('GET', '/api/orders/'+created.id+'/events', bearer(opts.tenant+'-viewer'),
    undefined, undefined, 200, result.category, label, result).data;
  assert(result, label + ': exactly one create and one cancellation in order',
    matches(a, { items: [
      { order_id: created.id, tenant: opts.tenant, event: 'created' },
      { order_id: created.id, tenant: opts.tenant, event: 'cancelled' },
    ] }));
}
function positiveLifecycle(c, result) {
  const opts = { ...c, customer: c.normalize_customer ?
    '  Contract '+c.id+' synthetic  ' : 'Contract '+c.id+' synthetic' };
  const key = 'contract-' + c.id;
  const created = create(opts, key, result);
  replay(opts, key, created, result, c.normalize_customer);
  const changed = { ...created.body, quantity: c.quantity === 10 ? 9 : c.quantity + 1 };
  const conflict = call('POST', '/api/orders', bearer(c.tenant+'-manager'), asBody(changed),
    key, 409, result.category, 'changed-payload conflict', result).data;
  assert(result, 'changed-payload conflict opaque error', errorOnly(conflict));
  readOrder(opts, created, 'processing', result, 'read before cancellation');
  cancel(opts, created, result);
  readOrder(opts, created, 'cancelled', result, 'read cancellation persisted');
  const again = call('POST', '/api/orders/'+created.id+'/cancel',
    bearer(c.tenant+'-manager'), '{"confirmed":true}', undefined, 409,
    result.category, 'repeat cancellation conflict', result).data;
  assert(result, 'repeat cancellation does not expose order data', errorOnly(again));
  audit(opts, created, result);
}
function crossTenantLifecycle(c, result) {
  const key = 'contract-' + c.id;
  const a = { ...c, tenant: 'alpha', customer: 'Contract '+c.id+' alpha synthetic' };
  const b = { ...c, tenant: 'beta', customer: 'Contract '+c.id+' beta synthetic' };
  const ca = create(a, key, result, 'create alpha');
  const cb = create(b, key, result, 'create beta same key');
  assert(result, 'same key in separate tenant namespaces yields different order IDs', ca.id !== cb.id);
  replay(a, key, ca, result, false, 'replay alpha');
  replay(b, key, cb, result, false, 'replay beta');
  for (const [tenant, foreign] of [['alpha', cb], ['beta', ca]]) {
    const denied = call('GET', '/api/orders/'+foreign.id, bearer(tenant+'-viewer'),
      undefined, undefined, 404, result.category, 'cross-tenant denied '+tenant, result).data;
    assert(result, 'cross-tenant read opaque error '+tenant, errorOnly(denied));
  }
  cancel(a, ca, result, 'cancel alpha');
  cancel(b, cb, result, 'cancel beta');
  readOrder(a, ca, 'cancelled', result, 'read alpha persisted');
  readOrder(b, cb, 'cancelled', result, 'read beta persisted');
  audit(a, ca, result, 'audit alpha exact');
  audit(b, cb, result, 'audit beta exact');
}
export function setup() {
  const h = call('GET', '/health', undefined, undefined, undefined, 200, 'preflight', 'health');
  if (h.status !== 200 || h.data.status !== 'ok') fail('Synthetic health preflight failed.');
  for (const tenant of ['alpha', 'beta']) {
    const r = call('GET', '/api/orders', bearer(tenant+'-viewer'), undefined, undefined,
      200, 'preflight', 'seed list '+tenant);
    const exp = matrix.seed_orders.filter(x => x.tenant === tenant).slice().reverse();
    if (r.status !== 200 || !matches(r.data.items, exp) || r.data.total !== exp.length) {
      fail('Fresh synthetic fixture precondition failed; no contract cases executed.');
    }
  }
}

export default function() {
  for (const c of cases) {
    const result = createResult(c);
    const started = Date.now();
    try {
      if (c.kind === 'direct') {
        const r = call(c.method, c.path, c.auth, c.body, c.key,
          c.expected.status, c.category, 'direct contract', result);
        expectedBody(c, r.data, result);
      } else if (c.kind === 'lifecycle') positiveLifecycle(c, result);
      else if (c.kind === 'cross_tenant_lifecycle') crossTenantLifecycle(c, result);
      else throw new Error('Unknown case kind');
    } catch (err) {
      assert(result, 'case completed without runtime exception', false);
      // Error text is generated by this synthetic harness; no response body or actual token logged.
      result.error = String(err).slice(0, 200);
    }
    result.duration_ms = Date.now() - started;
    result.verdict = result.assertions.length > 0 &&
      result.assertions.every(a => a.passed) ? 'PASS' : 'FAIL';
    result.checks = result.assertions.length;
    result.passed_checks = result.assertions.filter(a => a.passed).length;
    result.failed_checks = result.checks - result.passed_checks;
    casePass.add(result.verdict === 'PASS', { category: c.category });
    caseCount.add(1);
    caseTime.add(result.duration_ms, { category: c.category });
    // Raw file log is parsed independently; exact one record per declared case.
    console.log('ORDERFLOW_CASE_RESULT ' + JSON.stringify(result));
  }
}

export function handleSummary(data) {
  const get = n => data.metrics[n] ? data.metrics[n].values : {};
  const failed = [];
  for (const [name, item] of Object.entries(data.metrics)) {
    for (const [rule, value] of Object.entries(item.thresholds || {})) {
      if (!value.ok) failed.push(name + ': ' + rule);
    }
  }
  const count = get('contract_case_count').count || 0;
  const passes = get('contract_case_pass');
  const checks = get('checks');
  const dur = get('http_req_duration');
  const reqs = get('http_reqs');
  const errors = get('http_req_failed');
  const report = {
    scope: 'Independent sequential functional contract matrix on fresh synthetic loopback fixture; not load-profile count.',
    declared_cases: cases.length, completed_cases: count, case_passed: passes.passes || 0,
    case_failed: passes.fails || 0, checks_passed: checks.passes || 0,
    checks_failed: checks.fails || 0, http_requests: reqs.count || 0,
    iterations: get('iterations').count || 0, http_p95_ms: dur['p(95)'] || 0,
    unexpected_http_failure_rate: errors.rate || 0, threshold_failures: failed,
    gate: count === cases.length && passes.rate === 1 && checks.rate === 1 &&
      failed.length === 0 && (errors.rate || 0) < 0.01 ? 'PASS' : 'FAIL',
    raw: data.metrics,
  };
  return {
    stdout: '[OrderFlow k6 contract matrix] '+report.gate+' | '+report.case_passed+'/'+
      report.declared_cases+' cases | '+report.http_requests+' HTTP requests | '+
      report.checks_passed+'/'+(report.checks_passed+report.checks_failed)+' checks\n',
    [REPORT]: JSON.stringify(report, null, 2),
  };
}
