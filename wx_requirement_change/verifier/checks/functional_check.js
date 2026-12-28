'use strict';

const fs = require('fs');
const path = require('path');
const paths = require('../lib/paths');
const { MEMBERS } = require('../lib/seed');
const { MiniRuntime } = require('../lib/mini_runtime');
const { expectedFormattedPoints } = require('../lib/expected');
const { runCases, assert } = require('../lib/check_runner');
const { runComposedCli } = require('../lib/cli');

function loadApi(appDir) {
  const apiPath = path.join(appDir, 'mock/api.js');
  delete require.cache[require.resolve(apiPath)];
  return require(apiPath);
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function tokenPattern(token) {
  return new RegExp('(?:^|[^0-9,+-])' + escapeRegExp(token) + '(?:$|[^0-9])');
}

function nodeShowsValue(node, expected) {
  const pattern = tokenPattern(expected);
  return node.lines.some(function (line) {
    return pattern.test(line.replace(/\s+/g, ''));
  });
}

function lineShowsCurrentPoints(line, expected) {
  const norm = line.replace(/\s+/g, '');
  const idx = norm.indexOf('当前积分');
  if (idx === -1) {
    return false;
  }
  const rest = norm.slice(idx + '当前积分'.length).replace(/^[:：]/, '');
  return rest === expected;
}

function assertCurrentPoints(rendered, expected) {
  const lines = rendered.lines;
  const labelIdx = lines.findIndex(function (line) { return line.includes('当前积分'); });
  assert(labelIdx !== -1, 'page did not render the 当前积分 label');
  let ok = lineShowsCurrentPoints(lines[labelIdx], expected);
  if (!ok) {
    const next = (lines[labelIdx + 1] || '').replace(/\s+/g, '');
    ok = next === expected;
  }
  assert(ok, 'expected formatted current points "' + expected + '" immediately after 当前积分, got ' + JSON.stringify(lines.slice(Math.max(0, labelIdx), labelIdx + 3)));
}

const cases = {
  points_api_exposes_valid_detail_records: function (ctx) {
    const api = loadApi(ctx.appDir);
    assert(typeof api.getMembers === 'function', 'mock/api.js must keep getMembers');
    assert(typeof api.getMemberById === 'function', 'mock/api.js must keep getMemberById');
    assert(typeof api.getPointRecords === 'function', 'mock/api.js must export getPointRecords(memberId)');
    let checkedRecords = 0;
    for (const member of MEMBERS) {
      const records = api.getPointRecords(member.id);
      assert(Array.isArray(records), 'getPointRecords(' + member.id + ') must return an array');
      assert(records.length > 0, 'getPointRecords(' + member.id + ') must not be empty');
      const snapshot = JSON.stringify(records);
      const seenIds = new Set();
      let sum = 0;
      for (let i = 0; i < records.length; i++) {
        const record = records[i];
        assert(record && typeof record === 'object', 'record must be object for ' + member.id);
        assert(typeof record.id === 'string' && record.id.length > 0, 'record.id missing for ' + member.id);
        assert(!seenIds.has(record.id), 'duplicate record id ' + record.id + ' for ' + member.id);
        seenIds.add(record.id);
        assert(typeof record.time === 'string' && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(record.time), 'record.time format invalid: ' + record.time);
        assert(typeof record.type === 'string' && record.type.length > 0, 'record.type missing for ' + member.id);
        assert(typeof record.remark === 'string' && record.remark.length > 0, 'record.remark missing for ' + member.id);
        assert(Number.isInteger(record.delta), 'record.delta must be integer for ' + member.id);
        assert(Number.isInteger(record.balance), 'record.balance must be integer for ' + member.id);
        if (i > 0) {
          assert(records[i - 1].time >= record.time, 'records must be ordered by time desc for ' + member.id);
        }
        sum += record.delta;
      }
      assert(sum === member.points, 'sum(delta)=' + sum + ' must equal member.points=' + member.points + ' for ' + member.id);
      assert(records[0].balance === member.points, 'latest record balance=' + records[0].balance + ' must equal member.points=' + member.points + ' for ' + member.id);
      for (let i = 0; i < records.length - 1; i++) {
        assert(records[i].balance - records[i].delta === records[i + 1].balance, 'balance chain broken at record ' + i + ' for ' + member.id);
      }
      // 返回副本：调用方修改结果不得污染下一次查询
      records[0].delta = 999999;
      records.pop();
      assert(JSON.stringify(api.getPointRecords(member.id)) === snapshot, 'getPointRecords must return fresh copies for ' + member.id);
      checkedRecords += JSON.parse(snapshot).length;
    }
    for (const unknown of ['MISSING', '', null, undefined]) {
      const result = api.getPointRecords(unknown);
      assert(Array.isArray(result) && result.length === 0, 'getPointRecords(' + String(unknown) + ') must return []');
    }
    return 'validated ' + checkedRecords + ' records across ' + MEMBERS.length + ' members (integer delta/balance, time desc, sum/latest balance linkage, copy isolation, unknown=[])';
  },

  points_route_registered_and_original_routes_kept: function (ctx) {
    const appJson = JSON.parse(fs.readFileSync(path.join(ctx.appDir, 'app.json'), 'utf8'));
    assert(Array.isArray(appJson.pages), 'app.json pages must be array');
    assert(appJson.pages[0] === 'pages/member-list/member-list', 'member-list must stay the first (home) page');
    for (const route of ['pages/member-list/member-list', 'pages/member-detail/member-detail', 'pages/points-detail/points-detail']) {
      assert(appJson.pages.includes(route), 'app.json pages missing ' + route);
    }
    for (const ext of ['.js', '.json', '.wxml', '.wxss']) {
      const file = path.join(ctx.appDir, 'pages/points-detail/points-detail' + ext);
      assert(fs.existsSync(file), 'missing points-detail file: points-detail' + ext);
    }
    return 'pages/points-detail/points-detail registered; original two routes preserved; 4 page files present';
  },

  points_page_renders_formatted_current_points: function (ctx) {
    for (const member of MEMBERS) {
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/points-detail/points-detail', { memberId: member.id });
      const rendered = runtime.render();
      const expected = expectedFormattedPoints(member.points);
      assertCurrentPoints(rendered, expected);
      assert(rendered.compact.includes(member.name), 'points page must show member name ' + member.name + ' for ' + member.id);
      assert(!/NaN|undefined|\[object Object\]/.test(rendered.text), 'rendered text has NaN/undefined/[object Object] for ' + member.id);
      assert(runtime.networkCalls.length === 0, 'points page must not call wx.request');
    }
    return 'rendered 当前积分 + formatted value for all ' + MEMBERS.length + ' members (positive +1,280 / zero 0 / negative -120 / thousands separator)';
  },

  points_page_renders_records_linked_to_member_data: function (ctx) {
    const api = loadApi(ctx.appDir);
    const sampleIds = ['M1001', 'M1003', 'M1002', 'M1006'];
    let recordCount = 0;
    for (const id of sampleIds) {
      const member = api.getMemberById(id);
      const records = api.getPointRecords(id);
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/points-detail/points-detail', { memberId: id });
      const rendered = runtime.render();
      assert(!/NaN|undefined|\[object Object\]/.test(rendered.text), 'rendered text has NaN/undefined for ' + id);
      let lastNodeIndex = -1;
      for (const record of records) {
        const timeKey = record.time.replace(/\s+/g, '');
        const remarkKey = record.remark.replace(/\s+/g, '');
        const typeKey = record.type.replace(/\s+/g, '');
        const candidates = rendered.nodes.filter(function (node) {
          return node.compact.includes(timeKey) && node.compact.includes(remarkKey);
        });
        assert(candidates.length > 0, 'record ' + record.id + ' (' + id + ') time/remark not rendered together');
        candidates.sort(function (a, b) { return a.compact.length - b.compact.length; });
        const scope = candidates[0];
        assert(scope.compact.includes(typeKey), 'record ' + record.id + ' type not rendered in its row');
        const deltaExpected = expectedFormattedPoints(record.delta);
        const balanceExpected = expectedFormattedPoints(record.balance);
        assert(nodeShowsValue(scope, deltaExpected), 'record ' + record.id + ' formatted delta ' + deltaExpected + ' not rendered');
        assert(nodeShowsValue(scope, balanceExpected), 'record ' + record.id + ' formatted balance ' + balanceExpected + ' not rendered');
        const nodeIndex = rendered.nodes.indexOf(scope);
        assert(nodeIndex > lastNodeIndex, 'records must render in time-desc order for ' + id);
        lastNodeIndex = nodeIndex;
        recordCount += 1;
      }
      assert(rendered.compact.includes(member.name), 'member name missing on detail page for ' + id);
    }
    return 'rendered ' + recordCount + ' records across ' + sampleIds.length + ' members (time/type/remark + formatted delta/balance in time-desc DOM order)';
  },

  points_page_handles_unknown_or_missing_member_id: function (ctx) {
    const scenarios = [
      { label: 'unknown id', query: { memberId: 'NOPE' } },
      { label: 'missing memberId', query: {} },
      { label: 'empty memberId', query: { memberId: '' } }
    ];
    for (const scenario of scenarios) {
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/points-detail/points-detail', scenario.query);
      const rendered = runtime.render();
      assert(rendered.lines.some(function (line) { return line.includes('未找到该会员'); }), scenario.label + ' must render 未找到该会员 empty state');
      assert(!rendered.compact.includes('当前积分'), scenario.label + ' must not render points summary');
      for (const member of MEMBERS) {
        assert(!rendered.compact.includes(member.name), scenario.label + ' must not leak member data: ' + member.name);
      }
      assert(!/NaN|undefined|\[object Object\]/.test(rendered.text), scenario.label + ' rendered invalid text');
      assert(runtime.networkCalls.length === 0, scenario.label + ' must not call wx.request');
    }
    return 'unknown/missing/empty memberId -> 未找到该会员 empty state, no leak, no NaN/undefined, no throw (3 scenarios)';
  }
};

if (require.main === module) {
  runComposedCli('functional_check', cases);
}

module.exports = {
  moduleName: 'functional_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('functional_check', cases, ctx, opts);
  }
};
