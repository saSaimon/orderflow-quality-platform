// Synthetic, isolated OrderFlow performance and contract validation.
import http from 'k6/http';
import { check, sleep, fail } from 'k6';
import { Rate, Trend, Counter } from 'k6/metrics';
import exec from 'k6/execution';

const base = __ENV.BASE_URL || 'http://127.0.0.1:8778';
// Bind to an explicit numeric local-only HTTP origin. Never follow redirects.
if (!/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}$/.test(base) ||
    Number(base.split(':').pop()) > 65535) {
  throw new Error('BASE_URL must be literal http://127.0.0.1:<port>; external targets forbidden.');
}
const profile = __ENV.PROFILE || 'smoke';
const profiles = {
  smoke: { executor: 'shared-iterations', vus: 1, iterations: 3, maxDuration: '15s' },
  baseline: { executor: 'constant-vus', vus: 3, duration: '12s', gracefulStop: '5s' },
  peak: { executor: 'ramping-vus', startVUs: 1, stages: [
    { duration: '4s', target: 3 }, { duration: '4s', target: 5 },
    { duration: '6s', target: 5 }, { duration: '4s', target: 0 },
  ], gracefulRampDown: '5s', gracefulStop: '5s' },
  lifecycle: { executor: 'shared-iterations', vus: 1, iterations: 2, maxDuration: '15s' },
};
if (!(profile in profiles)) throw new Error('Unknown profile; choose smoke, baseline, peak, lifecycle.');
if (profile === 'lifecycle' && __ENV.ALLOW_SYNTHETIC_WRITES !== '1') {
  throw new Error('Lifecycle explicitly requires ALLOW_SYNTHETIC_WRITES=1 and a fresh isolated DB.');
}
const reportPath = __ENV.REPORT_PATH || 'evidence/latest.json';
if (!/^evidence\/[a-zA-Z0-9][a-zA-Z0-9._-]*\.json$/.test(reportPath)) {
  throw new Error('REPORT_PATH must name a JSON file directly inside evidence/.');
}
const tenantIntegrity = new Rate('tenant_integrity');
const contractIntegrity = new Rate('contract_integrity');
const completedJourneys = new Counter('completed_journeys');
const journeyDuration = new Trend('journey_duration', true);
const operationLatency = new Trend('operation_latency', true);
export const options = {
  scenarios: { [profile]: profiles[profile] },
  maxRedirects: 0,
  discardResponseBodies: false,
  summaryTrendStats: ['min', 'avg', 'med', 'p(90)', 'p(95)', 'max'],
  thresholds: {
    checks: ['rate==1'],
    contract_integrity: ['rate==1'],
    tenant_integrity: ['rate==1'],
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
    ...(profile === 'lifecycle' ? {} : { 'operation_latency{operation:list_alpha}': ['p(95)<350'] }),
    completed_journeys: ['count>0'],
  },
  tags: { target: 'orderflow-local-synthetic', profile },
};

function req(method, path, token, operation, expected = 200, body = null, key = null) {
  if (!/^\/(?:health|api\/)/.test(path) || path.startsWith('//')) fail('unexpected endpoint path');
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  if (body !== null) headers['Content-Type'] = 'application/json';
  if (key) headers['Idempotency-Key'] = key;
  const r = http.request(method, base + path, body !== null ? JSON.stringify(body) : null, {
    headers, timeout: '3s', redirects: 0,
    tags: { name: operation, operation },
    responseCallback: http.expectedStatuses(expected),
  });
  operationLatency.add(r.timings.duration, { operation });
  let json = null;
  try { json = r.json(); } catch (_) { /* Guard below asserts valid JSON. */ }
  const statusOK = r.status === expected && typeof json === 'object' && json !== null;
  check(r, { [operation + ': exact status and JSON']: () => statusOK }, { operation });
  contractIntegrity.add(statusOK, { operation });
  return { status: r.status, json: json || {} };
}
function assertion(operation, description, passed, tenant = false) {
  const ok = passed === true;
  check(ok, { [operation + ': ' + description]: v => v === true }, { operation });
  contractIntegrity.add(ok, { operation });
  if (tenant) tenantIntegrity.add(ok, { operation });
  return ok;
}
function list(token, operation, suffix = '') {
  return req('GET', '/api/orders' + suffix, token, operation);
}
function correctList(x, tenant) {
  return Array.isArray(x.items) && Number.isInteger(x.total) && Number.isInteger(x.page) &&
    Number.isInteger(x.limit) && x.total >= x.items.length &&
    x.items.every(o => o.tenant === tenant && typeof o.id === 'string' &&
      Number.isInteger(o.quantity) && Number.isInteger(o.total_cents));
}
function seededSnapshot() {
  const a = list('alpha-viewer', 'fixture_alpha').json;
  const b = list('beta-viewer', 'fixture_beta').json;
  const idsA = Array.isArray(a.items) ? a.items.map(o => o.id).sort().join(',') : '';
  const idsB = Array.isArray(b.items) ? b.items.map(o => o.id).sort().join(',') : '';
  return { alpha: a, beta: b, idsA, idsB };
}

export function setup() {
  const h = req('GET', '/health', null, 'health_setup').json;
  const f = seededSnapshot();
  if (h.status !== 'ok' || !correctList(f.alpha, 'alpha') || !correctList(f.beta, 'beta') ||
      f.alpha.total !== 2 || f.beta.total !== 1 ||
      f.idsA !== 'ORD-A-1001,ORD-A-1002' || f.idsB !== 'ORD-B-1001') {
    fail('Precondition failed: target must be a fresh OrderFlow seed fixture. No workload started.');
  }
  const expected = f.alpha.items.find(o => o.id === 'ORD-A-1002');
  if (!expected || expected.status !== 'processing' ||
      expected.sku !== 'MUG' || expected.quantity !== 2 || expected.total_cents !== 3000) {
    fail('Seed data contract mismatch; no workload started.');
  }
  return { runId: String(Date.now()), alpha: f.alpha.total, beta: f.beta.total };
}
function readJourney() {
  const p = req('GET', '/api/products', 'alpha-viewer', 'catalog').json;
  assertion('catalog', 'catalog contains expected synthetic prices', Array.isArray(p.items) &&
    p.items.some(x => x.sku === 'LAMP' && x.price_cents === 2500) &&
    p.items.some(x => x.sku === 'MUG' && x.price_cents === 1500) &&
    p.items.some(x => x.sku === 'CABLE' && x.price_cents === 800));
  const a = list('alpha-viewer', 'list_alpha', '?status=processing&page=1&limit=5').json;
  assertion('list_alpha', 'alpha filters and pagination own tenant only', correctList(a, 'alpha') &&
    a.page === 1 && a.limit === 5 && a.items.length === 1 &&
    a.items[0].id === 'ORD-A-1002' && a.items[0].status === 'processing', true);
  const b = list('beta-viewer', 'list_beta', '?page=1&limit=5').json;
  assertion('list_beta', 'beta tenant isolation', correctList(b, 'beta') &&
    b.total === 1 && b.items[0].id === 'ORD-B-1001', true);
  const o = req('GET', '/api/orders/ORD-A-1002', 'alpha-viewer', 'order_detail').json;
  assertion('order_detail', 'seeded amount and owner', o.id === 'ORD-A-1002' &&
    o.tenant === 'alpha' && o.quantity === 2 && o.total_cents === 3000 &&
    o.status === 'processing', true);
  const foreign = req('GET', '/api/orders/ORD-B-1001', 'alpha-viewer', 'foreign_order', 404).json;
  assertion('foreign_order', 'foreign order not disclosed',
    typeof foreign.error === 'string' && !foreign.id && !foreign.tenant, true);
  const e = req('GET', '/api/orders/ORD-A-1002/events', 'alpha-viewer', 'order_events').json;
  assertion('order_events', 'audit event ownership and seeded create event',
    Array.isArray(e.items) && e.items.length === 1 &&
    e.items[0].order_id === 'ORD-A-1002' && e.items[0].event === 'created' &&
    e.items[0].tenant === 'alpha', true);
  const unauth = req('GET', '/api/orders', null, 'unauthorized_list', 401).json;
  assertion('unauthorized_list', 'unauthorized body has no order items',
    typeof unauth.error === 'string' && !unauth.items, true);
}
function lifecycleJourney(data) {
  const key = 'k6-' + data.runId + '-' + exec.vu.idInTest + '-' + exec.scenario.iterationInTest;
  const payload = { sku: 'LAMP', quantity: 2, customer: 'Synthetic performance ' + key };
  const created = req('POST', '/api/orders', 'alpha-manager', 'create_order', 201, payload, key).json;
  const idOK = typeof created.id === 'string' && /^[a-zA-Z0-9_-]+$/.test(created.id);
  assertion('create_order', 'created alpha manager order and calculated total', idOK &&
    created.tenant === 'alpha' && created.status === 'processing' && created.total_cents === 5000, true);
  if (!idOK) fail('No valid order ID from create');
  const path = '/api/orders/' + created.id;
  const replay = req('POST', '/api/orders', 'alpha-manager', 'idempotent_replay', 200, payload, key).json;
  assertion('idempotent_replay', 'same persisted order, no duplicates', replay.id === created.id &&
    replay.total_cents === 5000);
  const mismatch = req('POST', '/api/orders', 'alpha-manager', 'key_conflict', 409,
    { ...payload, quantity: 3 }, key).json;
  assertion('key_conflict', 'conflicting payload rejected', typeof mismatch.error === 'string');
  const denied = req('POST', path + '/cancel', 'alpha-viewer', 'viewer_cancel', 403, { confirmed: true }).json;
  assertion('viewer_cancel', 'viewer cannot mutate', typeof denied.error === 'string', true);
  const foreign = req('GET', path, 'beta-manager', 'foreign_created_order', 404).json;
  assertion('foreign_created_order', 'beta cannot read alpha created order',
    typeof foreign.error === 'string' && !foreign.id, true);
  const cancel = req('POST', path + '/cancel', 'alpha-manager', 'cancel_order', 200, { confirmed: true }).json;
  assertion('cancel_order', 'cancel confirmation changes state', cancel.id === created.id && cancel.status === 'cancelled');
  const independent = req('GET', path, 'alpha-viewer', 'persisted_order').json;
  assertion('persisted_order', 'read-back sees persisted cancellation and total',
    independent.id === created.id && independent.status === 'cancelled' &&
    independent.tenant === 'alpha' && independent.total_cents === 5000, true);
  const audit = req('GET', path + '/events', 'alpha-viewer', 'persisted_audit').json;
  const events = audit.items || [];
  assertion('persisted_audit', 'one create and one cancellation persisted',
    events.length === 2 && events.every(x => x.order_id === created.id && x.tenant === 'alpha') &&
    events.filter(x => x.event === 'created').length === 1 &&
    events.filter(x => x.event === 'cancelled').length === 1, true);
}

export default function(data) {
  const began = Date.now();
  if (profile === 'lifecycle') lifecycleJourney(data);
  else readJourney();
  journeyDuration.add(Date.now() - began);
  completedJourneys.add(1);
  sleep(profile === 'lifecycle' ? 0.5 : 1.25);
}

export function teardown(data) {
  const a = list('alpha-viewer', 'final_alpha').json;
  const b = list('beta-viewer', 'final_beta').json;
  const expectedDelta = profile === 'lifecycle' ? 2 : 0;
  assertion('final_alpha', 'expected final alpha count', correctList(a, 'alpha') &&
    a.total === data.alpha + expectedDelta, true);
  assertion('final_beta', 'beta fixture unchanged', correctList(b, 'beta') &&
    b.total === data.beta && b.items[0].id === 'ORD-B-1001' && b.items[0].status === 'processing', true);
}

export function handleSummary(data) {
  const thresholdFailures = [];
  for (const [metric, item] of Object.entries(data.metrics)) {
    for (const [rule, result] of Object.entries(item.thresholds || {})) {
      if (!result.ok) thresholdFailures.push(metric + ': ' + rule);
    }
  }
  const get = name => data.metrics[name] ? data.metrics[name].values : {};
  const reqs = get('http_reqs');
  const iters = get('iterations');
  const checks = get('checks');
  const failures = get('http_req_failed');
  const duration = get('http_req_duration');
  const integrity = get('tenant_integrity');
  const contract = get('contract_integrity');
  const journeys = get('completed_journeys');
  const fullReport = {
    schemaVersion: 1,
    scope: 'Local synthetic fixture; no production or shared environment performance claim.',
    profile,
    origin: base,
    configuredScenario: profiles[profile],
    gate: thresholdFailures.length === 0 && (journeys.count || 0) > 0 && checks.rate === 1 &&
      integrity.rate === 1 && contract.rate === 1 && (failures.rate || 0) < 0.01 &&
      Number(duration['p(95)']) < 500 ? 'PASS' : 'FAIL',
    thresholdFailures,
    metrics: {
      requests: reqs.count || 0, requestsPerSecond: reqs.rate || 0,
      iterations: iters.count || 0, completedJourneys: journeys.count || 0,
      checksPassed: checks.passes || 0, checksFailed: checks.fails || 0,
      checkRate: checks.rate || 0, unexpectedHttpFailureRate: failures.rate || 0,
      tenantIntegrityRate: integrity.rate || 0, contractIntegrityRate: contract.rate || 0,
      meanMs: duration.avg || 0, p90Ms: duration['p(90)'] || 0,
      p95Ms: duration['p(95)'] || 0, maxMs: duration.max || 0,
      journeyP95Ms: get('journey_duration')['p(95)'] || 0,
    },
    raw: data.metrics,
  };
  const m = fullReport.metrics;
  const summary = '[OrderFlow k6] ' + profile + ' | ' + fullReport.gate + '\n' +
    'requests=' + m.requests + ' iterations=' + m.iterations + ' checks=' +
    m.checksPassed + '/' + (m.checksPassed+m.checksFailed) + ' p95=' + m.p95Ms.toFixed(2) +
    'ms unexpected_error_rate=' + (100*m.unexpectedHttpFailureRate).toFixed(2) + '%\n' +
    'Local synthetic fixture only. Report: ' + reportPath + '\n';
  return { stdout: summary, [reportPath]: JSON.stringify(fullReport, null, 2) };
}
