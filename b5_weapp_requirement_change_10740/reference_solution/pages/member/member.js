const memberService = require('../../services/memberService');
const storage = require('../../utils/storage');

const CACHE_VERSION = 2;

// 需求变更 B5：新增 platinum 等级，并为全部等级提供展示用标签与权益清单。
const TIER_META = {
  basic: { tier_label: '普通会员', privileges: ['积分兑换'] },
  silver: { tier_label: '银卡会员', privileges: ['积分兑换', '生日礼遇'] },
  gold: { tier_label: '金卡会员', privileges: ['积分兑换', '生日礼遇', '专属客服'] },
  platinum: { tier_label: '铂金会员', privileges: ['积分兑换', '生日礼遇', '专属客服', '机场贵宾厅'] }
};

function hasKnownTier(tier) {
  return typeof tier === 'string' && Object.prototype.hasOwnProperty.call(TIER_META, tier);
}

function cloneMember(member) {
  return Object.assign({}, member, {
    privileges: Array.isArray(member.privileges) ? member.privileges.slice() : []
  });
}

// 统一视图模型：补齐 tier_label / privileges，旧数据缺少 renewal_count 时回填 0。
function buildMemberView(raw) {
  if (!raw || typeof raw !== 'object') {
    return null;
  }
  if (typeof raw.member_id !== 'string' || raw.member_id.length === 0) {
    return null;
  }
  if (typeof raw.name !== 'string') {
    return null;
  }
  if (!hasKnownTier(raw.tier)) {
    return null;
  }
  const meta = TIER_META[raw.tier];
  const rawCount = raw.renewal_count;
  const renewalCount = typeof rawCount === 'number' && isFinite(rawCount) && rawCount >= 0
    ? Math.floor(rawCount)
    : 0;
  return {
    member_id: raw.member_id,
    name: raw.name,
    tier: raw.tier,
    tier_label: typeof raw.tier_label === 'string' && raw.tier_label ? raw.tier_label : meta.tier_label,
    privileges: Array.isArray(raw.privileges) ? raw.privileges.slice() : meta.privileges.slice(),
    expired_at: raw.expired_at,
    renewal_count: renewalCount
  };
}

function writeCache(view, now) {
  return storage.setCache({ version: CACHE_VERSION, data: cloneMember(view) }, now);
}

function extractCachedMember(cached) {
  if (!cached) {
    return null;
  }
  if (cached.version === CACHE_VERSION && cached.data) {
    return cached.data;
  }
  if (cached.member) {
    return cached.member; // v1 旧缓存迁移入口
  }
  return null;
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
    if (cached) {
      const raw = extractCachedMember(cached);
      const cachedView = buildMemberView(raw);
      if (cachedView && cachedView.member_id === this.data.memberId) {
        if (cached.version !== CACHE_VERSION || !cached.data) {
          writeCache(cachedView, now);
        }
        this.setData({ member: cachedView, loading: false, error: null });
        return Promise.resolve(cachedView);
      }
    }
    this.setData({ loading: true, error: null });
    return memberService.getMember(this.data.memberId)
      .then((member) => {
        const view = buildMemberView(member);
        if (!view) {
          this.setData({ loading: false, error: '加载失败，请稍后重试' });
          return null;
        }
        writeCache(view, Date.now());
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
    const current = this.data.member;
    if (!current) {
      return Promise.resolve(null);
    }
    if (!hasKnownTier(targetTier)) {
      this.setData({ error: '不支持的会员等级' });
      return Promise.resolve(null);
    }
    const previous = cloneMember(current);
    const optimistic = buildMemberView(Object.assign({}, current, {
      tier: targetTier,
      tier_label: TIER_META[targetTier].tier_label,
      privileges: TIER_META[targetTier].privileges
    }));
    this.setData({ member: optimistic, upgrading: true, error: null });
    return memberService.upgradeTier(this.data.memberId, targetTier)
      .then((updated) => {
        const promoted = buildMemberView(updated);
        if (!promoted) {
          throw new Error('invalid member payload');
        }
        writeCache(promoted, Date.now());
        this.setData({ member: promoted, upgrading: false, error: null });
        return promoted;
      })
      .catch(() => {
        this.setData({ member: previous, upgrading: false, error: '升级失败，请稍后重试' });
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
