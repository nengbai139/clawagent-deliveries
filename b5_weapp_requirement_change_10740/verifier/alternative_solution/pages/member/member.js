// 同构替代正确实现：用 async/await + switch 映射，验证 verifier 不依赖单一写法。
const memberService = require('../../services/memberService');
const storage = require('../../utils/storage');

const KNOWN_TIERS = ['basic', 'silver', 'gold', 'platinum'];

function tierLabel(tier) {
  switch (tier) {
    case 'basic':
      return '普通会员';
    case 'silver':
      return '银卡会员';
    case 'gold':
      return '金卡会员';
    case 'platinum':
      return '铂金会员';
    default:
      return '';
  }
}

function tierPrivileges(tier) {
  switch (tier) {
    case 'basic':
      return ['积分兑换'];
    case 'silver':
      return ['积分兑换', '生日礼遇'];
    case 'gold':
      return ['积分兑换', '生日礼遇', '专属客服'];
    case 'platinum':
      return ['积分兑换', '生日礼遇', '专属客服', '机场贵宾厅'];
    default:
      return [];
  }
}

function normalizeMember(raw) {
  if (!raw || typeof raw !== 'object') {
    return null;
  }
  if (typeof raw.member_id !== 'string' || raw.member_id.length === 0) {
    return null;
  }
  if (typeof raw.name !== 'string') {
    return null;
  }
  if (KNOWN_TIERS.indexOf(raw.tier) === -1) {
    return null;
  }
  let renewalCount = 0;
  if (typeof raw.renewal_count === 'number' && Number.isFinite(raw.renewal_count) && raw.renewal_count >= 0) {
    renewalCount = Math.floor(raw.renewal_count);
  }
  const privileges = Array.isArray(raw.privileges) && raw.privileges.length > 0
    ? raw.privileges.map((item) => String(item))
    : tierPrivileges(raw.tier);
  return {
    member_id: raw.member_id,
    name: raw.name,
    tier: raw.tier,
    tier_label: typeof raw.tier_label === 'string' && raw.tier_label.length > 0 ? raw.tier_label : tierLabel(raw.tier),
    privileges,
    expired_at: raw.expired_at,
    renewal_count: renewalCount
  };
}

function saveV2(member, now) {
  return storage.setCache({
    version: 2,
    data: {
      member_id: member.member_id,
      name: member.name,
      tier: member.tier,
      tier_label: member.tier_label,
      privileges: member.privileges.slice(),
      expired_at: member.expired_at,
      renewal_count: member.renewal_count
    }
  }, now);
}

Page({
  data: {
    memberId: 'M1001',
    member: null,
    loading: false,
    error: null,
    upgrading: false
  },

  async onLoad(options) {
    const memberId = (options && options.memberId) || 'M1001';
    this.setData({ memberId });
    await this.loadMember();
  },

  async loadMember() {
    const now = Date.now();
    const cache = storage.getCache(now);
    if (cache) {
      let candidate = null;
      if (cache.version === 2 && cache.data) {
        candidate = normalizeMember(cache.data);
      } else if (cache.member) {
        candidate = normalizeMember(cache.member);
      }
      if (candidate && candidate.member_id === this.data.memberId) {
        if (!(cache.version === 2 && cache.data)) {
          saveV2(candidate, now);
        }
        this.setData({ member: candidate, loading: false, error: null });
        return candidate;
      }
    }
    this.setData({ loading: true, error: null });
    try {
      const raw = await memberService.getMember(this.data.memberId);
      const member = normalizeMember(raw);
      if (!member) {
        this.setData({ loading: false, error: '加载失败，请稍后重试' });
        return null;
      }
      saveV2(member, Date.now());
      this.setData({ member, loading: false });
      return member;
    } catch (err) {
      const message = err && err.code === 'MEMBER_NOT_FOUND' ? '会员不存在' : '加载失败，请稍后重试';
      this.setData({ loading: false, error: message });
      return null;
    }
  },

  async handleTierUpgrade(targetTier) {
    const current = this.data.member;
    if (!current) {
      return null;
    }
    if (KNOWN_TIERS.indexOf(targetTier) === -1) {
      this.setData({ error: '不支持的会员等级' });
      return null;
    }
    const rollback = Object.assign({}, current, {
      privileges: current.privileges.slice()
    });
    const optimistic = normalizeMember(Object.assign({}, current, {
      tier: targetTier,
      tier_label: tierLabel(targetTier),
      privileges: tierPrivileges(targetTier)
    }));
    this.setData({ member: optimistic, upgrading: true, error: null });
    try {
      const updated = await memberService.upgradeTier(this.data.memberId, targetTier);
      const view = normalizeMember(updated);
      if (!view) {
        throw new Error('invalid member payload');
      }
      saveV2(view, Date.now());
      this.setData({ member: view, upgrading: false, error: null });
      return view;
    } catch (err) {
      this.setData({ member: rollback, upgrading: false, error: '升级失败，请稍后重试' });
      return null;
    }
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
