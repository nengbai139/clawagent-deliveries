// 虚构种子数据：不包含任何真实生产数据、有效凭证或个人隐私。
const TIERS = {
  basic: {
    tier_label: '普通会员',
    privileges: ['积分兑换']
  },
  silver: {
    tier_label: '银卡会员',
    privileges: ['积分兑换', '生日礼遇']
  },
  gold: {
    tier_label: '金卡会员',
    privileges: ['积分兑换', '生日礼遇', '专属客服']
  },
  platinum: {
    tier_label: '铂金会员',
    privileges: ['积分兑换', '生日礼遇', '专属客服', '机场贵宾厅']
  }
};

const MEMBERS = {
  M1001: {
    member_id: 'M1001',
    name: '林晓（虚构）',
    tier: 'gold',
    expired_at: 4102444800000,
    renewal_count: 2
  },
  M1002: {
    member_id: 'M1002',
    name: '周远（虚构）',
    tier: 'basic',
    expired_at: 4102444800000,
    renewal_count: 0
  },
  // 旧数据缺失示例：没有 renewal_count 字段，页面/服务需要按 0 回填。
  M1003: {
    member_id: 'M1003',
    name: '陈墨（虚构）',
    tier: 'silver',
    expired_at: 4102444800000
  }
};

module.exports = {
  TIERS,
  TIER_ENUM: Object.keys(TIERS),
  MEMBERS,
  DEFAULT_MEMBER_ID: 'M1001'
};
