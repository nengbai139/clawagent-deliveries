#!/usr/bin/env node
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');

const REQUIRED_FILES = [
  'TASK.md',
  'SOURCES.md',
  'LICENSE.md',
  'workspace/app.js',
  'workspace/app.json',
  'workspace/project.config.json',
  'workspace/pages/productList/productList.js',
  'workspace/pages/productList/productList.wxml',
  'workspace/pages/productList/productList.wxss',
  'workspace/utils/mockApi.js',
  'workspace/pages/productDetail/productDetail.js',
  'reference_solution/pages/productList/productList.js',
  'reference_solution/utils/mockApi.js',
  'verifier/run.js',
  'verifier/harness.js',
  'verifier/config.js',
  'verifier/checks/functionalCheck.js',
  'verifier/checks/regressionCheck.js',
  'verifier/checks/perfCheck.js',
];

function walkFiles(dir, base) {
  const result = [];
  fs.readdirSync(dir, { withFileTypes: true }).forEach((entry) => {
    const full = path.join(dir, entry.name);
    const rel = path.relative(base, full).split(path.sep).join('/');
    if (entry.isDirectory()) result.push(...walkFiles(full, base));
    else result.push(rel);
  });
  return result.sort();
}

const tests = [
  {
    name: 'test_deliverable_manifest_complete',
    run: async () => {
      REQUIRED_FILES.forEach((rel) => {
        const full = path.join(ROOT, rel);
        assert.ok(fs.existsSync(full), `缺少交付文件: ${rel}`);
        assert.ok(fs.statSync(full).size > 0, `交付文件为空: ${rel}`);
      });
      return `required=${REQUIRED_FILES.length}`;
    },
  },
  {
    name: 'test_task_md_documents_scenario_steps_thresholds',
    run: async () => {
      const content = fs.readFileSync(path.join(ROOT, 'TASK.md'), 'utf8');
      ['任务说明', '初始', '参考解', 'verifier', '复现步骤', '首屏', '500', '55', '20', 'node verifier/run.js']
        .forEach((keyword) => {
          assert.ok(content.includes(keyword), `TASK.md 缺少关键内容: ${keyword}`);
        });
      return 'keywords=ok';
    },
  },
  {
    name: 'test_workspace_has_miniprogram_manifest',
    run: async () => {
      const appJson = JSON.parse(fs.readFileSync(path.join(ROOT, 'workspace/app.json'), 'utf8'));
      assert.ok(Array.isArray(appJson.pages));
      assert.ok(appJson.pages.includes('pages/productList/productList'));
      assert.ok(appJson.pages.includes('pages/productDetail/productDetail'));
      const project = JSON.parse(
        fs.readFileSync(path.join(ROOT, 'workspace/project.config.json'), 'utf8')
      );
      assert.equal(project.compileType, 'miniprogram');
      assert.ok(String(project.libVersion).startsWith('3.3.'));
      const appJs = fs.readFileSync(path.join(ROOT, 'workspace/app.js'), 'utf8');
      assert.ok(appJs.includes('App('));
      return `pages=${appJson.pages.length} libVersion=${project.libVersion}`;
    },
  },
  {
    name: 'test_verifier_has_12_functional_8_regression_3_perf_checks',
    run: async () => {
      const functional = require('./checks/functionalCheck');
      const regression = require('./checks/regressionCheck');
      const perf = require('./checks/perfCheck');
      assert.equal(functional.tests.length, 12);
      assert.equal(regression.tests.length, 8);
      assert.equal(perf.tests.length, 3);
      return `functional=${functional.tests.length} regression=${regression.tests.length} perf=${perf.tests.length}`;
    },
  },
  {
    name: 'test_sources_covers_every_deliverable_file',
    run: async () => {
      const sources = fs.readFileSync(path.join(ROOT, 'SOURCES.md'), 'utf8');
      const files = walkFiles(ROOT, ROOT);
      const missing = files.filter((rel) => !sources.includes(`\`${rel}\``));
      assert.deepEqual(missing, [], `SOURCES.md 未覆盖: ${missing.join(', ')}`);
      return `covered=${files.length}`;
    },
  },
  {
    name: 'test_license_declares_synthetic_data_and_training_rights',
    run: async () => {
      const license = fs.readFileSync(path.join(ROOT, 'LICENSE.md'), 'utf8');
      ['MIT', '虚构', 'AI 模型训练', '改写'].forEach((keyword) => {
        assert.ok(license.includes(keyword), `LICENSE.md 缺少: ${keyword}`);
      });
      const mockApi = fs.readFileSync(path.join(ROOT, 'workspace/utils/mockApi.js'), 'utf8');
      assert.ok(mockApi.includes('虚构商品'));
      assert.ok(!/https?:\/\//.test(mockApi), 'mockApi 不应访问外部网络');
      return 'license=synthetic+training+mit';
    },
  },
  {
    name: 'test_no_real_credentials_or_secrets_in_deliverables',
    run: async () => {
      const patterns = [
        /AKIA[0-9A-Z]{16}/,
        /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
        /ghp_[A-Za-z0-9]{36}/,
      ];
      const files = walkFiles(ROOT, ROOT).filter((rel) => !rel.endsWith('.png'));
      files.forEach((rel) => {
        const content = fs.readFileSync(path.join(ROOT, rel), 'utf8');
        patterns.forEach((pattern) => {
          assert.ok(!pattern.test(content), `${rel} 命中凭据模式 ${pattern}`);
        });
      });
      return `scanned=${files.length}`;
    },
  },
];

async function main() {
  let passed = 0;
  for (const test of tests) {
    try {
      const detail = await test.run();
      passed += 1;
      console.log(`  [PASS] manifest::${test.name}${detail ? ` (${detail})` : ''}`);
    } catch (err) {
      console.log(`  [FAIL] manifest::${test.name} — ${err && err.message ? err.message : err}`);
    }
  }
  console.log(`manifest: ${passed}/${tests.length} passed`);
  process.exitCode = passed === tests.length ? 0 : 1;
}

if (require.main === module) {
  main();
}

module.exports = { name: 'manifest', tests };
