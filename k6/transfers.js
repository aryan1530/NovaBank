import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const transferErrors = new Rate('transfer_errors');
const reviewedDuringOutage = new Counter('transfers_reviewed_during_ml_outage');
const transferLatency = new Trend('transfer_latency', true);

export const options = {
  stages: [
    { duration: '30s', target: 50 },
    { duration: '60s', target: 200 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<1500'],
    transfer_errors: ['rate<0.01'],
  },
};

const baseUrl = __ENV.BASE_URL || 'http://localhost:8080';
const token = __ENV.ACCESS_TOKEN;
const runId = __ENV.RUN_ID || `local-${Date.now()}`;
const amount = Number(__ENV.AMOUNT || '1.00');

export default function () {
  if (!token || !__ENV.DEBIT_ACCOUNT_ID || !__ENV.CREDIT_ACCOUNT_ID) {
    throw new Error('Set ACCESS_TOKEN, DEBIT_ACCOUNT_ID, and CREDIT_ACCOUNT_ID. Use two test-owned accounts with sufficient funds.');
  }
  const key = `${runId}-${__VU}-${__ITER}`;
  const response = http.post(`${baseUrl}/api/v1/transfers`, JSON.stringify({
    debitAccountId: Number(__ENV.DEBIT_ACCOUNT_ID),
    creditAccountId: Number(__ENV.CREDIT_ACCOUNT_ID),
    amount,
    channel: 'IMPS',
    narration: 'k6 simulated transfer load',
    international: false,
  }), {
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
      'Idempotency-Key': key,
    },
  });
  transferLatency.add(response.timings.duration);
  let body = {};
  try { body = response.json(); } catch (_) { /* invalid response is counted below */ }
  const ok = check(response, { 'transfer accepted or reviewed': (r) => r.status === 200 || r.status === 201 });
  const outageHandled = __ENV.ML_DOWN !== 'true' || body.status === 'REVIEW' || body.status === 'HELD_FRAUD';
  if (__ENV.ML_DOWN === 'true' && outageHandled) reviewedDuringOutage.add(1);
  check(response, { 'ML outage routes to review/hold': () => outageHandled });
  transferErrors.add(!ok || !outageHandled);
  sleep(0.2);
}

export function handleSummary(data) {
  return { [__ENV.SUMMARY_PATH || 'k6-transfer-summary.json']: JSON.stringify(data, null, 2) };
}
