(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('react'));
  } else {
    root.B5LegacyClient = factory(root.React);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (React) {
  'use strict';

  /**
   * 迁移前的旧页面：非受控展示列表，只读取 /api/members，
   * 只渲染旧字段（id / memberNo / name / tier / status / joinedAt），不处理迁移后新增字段。
   */
  function LegacyMemberList() {
    var state = React.useState({ loading: true, error: null, members: [] });
    var data = state[0];
    var setData = state[1];

    React.useEffect(function () {
      fetch('/api/members')
        .then(function (res) {
          if (!res.ok) throw new Error('HTTP ' + res.status);
          return res.json();
        })
        .then(function (payload) {
          setData({ loading: false, error: null, members: payload.members || [] });
        })
        .catch(function (err) {
          setData({ loading: false, error: String(err.message || err), members: [] });
        });
    }, []);

    var h = React.createElement;
    var rows = data.members.map(function (m) {
      return h(
        'tr',
        { key: m.id },
        h('td', null, m.id),
        h('td', null, m.memberNo),
        h('td', null, m.name),
        h('td', null, m.tier),
        h('td', null, m.status),
        h('td', null, m.joinedAt)
      );
    });

    return h(
      'main',
      { className: 'legacy-members' },
      h('h1', null, '会籍列表（旧实现）'),
      data.error ? h('p', { role: 'alert' }, '加载失败：' + data.error) : null,
      h('p', null, data.loading ? '加载中…' : '共 ' + data.members.length + ' 条（只读）'),
      h(
        'table',
        null,
        h(
          'thead',
          null,
          h('tr', null, ['ID', '编号', '姓名', '等级', '状态', '入会日期'].map(function (label) {
            return h('th', { key: label }, label);
          }))
        ),
        h('tbody', null, rows)
      )
    );
  }

  return { LegacyMemberList: LegacyMemberList };
});
