'use strict';

const path = require('path');
const paths = require('../lib/paths');
const { MEMBERS } = require('../lib/seed');
const { MiniRuntime } = require('../lib/mini_runtime');
const { runCases, assert } = require('../lib/check_runner');
const { runComposedCli } = require('../lib/cli');

function loadApi(appDir) {
  const apiPath = path.join(appDir, 'mock/api.js');
  delete require.cache[require.resolve(apiPath)];
  return require(apiPath);
}

const cases = {
  member_seed_data_unchanged_in_mock_api: function (ctx) {
    const api = loadApi(ctx.appDir);
    assert(typeof api.getMembers === 'function' && typeof api.getMemberById === 'function', 'mock api must keep getMembers/getMemberById');
    const members = api.getMembers();
    assert(JSON.stringify(members) === JSON.stringify(MEMBERS), 'getMembers() must return the original 6 members unchanged');
    for (const expected of MEMBERS) {
      const actual = api.getMemberById(expected.id);
      assert(actual !== null, 'getMemberById(' + expected.id + ') must not return null');
      for (const key of ['id', 'name', 'level', 'phone', 'joinedAt', 'points']) {
        assert(actual[key] === expected[key], 'existing field changed: ' + expected.id + '.' + key + ' expected ' + expected[key] + ' got ' + actual[key]);
      }
    }
    assert(api.getMemberById('MISSING') === null, 'unknown member must still return null');
    members[0].name = '被篡改';
    members.pop();
    assert(JSON.stringify(api.getMembers()) === JSON.stringify(MEMBERS), 'getMembers() must return fresh copies');
    return 'mock api seed unchanged: 6 members, all 6 fields identical, unknown->null, copy isolation';
  },

  member_list_page_renders_all_original_fields: function (ctx) {
    const runtime = new MiniRuntime(ctx.appDir);
    runtime.launch('pages/member-list/member-list');
    const rendered = runtime.render();
    assert(rendered.compact.includes('会员列表'), 'member-list title missing');
    assert(rendered.compact.includes('共' + MEMBERS.length + '位会员'), 'member-list count text changed');
    for (const member of MEMBERS) {
      assert(rendered.compact.includes(member.name), 'list missing member name ' + member.name);
      assert(rendered.compact.includes(member.level), 'list missing level ' + member.level + ' for ' + member.id);
      assert(rendered.compact.includes(member.joinedAt), 'list missing joinedAt ' + member.joinedAt + ' for ' + member.id);
      assert(rendered.compact.includes('积分' + member.points), 'list missing raw points ' + member.points + ' for ' + member.id);
    }
    assert(rendered.taps.length === MEMBERS.length, 'list must expose exactly ' + MEMBERS.length + ' tappable member items, got ' + rendered.taps.length);
    assert(runtime.networkCalls.length === 0, 'member-list must not call wx.request');
    return 'member-list renders 6 members x (name/level/joinedAt/raw points) + count + ' + rendered.taps.length + ' tap items';
  },

  member_detail_renders_all_original_fields: function (ctx) {
    let fieldsChecked = 0;
    for (const member of MEMBERS) {
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/member-detail/member-detail', { memberId: member.id });
      const rendered = runtime.render();
      for (const key of ['name', 'id', 'level', 'phone', 'joinedAt']) {
        assert(rendered.compact.includes(String(member[key])), 'detail missing ' + key + '=' + member[key] + ' for ' + member.id);
        fieldsChecked += 1;
      }
      assert(rendered.compact.includes('当前积分' + member.points), 'detail missing raw points ' + member.points + ' for ' + member.id);
      fieldsChecked += 1;
      assert(rendered.taps.some(function (tap) { return tap.compact.includes('返回'); }), 'detail missing back action for ' + member.id);
      assert(!/NaN|undefined|\[object Object\]/.test(rendered.text), 'detail rendered invalid text for ' + member.id);
    }
    return 'member-detail renders all original fields for 6 members (' + fieldsChecked + ' field assertions) + back action';
  },

  member_list_tap_navigation_contract_preserved: function (ctx) {
    for (const member of MEMBERS) {
      const runtime = new MiniRuntime(ctx.appDir);
      runtime.launch('pages/member-list/member-list');
      runtime.tap(member.name);
      assert(runtime.currentRoute() === 'pages/member-detail/member-detail', 'tapping ' + member.name + ' must go to member-detail, got ' + runtime.currentRoute());
      assert(runtime.currentQuery().memberId === member.id, 'tapping ' + member.name + ' must pass memberId=' + member.id + ', got ' + JSON.stringify(runtime.currentQuery()));
      const rendered = runtime.render();
      assert(rendered.compact.includes(member.name) && rendered.compact.includes(member.phone), 'detail after tap must render ' + member.name);
    }
    return 'list -> detail navigation passes memberId for all 6 members';
  }
};

if (require.main === module) {
  runComposedCli('regression_check', cases);
}

module.exports = {
  moduleName: 'regression_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('regression_check', cases, ctx, opts);
  }
};
