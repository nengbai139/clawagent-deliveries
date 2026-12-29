const memberService = require('../../services/memberService');
const storage = require('../../utils/storage');

// v1 页面视图模型：只保留旧版会籍详情页展示的 4 个字段。
function pickLegacyView(raw) {
  return {
    member_id: raw.member_id,
    name: raw.name,
    tier: raw.tier,
    expired_at: raw.expired_at
  };
}

Page({
  data: {
    memberId: 'M1001',
    member: null,
    loading: false,
    error: null,
    upgrading: false
  },

  onLoad(options) {
    const memberId = (options && options.memberId) || 'M1001';
    this.setData({ memberId });
    return this.loadMember();
  },

  loadMember() {
    const now = Date.now();
    const cached = storage.getCache(now);
    if (cached && cached.version === 1 && cached.member && cached.member.member_id === this.data.memberId) {
      this.setData({ member: pickLegacyView(cached.member), loading: false, error: null });
      return Promise.resolve(this.data.member);
    }
    this.setData({ loading: true, error: null });
    return memberService.getMember(this.data.memberId)
      .then((member) => {
        const view = pickLegacyView(member);
        storage.setCache({ version: 1, member: view }, Date.now());
        this.setData({ member: view, loading: false });
        return view;
      })
      .catch((err) => {
        const message = err && err.code === 'MEMBER_NOT_FOUND' ? '会员不存在' : '加载失败，请稍后重试';
        this.setData({ loading: false, error: message });
        return null;
      });
  },

  handleTierUpgrade(targetTier) {
    const previous = this.data.member;
    if (!previous) {
      return Promise.resolve(null);
    }
    // 旧实现先乐观更新页面，失败时只提示错误，不恢复旧数据也不回滚缓存。
    this.setData({
      member: Object.assign({}, previous, { tier: targetTier }),
      upgrading: true,
      error: null
    });
    return memberService.upgradeTier(this.data.memberId, targetTier)
      .then((updated) => {
        const view = pickLegacyView(updated);
        storage.setCache({ version: 1, member: view }, Date.now());
        this.setData({ member: view, upgrading: false });
        return view;
      })
      .catch(() => {
        this.setData({ upgrading: false, error: '操作失败' });
        return null;
      });
  },

  onUpgradeTap(event) {
    const tier = event && event.currentTarget && event.currentTarget.dataset
      ? event.currentTarget.dataset.tier
      : null;
    return this.handleTierUpgrade(tier);
  },

  onPrivilegeTap() {
    const member = this.data.member;
    if (!member) {
      return;
    }
    wx.navigateTo({ url: '/pages/privileges/privileges?tier=' + encodeURIComponent(member.tier) });
  }
});
