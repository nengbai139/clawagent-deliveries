// k6 压测脚本（可选）：给应用侧 /metrics 制造真实流量。
//
// 用法：
//     k6 run -e BASE_URL=http://localhost:8000 ops/monitoring/load/k6_smoke.js
//
// ⚠️ 只打**本地或客户自有环境**的地址；脚本不向任何外部服务发送数据。
// 目的：验证「请求量 / 时延分位数 / 错误比例」这几个指标会随流量变化，
//       并用来核对 Grafana 面板的曲线是否符合预期。

import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 20 },
    { duration: '1m', target: 50 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<1000', 'p(99)<3000'],
    http_req_failed: ['rate<0.01'],
  },
};

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

export default function () {
  const health = http.get(`${BASE_URL}/healthz`);
  check(health, {
    'healthz 200': (r) => r.status === 200,
  });

  // 扫码登录 start（只测到「参数校验」这一步，不需要真实厂商）
  const start = http.get(
    `${BASE_URL}/api/iam/auth/qr/fake/start?redirect_uri=` +
      encodeURIComponent('https://portal.example.test/iam/qr/callback'),
  );
  check(start, {
    'qr start 有响应': (r) => r.status === 200 || r.status === 400,
  });

  sleep(0.2);
}
