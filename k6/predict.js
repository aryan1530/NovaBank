import http from 'k6/http';
import { check } from 'k6';

export const options = {
  stages: [
    { duration: '20s', target: 50 },
    { duration: '40s', target: 200 },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<250'],
  },
};

const modelUrl = __ENV.ML_BASE_URL || 'http://localhost:8090';

export default function () {
  const response = http.post(`${modelUrl}/predict`, JSON.stringify({
    amount: 24500,
    channel: 'IMPS',
    hour: 23,
    frequency_1h: 3,
    new_payee: 1,
    international: 0,
  }), { headers: { 'Content-Type': 'application/json' } });
  check(response, {
    'predict succeeds': (r) => r.status === 200,
    'predict returns score and threshold': (r) => {
      if (r.status !== 200) return false;
      const body = r.json();
      return Number.isFinite(body.score) && Number.isFinite(body.threshold);
    },
  });
}

export function handleSummary(data) {
  return { [__ENV.SUMMARY_PATH || 'k6-predict-summary.json']: JSON.stringify(data, null, 2) };
}
