'use strict';

const fs = require('fs');
const path = require('path');
const paths = require('../lib/paths');
const { MEMBERS } = require('../lib/seed');
const { MiniRuntime } = require('../lib/mini_runtime');
const { expectedFormattedPoints } = require('../lib/expected');
const config = require('../lib/config');
const { runCases, assert } = require('../lib/check_runner');
const { runComposedCli } = require('../lib/cli');

function currentPointsMatches(rendered, expected) {
  const lines = rendered.lines;
  const labelIdx = lines.findIndex(function (line) { return line.includes('当前积分'); });
  if (labelIdx === -1) {
    return false;
  }
  const norm = lines[labelIdx].replace(/\s+/g, '');
  const idx = norm.indexOf('当前积分');
  const rest = norm.slice(idx + '当前积分'.length).replace(/^[:：]/, '');
  if (rest === expected) {
    return true;
  }
  const next = (lines[labelIdx + 1] || '').replace(/\s+/g, '');
  return next === expected;
}

function nowMs() {
  return Number(process.hrtime.bigint()) / 1e6;
}

function percentile(sorted, p) {
  const idx = Math.max(0, Math.ceil(p * sorted.length) - 1);
  return sorted[Math.min(sorted.length - 1, idx)];
}

function median(sorted) {
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) {
    return sorted[mid];
  }
  return (sorted[mid - 1] + sorted[mid]) / 2;
}

function roundMs(value) {
  return Math.round(value * 1000) / 1000;
}

const cases = {
  verify_list_detail_points_back_flow: function (ctx) {
    const flows = [];
    for (const member of [MEMBERS[2], MEMBERS[0]]) {
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/member-list/member-list');
      runtime.tap(member.name);
      assert(runtime.currentRoute() === 'pages/member-detail/member-detail', 'step1 list->detail failed for ' + member.id);
      assert(runtime.currentQuery().memberId === member.id, 'step1 memberId mismatch for ' + member.id);
      const detailRendered = runtime.render();
      assert(detailRendered.compact.includes(member.name), 'detail render missing ' + member.name);
      assert(detailRendered.compact.includes(member.phone), 'detail render missing phone for ' + member.id);

      runtime.tap('积分明细');
      assert(runtime.currentRoute() === 'pages/points-detail/points-detail', 'step2 detail->points failed for ' + member.id);
      assert(runtime.currentQuery().memberId === member.id, 'step2 memberId mismatch for ' + member.id);
      const pointsRendered = runtime.render();
      const expected = expectedFormattedPoints(member.points);
      assert(currentPointsMatches(pointsRendered, expected), 'points page must show 当前积分 ' + expected + ' for ' + member.id);
      assert(pointsRendered.compact.includes(member.name), 'points page must show member name ' + member.name);
      assert(!/NaN|undefined|\[object Object\]/.test(pointsRendered.text), 'points page invalid text for ' + member.id);

      runtime.tap('返回');
      assert(runtime.currentRoute() === 'pages/member-detail/member-detail', 'step3 points->back must return to detail for ' + member.id);
      assert(runtime.currentQuery().memberId === member.id, 'step3 back must keep detail memberId for ' + member.id);
      const backDetail = runtime.render();
      assert(backDetail.compact.includes(member.name) && backDetail.compact.includes(member.phone), 'detail after back lost data for ' + member.id);

      runtime.tap('返回');
      assert(runtime.currentRoute() === 'pages/member-list/member-list', 'step4 detail->back must return to list for ' + member.id);
      assert(runtime.render().compact.includes('林知夏'), 'member-list after back must re-render members');
      assert(runtime.networkCalls.length === 0, 'flow must not call wx.request for ' + member.id);
      const hasNavigate = runtime.navigationLog.some(function (item) { return item.type === 'navigateTo'; });
      const hasBack = runtime.navigationLog.some(function (item) { return item.type === 'navigateBack'; });
      assert(hasNavigate && hasBack, 'navigation log must contain navigateTo + navigateBack for ' + member.id);
      flows.push(member.id);
    }
    return 'full interaction flow list->detail->points->detail->list passed for ' + flows.join(',');
  },

  verify_detail_entry_passes_member_id_for_every_member: function (ctx) {
    let entryChecks = 0;
    for (const member of MEMBERS) {
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/member-detail/member-detail', { memberId: member.id });
      const before = runtime.render();
      assert(before.taps.some(function (tap) { return tap.compact.includes('积分明细'); }), 'detail page must expose a tappable entry whose text contains 积分明细 for ' + member.id);
      runtime.tap('积分明细');
      assert(runtime.currentRoute() === 'pages/points-detail/points-detail', 'entry must navigate to points-detail for ' + member.id);
      assert(runtime.currentQuery().memberId === member.id, 'entry must pass memberId=' + member.id + ', got ' + JSON.stringify(runtime.currentQuery()));
      const rendered = runtime.render();
      const expected = expectedFormattedPoints(member.points);
      assert(currentPointsMatches(rendered, expected), 'points page for ' + member.id + ' must show ' + expected);
      assert(rendered.compact.includes(member.name), 'points page for ' + member.id + ' must show member name');
      const nav = runtime.navigationLog[runtime.navigationLog.length - 1];
      assert(nav && nav.type === 'navigateTo' && nav.route === 'pages/points-detail/points-detail', 'navigationLog must record navigateTo points-detail');
      assert(nav.query.memberId === member.id, 'navigationLog query must carry memberId');
      entryChecks += 1;
    }
    return 'detail entry -> points-detail carries correct memberId and renders linked data for all ' + entryChecks + ' members';
  },

  verify_unknown_member_pages_do_not_crash: function (ctx) {
    for (const query of [{ memberId: 'NOPE' }, {}, { memberId: '' }]) {
      const detailRuntime = new MiniRuntime(ctx.appDir);
      detailRuntime.launch('pages/member-detail/member-detail', query);
      const detailRendered = detailRuntime.render();
      assert(detailRendered.lines.some(function (line) { return line.includes('未找到该会员'); }), 'unknown detail must render 未找到该会员');
      assert(!/NaN|undefined|\[object Object\]/.test(detailRendered.text), 'unknown detail rendered invalid text');

      const pointsRuntime = new MiniRuntime(ctx.appDir);
      pointsRuntime.launch('pages/points-detail/points-detail', query);
      const pointsRendered = pointsRuntime.render();
      assert(pointsRendered.lines.some(function (line) { return line.includes('未找到该会员'); }), 'unknown points page must render 未找到该会员');
      assert(!/NaN|undefined|\[object Object\]/.test(pointsRendered.text), 'unknown points page rendered invalid text');
      assert(pointsRuntime.networkCalls.length === 0, 'unknown points page must not call wx.request');
    }
    return 'unknown/missing/empty memberId handled without exceptions on detail and points pages (3 scenarios)';
  },

  verify_render_performance_p95_within_contract: function (ctx) {
    // 预热
    const warm = new MiniRuntime(ctx.appDir);
    warm.launch('pages/member-list/member-list');
    warm.render();

    const listTimes = [];
    const switchTimes = [];
    const rounds = config.perfRounds;
    for (let i = 0; i < rounds; i++) {
      const listStart = nowMs();
      const listRuntime = new MiniRuntime(ctx.appDir);
      listRuntime.launch('pages/member-list/member-list');
      listRuntime.render();
      listTimes.push(nowMs() - listStart);

      const switchRuntime = new MiniRuntime(ctx.appDir);
      switchRuntime.launch('pages/member-detail/member-detail', { memberId: 'M1003' });
      switchRuntime.render();
      const switchStart = nowMs();
      switchRuntime.tap('积分明细');
      switchRuntime.render();
      switchTimes.push(nowMs() - switchStart);
    }
    listTimes.sort(function (a, b) { return a - b; });
    switchTimes.sort(function (a, b) { return a - b; });
    const listP95 = percentile(listTimes, 0.95);
    const listMedian = median(listTimes);
    const switchP95 = percentile(switchTimes, 0.95);
    const switchMedian = median(switchTimes);
    const listLimit = config.perfListP95Ms;
    const switchLimit = config.perfSwitchP95Ms;
    assert(listP95 <= listLimit, 'list render P95 ' + roundMs(listP95) + 'ms exceeds ' + listLimit + 'ms');
    assert(switchP95 <= switchLimit, 'page switch P95 ' + roundMs(switchP95) + 'ms exceeds ' + switchLimit + 'ms');
    return 'rounds=' + rounds
      + ', list_p95=' + roundMs(listP95) + 'ms (median=' + roundMs(listMedian) + 'ms, limit<=' + listLimit + 'ms)'
      + ', switch_p95=' + roundMs(switchP95) + 'ms (median=' + roundMs(switchMedian) + 'ms, limit<=' + switchLimit + 'ms)';
  }
};

if (require.main === module) {
  runComposedCli('behavior_check', cases);
}

module.exports = {
  moduleName: 'behavior_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('behavior_check', cases, ctx, opts);
  }
};
