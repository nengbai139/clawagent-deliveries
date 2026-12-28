'use strict';

const fs = require('fs');
const path = require('path');
const paths = require('../lib/paths');
const { MiniRuntime } = require('../lib/mini_runtime');
const { MEMBERS } = require('../lib/seed');
const { runCases, assert } = require('../lib/check_runner');
const { runDirectCli } = require('../lib/cli');

function read(rel) {
  return fs.readFileSync(path.join(paths.ROOT, rel), 'utf8');
}

function walkFiles(dir, out) {
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name);
    const stat = fs.statSync(full);
    if (stat.isDirectory()) {
      walkFiles(full, out);
    } else {
      out.push(full);
    }
  }
  return out;
}

const cases = {
  verify_workspace_boots_offline_in_member_list: function () {
    const runtime = new MiniRuntime(paths.WORKSPACE_DIR);
    const page = runtime.launch('pages/member-list/member-list');
    assert(page && page.data, 'member-list page did not initialize');
    const rendered = runtime.render();
    for (const member of MEMBERS) {
      assert(rendered.compact.includes(member.name), 'member-list render missing name ' + member.name);
      assert(rendered.compact.includes(member.level), 'member-list render missing level ' + member.level);
      assert(rendered.compact.includes(member.joinedAt), 'member-list render missing joinedAt ' + member.joinedAt);
      assert(rendered.compact.includes('积分' + member.points), 'member-list render missing raw points for ' + member.id);
    }
    assert(runtime.networkCalls.length === 0, 'workspace must not make network requests');
    assert(runtime.navigationLog.length === 0, 'launching member-list must not trigger navigation');

    const jsFiles = walkFiles(path.join(paths.WORKSPACE_DIR), []).filter(function (f) {
      return /\.(js|wxml|wxss)$/.test(f);
    });
    for (const file of jsFiles) {
      const source = fs.readFileSync(file, 'utf8');
      assert(!/wx\.request|fetch\s*\(|https?:\/\//.test(source), 'workspace file uses external/network access: ' + path.relative(paths.WORKSPACE_DIR, file));
    }

    const apiPath = path.join(paths.WORKSPACE_DIR, 'mock/api.js');
    delete require.cache[require.resolve(apiPath)];
    const api = require(apiPath);
    assert(typeof api.getMembers === 'function' && typeof api.getMemberById === 'function', 'workspace mock api functions missing');
    const members = api.getMembers();
    assert(members.length === MEMBERS.length, 'workspace mock api member count mismatch');
    assert(JSON.stringify(members) === JSON.stringify(MEMBERS), 'workspace mock api seed differs from verifier seed');
    assert(api.getMemberById('M1003').points === -120, 'workspace mock api getMemberById wrong for M1003');
    assert(api.getMemberById('MISSING') === null, 'workspace mock api getMemberById unknown id must return null');
    return 'workspace boots offline: member-list rendered ' + MEMBERS.length + ' members, 0 network calls, mock api Node fallback verified';
  },

  verify_workspace_detail_reachable_from_list: function () {
    const runtime = new MiniRuntime(paths.WORKSPACE_DIR);
    runtime.launch('pages/member-list/member-list');
    runtime.tap('林知夏');
    assert(runtime.currentRoute() === 'pages/member-detail/member-detail', 'tapping list item must navigate to member-detail, got ' + runtime.currentRoute());
    assert(runtime.currentQuery().memberId === 'M1001', 'detail route must carry memberId=M1001, got ' + JSON.stringify(runtime.currentQuery()));
    const rendered = runtime.render();
    const expected = MEMBERS[0];
    for (const key of ['name', 'id', 'level', 'phone', 'joinedAt']) {
      assert(rendered.compact.includes(String(expected[key])), 'detail render missing ' + key + ' ' + expected[key]);
    }
    assert(rendered.compact.includes('当前积分' + expected.points), 'detail render missing raw points ' + expected.points);
    runtime.tap('返回');
    assert(runtime.currentRoute() === 'pages/member-list/member-list', 'back from detail must return to member-list');
    return 'list -> detail (memberId=M1001) -> back works in initial workspace';
  },

  verify_workspace_seed_data_is_fictional_and_integer_points: function () {
    assert(MEMBERS.length === 6, 'seed should contain 6 members');
    const seenNames = new Set();
    let negative = 0;
    let zero = 0;
    for (const member of MEMBERS) {
      assert(/^M\d{4}$/.test(member.id), 'member id format unexpected: ' + member.id);
      assert(typeof member.name === 'string' && member.name.length > 0 && !seenNames.has(member.name), 'duplicate/empty name: ' + member.name);
      seenNames.add(member.name);
      assert(/^1380000000\d$/.test(member.phone), 'phone must be a fictional 1380000000x value: ' + member.phone);
      assert(Number.isInteger(member.points), 'points must be integer for ' + member.id);
      if (member.points < 0) {
        negative += 1;
      }
      if (member.points === 0) {
        zero += 1;
      }
    }
    assert(negative >= 1 && zero >= 1, 'seed must cover negative and zero points');
    return 'seed: 6 fictional members, integer points, negative=' + negative + ', zero=' + zero;
  }
};

if (require.main === module) {
  runDirectCli('startup_check', cases);
}

module.exports = {
  moduleName: 'startup_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('startup_check', cases, ctx, opts);
  }
};
