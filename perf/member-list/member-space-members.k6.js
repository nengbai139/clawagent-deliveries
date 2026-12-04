/*
 * 订单 2963 ·【S4-PERF-002】会员空间平台 · k6 压测脚本：会员列表、筛选与搜索
 *
 * 覆盖工作台会员列表接口的 4 类只读请求（request_type 标签）：
 *   1. default_list                 默认列表（含翻页，逐轮覆盖第 1..20 页）
 *   2. filter_industry_lifecycle    行业 + 生命周期状态 组合筛选（AND）
 *   3. search_enterprise_name       关键词搜索：企业名
 *   4. search_contact_name          关键词搜索：联系人姓名
 *
 * 负载：ramping-vus，50 → 100 → 150 VU，共 10 分钟（STAGE_PLAN 可覆盖，冒烟用）。
 * 阈值：总体及四类分组各自 http_req_duration p(95)<1000ms、http_req_failed rate<0.005，
 *       等于阈值即失败；任一分组越界 ⇒ 整轮失败（k6 退出码 99）。
 *
 * 环境变量（缺失即启动失败，不从代码里兜底）：
 *   BASE_URL（必填）        目标环境地址
 *   TEST_ACCOUNT / TEST_PASSWORD  登录账号口令（与 TEST_TOKEN 二选一）
 *   TEST_TOKEN（可选）      直接注入访问令牌
 *   MEMBERS_PATH / LOGIN_PATH / PAGE_SIZE / MAX_PAGE / THINK_TIME_S
 *   STAGE_PLAN / RUN_MODE / OUTPUT_DIR / SEED_VERSION / GIT_COMMIT
 */

import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution';

// ---------------------------------------------------------------------------
// 配置：全部来自环境变量 / 命令行 -e，不在代码里写死环境相关值
// ---------------------------------------------------------------------------
const BASE_URL = (__ENV.BASE_URL || '').replace(/\/+$/, '');
const MEMBERS_PATH = __ENV.MEMBERS_PATH || '/api/crm/members';
const LOGIN_PATH = __ENV.LOGIN_PATH || '/api/iam/auth/login';
const PAGE_SIZE = parseInt(__ENV.PAGE_SIZE || '20', 10);
const MAX_PAGE = parseInt(__ENV.MAX_PAGE || '20', 10);
const THINK_TIME_S = parseFloat(__ENV.THINK_TIME_S || '2');
const RUN_MODE = __ENV.RUN_MODE || 'test_env';
const OUTPUT_DIR = (__ENV.OUTPUT_DIR || 'perf/member-list/results').replace(/\/+$/, '');
const SEED_VERSION = __ENV.SEED_VERSION || 'n/a';
const GIT_COMMIT = __ENV.GIT_COMMIT || 'unknown';
const TEST_TOKEN = __ENV.TEST_TOKEN || '';
const TEST_ACCOUNT = __ENV.TEST_ACCOUNT || '';
const TEST_PASSWORD = __ENV.TEST_PASSWORD || '';
const REQUEST_TIMEOUT = (__ENV.REQUEST_TIMEOUT || '20s');
const K6_VERSION = __ENV.K6_VERSION || 'unknown';

// 运行标识与时间：k6 的 handleSummary 里拿不到 state.runId / k6Version，
// 这里在脚本初始化时生成，运行包装器会把真实的 k6 版本号补进来。
const RUN_ID = __ENV.RUN_ID || 'run-' + Date.now() + '-' + Math.floor(Math.random() * 100000);
const STARTED_AT_UTC = new Date().toISOString();

// 4 类受测请求（顺序即报告里的展示顺序）
const REQUEST_TYPES = [
  'default_list',
  'filter_industry_lifecycle',
  'search_enterprise_name',
  'search_contact_name',
];

// ---------------------------------------------------------------------------
// 阈值：验收标准硬性口径，不允许用环境变量放宽
//   p(95)<1000  —— P95 严格小于 1 秒
//   rate<0.005  —— 错误率严格小于 0.5%（等于即失败）
// 故障注入：sed 's/p(95)<1000/p(95)<1/g' 后 k6 必须以非零码退出
// ---------------------------------------------------------------------------
const P95_LIMIT = 'p(95)<1000';
const ERROR_RATE_LIMIT = 'rate<0.005';

const thresholds = {};
thresholds.http_req_duration = [P95_LIMIT];
thresholds.http_req_failed = [ERROR_RATE_LIMIT];
for (const t of REQUEST_TYPES) {
  thresholds['http_req_duration{request_type:' + t + '}'] = [P95_LIMIT];
  thresholds['http_req_failed{request_type:' + t + '}'] = [ERROR_RATE_LIMIT];
}

// ---------------------------------------------------------------------------
// 负载阶段：默认 50 VU×2min → 100 VU×2min → 150 VU×2min → 保持 150 VU×4min
// STAGE_PLAN 形如 "2m:50,2m:100,2m:150,4m:150"，冒烟时用 "5s:1" 之类
// ---------------------------------------------------------------------------
function parseStages(plan) {
  return plan.split(',').map((chunk) => {
    const [duration, target] = chunk.split(':');
    return { duration: duration.trim(), target: parseInt(target, 10) };
  });
}

const STAGE_PLAN = __ENV.STAGE_PLAN || '2m:50,2m:100,2m:150,4m:150';

export const options = {
  scenarios: {
    member_list_read: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: parseStages(STAGE_PLAN),
      gracefulRampDown: '30s',
      gracefulStop: '30s',
      exec: 'default',
      tags: { scenario: 'member_list_read' },
    },
  },
  thresholds: thresholds,
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  discardResponseBodies: true,
  noConnectionReuse: false,
};

// ---------------------------------------------------------------------------
// 工具函数
// ---------------------------------------------------------------------------
function authHeaders(token) {
  return {
    headers: {
      Authorization: 'Bearer ' + token,
      Accept: 'application/json',
    },
    timeout: REQUEST_TIMEOUT,
  };
}

function memberUrl(params) {
  const query = Object.keys(params)
    .filter((k) => params[k] !== undefined && params[k] !== null && params[k] !== '')
    .map((k) => encodeURIComponent(k) + '=' + encodeURIComponent(String(params[k])))
    .join('&');
  return BASE_URL + MEMBERS_PATH + (query ? '?' + query : '');
}

// 用环境里的地址做脱敏（只保留路径，host 打码）
function redactUrl(url) {
  return url.replace(/^https?:\/\/[^/]+/, 'http://<redacted-host>');
}

function requestTags(requestType, extra) {
  const tags = {
    request_type: requestType,
    vu_id: String(__VU),
    vu_iter: String(__ITER),
    iter_in_test: String(exec.scenario.iterationInTest),
  };
  if (extra) {
    for (const k of Object.keys(extra)) {
      tags[k] = String(extra[k]);
    }
  }
  return tags;
}

// ---------------------------------------------------------------------------
// setup：环境校验（地址、账号、接口契约、第 20 页是否存在）
// ---------------------------------------------------------------------------
export function setup() {
  if (!BASE_URL) {
    throw new Error('缺少环境变量 BASE_URL（目标环境地址）');
  }
  if (!TEST_TOKEN && !(TEST_ACCOUNT && TEST_PASSWORD)) {
    throw new Error('缺少鉴权信息：需要 TEST_TOKEN，或 TEST_ACCOUNT + TEST_PASSWORD');
  }

  let token = TEST_TOKEN;
  if (!token) {
    const loginRes = http.post(
      BASE_URL + LOGIN_PATH,
      JSON.stringify({ username: TEST_ACCOUNT, password: TEST_PASSWORD }),
      {
        headers: { 'Content-Type': 'application/json' },
        timeout: REQUEST_TIMEOUT,
        responseType: 'text',
        tags: { request_type: 'setup_probe' },
      },
    );
    if (loginRes.status !== 200) {
      throw new Error('登录失败：HTTP ' + loginRes.status + ' ' + redactUrl(loginRes.url));
    }
    const loginBody = loginRes.json();
    token = loginBody.access_token || loginBody.accessToken || loginBody.token;
    if (!token) {
      throw new Error('登录响应里没有 access_token，无法继续压测');
    }
  }

  const params = authHeaders(token);

  // ① 默认列表（第 1 页）—— 取一条真实数据用于推导筛选值与搜索词
  const first = http.get(
    memberUrl({ page: 1, page_size: PAGE_SIZE }),
    Object.assign({}, params, {
      responseType: 'text',
      tags: { request_type: 'setup_probe' },
    }),
  );
  if (first.status !== 200) {
    throw new Error('默认列表接口返回 HTTP ' + first.status + '，请核对 MEMBERS_PATH 与鉴权');
  }
  const firstBody = first.json();
  const items = firstBody.items || firstBody.data || firstBody.list || [];
  if (!items.length) {
    throw new Error('默认列表返回空数据，压测无意义：请先在目标环境注入足量虚构会员数据');
  }

  // ② 第 20 页必须存在（页码按 1 起）
  const lastPage = http.get(
    memberUrl({ page: MAX_PAGE, page_size: PAGE_SIZE }),
    Object.assign({}, params, {
      responseType: 'text',
      tags: { request_type: 'setup_probe' },
    }),
  );
  if (lastPage.status !== 200) {
    throw new Error('第 ' + MAX_PAGE + ' 页请求失败：HTTP ' + lastPage.status);
  }
  const lastBody = lastPage.json();
  const totalPages = lastBody.pages || lastBody.total_pages || 0;
  if (totalPages && totalPages < MAX_PAGE) {
    throw new Error('目标环境总页数 ' + totalPages + ' < ' + MAX_PAGE + '，无法覆盖第 ' + MAX_PAGE + ' 页');
  }

  // ③ 组合筛选与两种搜索必须可用
  const sample = items[0];
  const industry = __ENV.MEMBER_INDUSTRY || sample.industry;
  const lifecycle = __ENV.MEMBER_LIFECYCLE_STATUS || sample.lifecycle_status;
  const contacts = sample.contacts || sample.contact_list || [];
  const enterpriseKeyword = __ENV.KEYWORD_ENTERPRISE || sample.enterprise_name || sample.name;
  const contactKeyword =
    __ENV.KEYWORD_CONTACT || (contacts.length ? contacts[0].name : enterpriseKeyword);

  const filterRes = http.get(
    memberUrl({ page: 1, page_size: PAGE_SIZE, industry: industry, lifecycle_status: lifecycle }),
    Object.assign({}, params, { tags: { request_type: 'setup_probe' } }),
  );
  if (filterRes.status !== 200) {
    throw new Error('组合筛选接口返回 HTTP ' + filterRes.status);
  }

  const searchEnterprise = http.get(
    memberUrl({ page: 1, page_size: PAGE_SIZE, keyword: enterpriseKeyword, search_field: 'enterprise_name' }),
    Object.assign({}, params, { tags: { request_type: 'setup_probe' } }),
  );
  if (searchEnterprise.status !== 200) {
    throw new Error('企业名搜索接口返回 HTTP ' + searchEnterprise.status);
  }

  const searchContact = http.get(
    memberUrl({ page: 1, page_size: PAGE_SIZE, keyword: contactKeyword, search_field: 'contact_name' }),
    Object.assign({}, params, { tags: { request_type: 'setup_probe' } }),
  );
  if (searchContact.status !== 200) {
    throw new Error('联系人姓名搜索接口返回 HTTP ' + searchContact.status);
  }

  console.log(
    'setup 校验通过：base=' +
      redactUrl(BASE_URL) +
      ' industry=' + industry +
      ' lifecycle=' + lifecycle +
      ' keyword_enterprise=' + enterpriseKeyword +
      ' keyword_contact=' + contactKeyword +
      ' total_pages=' + totalPages,
  );

  return {
    token: token,
    industry: industry,
    lifecycle: lifecycle,
    enterpriseKeyword: enterpriseKeyword,
    contactKeyword: contactKeyword,
  };
}

// ---------------------------------------------------------------------------
// default：每轮发 4 类请求
// ---------------------------------------------------------------------------
export default function (data) {
  const params = authHeaders(data.token);

  // 1) 默认列表 + 翻页：逐轮轮转第 1..MAX_PAGE 页，保证第 20 页被压到
  const page = (__ITER % MAX_PAGE) + 1;
  const listRes = http.get(
    memberUrl({ page: page, page_size: PAGE_SIZE }),
    Object.assign({}, params, { tags: requestTags('default_list', { page: page }) }),
  );
  check(listRes, { '默认列表返回 200': (r) => r.status === 200 });

  // 2) 行业 + 生命周期状态 组合筛选（AND）
  const filterRes = http.get(
    memberUrl({
      page: 1,
      page_size: PAGE_SIZE,
      industry: data.industry,
      lifecycle_status: data.lifecycle,
    }),
    Object.assign({}, params, {
      tags: requestTags('filter_industry_lifecycle', {
        industry: data.industry,
        lifecycle_status: data.lifecycle,
      }),
    }),
  );
  check(filterRes, { '组合筛选返回 200': (r) => r.status === 200 });

  // 3) 关键词搜索：企业名
  const searchEnterprise = http.get(
    memberUrl({
      page: 1,
      page_size: PAGE_SIZE,
      keyword: data.enterpriseKeyword,
      search_field: 'enterprise_name',
    }),
    Object.assign({}, params, {
      tags: requestTags('search_enterprise_name', { search_field: 'enterprise_name' }),
    }),
  );
  check(searchEnterprise, { '企业名搜索返回 200': (r) => r.status === 200 });

  // 4) 关键词搜索：联系人姓名
  const searchContact = http.get(
    memberUrl({
      page: 1,
      page_size: PAGE_SIZE,
      keyword: data.contactKeyword,
      search_field: 'contact_name',
    }),
    Object.assign({}, params, {
      tags: requestTags('search_contact_name', { search_field: 'contact_name' }),
    }),
  );
  check(searchContact, { '联系人名搜索返回 200': (r) => r.status === 200 });

  sleep(THINK_TIME_S);
}

// ---------------------------------------------------------------------------
// handleSummary：输出 JSON 汇总（总体 + 四类分组的样本数 / P95 / 错误率 / 阈值）
// ---------------------------------------------------------------------------
function metricValue(data, name, field) {
  const m = data.metrics[name];
  if (!m || !m.values) {
    return null;
  }
  return m.values[field];
}

function groupStats(data, requestType) {
  const durName = 'http_req_duration{request_type:' + requestType + '}';
  const failName = 'http_req_failed{request_type:' + requestType + '}';
  const p95 = metricValue(data, durName, 'p(95)');
  const failedRate = metricValue(data, failName, 'rate');
  // http_req_failed 是 Rate 指标：每个请求一个样本，值为 true 表示失败
  // （k6 的 Rate 口径：passes = 值为 true 的样本数 = 失败数，fails = 成功数）
  const errorCount = metricValue(data, failName, 'passes');
  const okCount = metricValue(data, failName, 'fails');
  const samples = errorCount === null || okCount === null ? 0 : errorCount + okCount;
  return {
    request_type: requestType,
    samples: samples,
    p95_ms: p95 === null ? null : Math.round(p95 * 1000) / 1000,
    avg_ms: metricValue(data, durName, 'avg'),
    max_ms: metricValue(data, durName, 'max'),
    error_rate: failedRate === null ? null : Math.round(failedRate * 1000000) / 1000000,
    error_count: errorCount === null ? null : errorCount,
    threshold_p95: P95_LIMIT,
    threshold_error_rate: ERROR_RATE_LIMIT,
  };
}

function thresholdVerdict(data, metricName) {
  // k6 的 metrics[x].thresholds 是 {表达式: {ok: bool}} 的字典
  const m = data.metrics[metricName];
  if (!m || !m.thresholds) {
    return null;
  }
  const expressions = Object.keys(m.thresholds);
  if (!expressions.length) {
    return null;
  }
  let ok = true;
  for (const expression of expressions) {
    if (!m.thresholds[expression].ok) {
      ok = false;
    }
  }
  return { expression: expressions.join(', '), ok: ok };
}

export function handleSummary(data) {
  const overall = {
    request_type: 'overall',
    samples: metricValue(data, 'http_reqs', 'count') || 0,
    p95_ms: metricValue(data, 'http_req_duration', 'p(95)'),
    avg_ms: metricValue(data, 'http_req_duration', 'avg'),
    max_ms: metricValue(data, 'http_req_duration', 'max'),
    error_rate: metricValue(data, 'http_req_failed', 'rate'),
    error_count:
      Math.round(
        (metricValue(data, 'http_req_failed', 'rate') || 0) *
          (metricValue(data, 'http_reqs', 'count') || 0),
      ),
    threshold_p95: P95_LIMIT,
    threshold_error_rate: ERROR_RATE_LIMIT,
    note: '总体统计包含 setup 阶段的契约探测请求（request_type=setup_probe）',
  };

  const groups = REQUEST_TYPES.map((t) => groupStats(data, t));

  const thresholdResults = [];
  let allOk = true;
  for (const name of Object.keys(thresholds)) {
    const verdict = thresholdVerdict(data, name);
    if (!verdict) {
      continue;
    }
    thresholdResults.push({ metric: name, expression: verdict.expression, ok: verdict.ok });
    if (!verdict.ok) {
      allOk = false;
    }
  }

  // 每类请求都必须有有效样本，缺样本视为不通过（防止"空跑也算通过"）
  const missingSamples = groups.filter((g) => !g.samples || g.samples <= 0).map((g) => g.request_type);
  if (missingSamples.length > 0) {
    allOk = false;
  }

  const startedAt = STARTED_AT_UTC;
  const finishedAt = new Date().toISOString();

  const summary = {
    run_id: RUN_ID,
    mode: RUN_MODE,
    target: 'member list read API（' + redactUrl(BASE_URL) + MEMBERS_PATH + '）',
    base_url_redacted: redactUrl(BASE_URL),
    started_at_utc: startedAt,
    finished_at_utc: finishedAt,
    duration_seconds: data.state ? Math.round(data.state.testRunDurationMs) / 1000 : null,
    k6_version: K6_VERSION,
    code_version: GIT_COMMIT,
    seed_version: SEED_VERSION,
    stage_plan: STAGE_PLAN,
    page_size: PAGE_SIZE,
    max_page: MAX_PAGE,
    overall: overall,
    request_types: groups,
    thresholds: thresholdResults,
    missing_sample_types: missingSamples,
    pass: allOk,
    exit_code: allOk ? 0 : 99,
    exit_code_source: 'handleSummary（由 k6 阈值判定推导；运行包装器会用真实退出码覆盖）',
    generated_by: 'member-space-members.k6.js::handleSummary',
  };

  // 供人工复核的文本（依据 k6 指标生成，非编造）
  const lines = [];
  lines.push('');
  lines.push('  阈值判定（总体 + 四类分组）：');
  for (const t of thresholdResults) {
    lines.push(
      '   ' + (t.ok ? '✓' : '✗') + ' ' + t.metric + ' 阈值 ' + t.expression + ' => ' + (t.ok ? 'pass' : 'fail'),
    );
  }
  lines.push('');
  lines.push('  分组统计：');
  lines.push('   request_type                       samples   p95(ms)      error_rate');
  lines.push('   overall                           ' + overall.samples + '        ' + overall.p95_ms + '     ' + overall.error_rate);
  for (const g of groups) {
    lines.push(
      '   ' + g.request_type.padEnd(32) + ' ' + g.samples + '    ' + g.p95_ms + '     ' + g.error_rate,
    );
  }
  if (missingSamples.length > 0) {
    lines.push('   ✗ 以下请求类型没有有效样本：' + missingSamples.join(', '));
  }
  lines.push('   总体结论：' + (allOk ? 'pass' : 'fail'));
  lines.push('');

  return {
    stdout: lines.join('\n'),
    [OUTPUT_DIR + '/member-list-summary.json']: JSON.stringify(summary, null, 2) + '\n',
  };
}
