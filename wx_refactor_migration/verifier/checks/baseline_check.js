'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const harness = require('../lib/harness');
const { Recorder } = require('../lib/recorder');

async function run(workspaceRoot, seed) {
  const rec = new Recorder('baseline');

  await rec.step('baseline.app_config_valid', async () => {
    const projectConfigPath = path.join(workspaceRoot, 'project.config.json');
    const appJsonPath = path.join(workspaceRoot, 'app.json');
    const projectConfig = harness.readJson(projectConfigPath);
    const appJson = harness.readJson(appJsonPath);
    assert.strictEqual(projectConfig.compileType, 'miniprogram');
    assert.ok(String(projectConfig.libVersion).startsWith('3.5'), 'libVersion should be 3.5+');
    assert.ok(Array.isArray(appJson.pages) && appJson.pages.length === 1);
    const page = appJson.pages[0];
    assert.ok(fs.existsSync(path.join(workspaceRoot, `${page}.js`)), `${page}.js missing`);
    assert.ok(fs.existsSync(path.join(workspaceRoot, `${page}.wxml`)), `${page}.wxml missing`);
    return `compileType=${projectConfig.compileType} libVersion=${projectConfig.libVersion} pages=${page}`;
  });

  const legacy = harness.loadLegacyWorkspace(workspaceRoot, 'legacy/pages/member_list.js');

  await rec.step('baseline.legacy_api_ignores_pagination', async () => {
    legacy.api.reset();
    const rows = legacy.api.getMembers({ page: 1, pageSize: 2 });
    assert.ok(Array.isArray(rows));
    assert.strictEqual(rows.length, seed.length, 'legacy api should ignore pagination and return full list');
    assert.ok(rows.length > 2);
    return `requested_pageSize=2 actual=${rows.length}`;
  });

  await rec.step('baseline.legacy_page_renders_all_on_load', async () => {
    const page = harness.instantiatePage(legacy.pageDef, legacy.wxStub);
    await page.onLoad();
    assert.strictEqual(page.data.list.length, seed.length);
    assert.ok(!Object.prototype.hasOwnProperty.call(page.data, 'pageSize'), 'legacy page has no pagination state');
    return `list=${page.data.list.length} total=${page.data.total}`;
  });

  await rec.step('baseline.legacy_duplicate_code_allowed', async () => {
    legacy.api.reset();
    const code = seed[0].memberCode;
    legacy.api.addMember({ memberCode: code, name: '重复样例（虚构）', level: 'bronze' });
    legacy.api.addMember({ memberCode: code, name: '重复样例2（虚构）', level: 'bronze' });
    const count = legacy.api.getMembers().filter((row) => row.memberCode === code).length;
    assert.ok(count >= 3, `legacy api should allow duplicate memberCode, count=${count}`);
    legacy.api.reset();
    return `duplicates_for_code=${count}`;
  });

  await rec.step('baseline.legacy_delete_is_hard_delete', async () => {
    legacy.api.reset();
    const code = seed[0].memberCode;
    const before = legacy.api.getMembers().length;
    const removed = legacy.api.deleteMember(code);
    const after = legacy.api.getMembers();
    assert.strictEqual(removed, true);
    assert.strictEqual(after.length, before - 1);
    assert.ok(!after.some((row) => row.memberCode === code), 'hard delete removes row entirely');
    assert.ok(!after.some((row) => row.status === 'deleted'), 'no soft-deleted residual row');
    legacy.api.reset();
    return `before=${before} after=${after.length}`;
  });

  await rec.step('baseline.legacy_concurrent_duplicate_inserts', async () => {
    legacy.api.reset();
    const code = 'M-LEGACY-CONC';
    await Promise.all(
      Array.from({ length: 5 }, (_, index) =>
        Promise.resolve().then(() =>
          legacy.api.addMember({ memberCode: code, name: `并发重复${index}（虚构）`, level: 'bronze' })
        )
      )
    );
    const count = legacy.api.getMembers().filter((row) => row.memberCode === code).length;
    assert.strictEqual(count, 5, 'legacy api without lock/unique lets all duplicate writes through');
    legacy.api.reset();
    return `concurrent_writes=5 duplicates=${count}`;
  });

  await rec.step('baseline.startup_no_network', async () => {
    assert.strictEqual(legacy.wxStub.calls.requests.length, 0);
    assert.ok(process.version.startsWith('v'), 'node runtime missing');
    return `node=${process.version} requests=0`;
  });

  return rec;
}

module.exports = { name: 'baseline', run };
