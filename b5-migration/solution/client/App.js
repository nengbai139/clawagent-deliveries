(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('react'));
  } else {
    root.B5SolutionClient = factory(root.React);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (React) {
  'use strict';

  var TIERS = ['bronze', 'silver', 'gold', 'platinum'];
  var STATUSES = ['active', 'paused', 'cancelled'];
  var INITIAL_FORM = {
    memberNo: '',
    name: '',
    tier: 'bronze',
    status: 'active',
    joinedAt: '2026-01-01',
    email: '',
    remark: '',
  };

  function emptyCompare() {
    return { beforeCount: 0, afterCount: 0, matchedRows: 0, ratio: 0, mismatches: [] };
  }

  function fetchJson(url, options) {
    return fetch(url, options).then(function (res) {
      return res.json().then(function (body) {
        if (!res.ok) {
          var msg = (body && (body.message || body.error)) || 'HTTP ' + res.status;
          throw new Error(msg);
        }
        return body;
      });
    });
  }

  /**
   * 迁移后的页面：
   * - 受控表单（每个 input 同时绑定 value 与 onChange）
   * - 写入迁移后结构（membership_tier / membership_status）
   * - 提交后触发 POST /api/migrations/run，并展示迁移前后对比
   */
  function SolutionMemberConsole() {
    var formState = React.useState(INITIAL_FORM);
    var form = formState[0];
    var setForm = formState[1];
    var membersState = React.useState([]);
    var members = membersState[0];
    var setMembers = membersState[1];
    var compareState = React.useState(emptyCompare());
    var compare = compareState[0];
    var setCompare = compareState[1];
    var statusState = React.useState({ loading: true, submitting: false, error: null, message: null });
    var status = statusState[0];
    var setStatus = statusState[1];

    var loadAll = React.useCallback(function () {
      return Promise.all([
        fetchJson('/api/members'),
        fetchJson('/api/members/compare'),
      ]).then(function (results) {
        setMembers(results[0].members || []);
        setCompare(results[1] || emptyCompare());
      });
    }, []);

    React.useEffect(function () {
      loadAll()
        .then(function () {
          setStatus(function (prev) {
            return { loading: false, submitting: prev.submitting, error: prev.error, message: prev.message };
          });
        })
        .catch(function (err) {
          setStatus(function (prev) {
            return { loading: false, submitting: prev.submitting, error: String(err.message || err), message: null };
          });
        });
    }, [loadAll]);

    function handleChange(event) {
      var name = event.target.name;
      var value = event.target.value;
      setForm(function (prev) {
        var next = Object.assign({}, prev);
        next[name] = value;
        return next;
      });
    }

    function handleSubmit(event) {
      event.preventDefault();
      setStatus({ loading: false, submitting: true, error: null, message: null });
      var payload = {
        memberNo: form.memberNo,
        name: form.name,
        tier: form.tier,
        status: form.status,
        joinedAt: form.joinedAt,
        email: form.email,
        remark: form.remark,
      };
      fetchJson('/api/members', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
        .then(function (created) {
          return fetchJson('/api/migrations/run', { method: 'POST' }).then(function (migration) {
            return { created: created, migration: migration };
          });
        })
        .then(function (result) {
          return loadAll().then(function () {
            var cmp = result.migration.compare || emptyCompare();
            setStatus({
              loading: false,
              submitting: false,
              error: null,
              message:
                '已创建 ' +
                result.created.member.memberNo +
                ' 并触发迁移：前后一致 ' +
                cmp.matchedRows +
                '/' +
                cmp.beforeCount +
                '（' +
                Math.round(cmp.ratio * 10000) / 100 +
                '%）',
            });
            setForm(function (prev) {
              return Object.assign({}, prev, { memberNo: '', name: '', email: '', remark: '' });
            });
          });
        })
        .catch(function (err) {
          setStatus({ loading: false, submitting: false, error: String(err.message || err), message: null });
        });
    }

    var h = React.createElement;

    function field(label, name, extra) {
      var props = Object.assign(
        {
          id: 'field-' + name,
          name: name,
          value: form[name],
          onChange: handleChange,
        },
        extra || {}
      );
      return h(
        'div',
        { className: 'field', key: name },
        h('label', { htmlFor: 'field-' + name }, label),
        h('input', props)
      );
    }

    function selectField(label, name, options) {
      return h(
        'div',
        { className: 'field', key: name },
        h('label', { htmlFor: 'field-' + name }, label),
        h(
          'select',
          { id: 'field-' + name, name: name, value: form[name], onChange: handleChange },
          options.map(function (opt) {
            return h('option', { key: opt, value: opt }, opt);
          })
        )
      );
    }

    var rows = members.map(function (m) {
      return h(
        'tr',
        { key: m.id },
        h('td', null, m.id),
        h('td', null, m.memberNo),
        h('td', null, m.name),
        h('td', null, m.tier),
        h('td', null, m.tierCode),
        h('td', null, m.status),
        h('td', null, m.statusCode),
        h('td', null, m.joinedAt),
        h('td', null, m.email === null ? '—' : m.email),
        h('td', null, m.remark === null ? '—' : m.remark)
      );
    });

    var matchedPct = Math.round((compare.ratio || 0) * 10000) / 100;

    return h(
      'main',
      { className: 'solution-members' },
      h('h1', null, '会籍管理（迁移后 · 受控表单）'),
      h(
        'section',
        { className: 'compare' },
        h('h2', null, '迁移前后对比'),
        h(
          'p',
          { 'data-testid': 'compare-summary' },
          '匹配行数 ' +
            compare.matchedRows +
            ' / ' +
            compare.beforeCount +
            '（' +
            matchedPct +
            '%），迁移后 ' +
            compare.afterCount +
            ' 条'
        )
      ),
      h(
        'form',
        { onSubmit: handleSubmit, className: 'member-form' },
        h('h2', null, '新增会籍（受控表单）'),
        field('会员编号', 'memberNo', { type: 'text', required: true }),
        field('姓名', 'name', { type: 'text', required: true }),
        selectField('等级', 'tier', TIERS),
        selectField('状态', 'status', STATUSES),
        field('入会日期', 'joinedAt', { type: 'date', required: true }),
        field('邮箱（可选）', 'email', { type: 'email' }),
        field('备注（可选）', 'remark', { type: 'text' }),
        h(
          'button',
          { type: 'submit', disabled: status.submitting },
          status.submitting ? '提交中…' : '保存并触发迁移'
        )
      ),
      status.error ? h('p', { role: 'alert', className: 'error' }, '失败：' + status.error) : null,
      status.message ? h('p', { role: 'status' }, status.message) : null,
      h(
        'p',
        null,
        status.loading ? '加载中…' : '已迁移 ' + members.length + ' 条'
      ),
      h(
        'table',
        null,
        h(
          'thead',
          null,
          h(
            'tr',
            null,
            ['ID', '编号', '姓名', '旧等级', '新等级代码', '旧状态', '新状态代码', '入会日期', '邮箱', '备注'].map(function (label) {
              return h('th', { key: label }, label);
            })
          )
        ),
        h('tbody', null, rows)
      )
    );
  }

  return { SolutionMemberConsole: SolutionMemberConsole };
});
