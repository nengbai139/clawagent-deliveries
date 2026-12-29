"""页面 ↔ 接口联调测试（对应验收标准 3/4）。"""

from __future__ import annotations

import pytest

from verifier import checks
from verifier.mock_client import MockClient, ServerProcess, materialize_candidate, REFERENCE_DIR

ALT_MEMBER_JS = r"""Page({
  data: { openid: '' },

  onInput(e) {
    this.setData({ openid: ((e && e.detail && e.detail.value) || '').trim() });
  },

  onQuery(e) {
    const openid = (((e && e.detail && e.detail.value) || this.data.openid) || '').trim();
    if (!openid) return;
    wx.navigateTo({
      url: `/pages/level/level?openid=${encodeURIComponent(openid)}`,
    });
  },
});
"""

ALT_REQUEST_JS = r"""const BASE_URL = 'http://127.0.0.1:8000';

function buildLevelPath(openid, page, size) {
  return `/level?openid=${encodeURIComponent(openid)}&page=${page}&size=${size}`;
}

function request(path, options) {
  const opts = options || {};
  const token = wx.getStorageSync('access_token') || '';
  return new Promise((resolve, reject) => {
    wx.request({
      url: BASE_URL + path,
      method: opts.method || 'GET',
      data: opts.data,
      header: Object.assign({ Authorization: `Bearer ${token}` }, opts.headers || {}),
      success(res) {
        if (res && res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data);
        } else {
          reject(new Error('HTTP ' + (res && res.statusCode)));
        }
      },
      fail(err) {
        reject(new Error((err && err.errMsg) || 'network error'));
      },
    });
  });
}

module.exports = { BASE_URL, buildLevelPath, request };
"""


def test_ui_bridge_reference_passes(reference_ctx):
    outcome = checks.run_check_5_ui_bridge(reference_ctx)
    assert outcome.passed
    assert outcome.metrics["mode"] == "node"
    assert outcome.metrics["navigate_url"] == "/pages/level/level?openid=openid-demo-002"
    assert outcome.metrics["live_status"] == 200


def test_workspace_ui_bridge_fails_check(workspace_ctx):
    with pytest.raises(checks.CheckFailed):
        checks.run_check_5_ui_bridge(workspace_ctx)


def test_alternative_correct_implementations_pass(tmp_path):
    """模板字符串 + 事件取值 + 内联请求头：另一种正确前端实现也应通过。"""
    root = materialize_candidate(REFERENCE_DIR, tmp_path / "alt-ui")
    (root / "miniprogram/pages/member/member.js").write_text(
        ALT_MEMBER_JS, encoding="utf-8"
    )
    (root / "miniprogram/utils/request.js").write_text(
        ALT_REQUEST_JS, encoding="utf-8"
    )
    db_path = tmp_path / "alt-ui.db"
    with ServerProcess(root, db_path) as server:
        ctx = checks.Context(
            candidate_root=root,
            root=root,
            db_path=db_path,
            client=MockClient(server.base_url),
        )
        outcome = checks.run_check_5_ui_bridge(ctx)
        assert outcome.passed
        assert outcome.metrics["live_status"] == 200
