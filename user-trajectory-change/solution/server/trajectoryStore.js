import { defaultRule, seedTrajectories } from "./seed.js";

const TRAJECTORY_ID_PATTERN = /^traj-\d{3}$/;
const TRUNCATE_MIN = 0;
const TRUNCATE_MAX = 200;

export function maskUserId(value) {
  if (typeof value !== "string") return value;
  if (value.length <= 4) return "*".repeat(value.length);
  return `${value.slice(0, 2)}${"*".repeat(value.length - 4)}${value.slice(-2)}`;
}

// 参考解：规则只存在于内存中的 rule 对象，记录本身永不改写。
export class TrajectoryStore {
  constructor(records = seedTrajectories, rule = defaultRule) {
    this.records = new Map(
      records.map((record) => [record.id, structuredClone(record)]),
    );
    this.rule = { ...rule };
  }

  isValidId(id) {
    return typeof id === "string" && TRAJECTORY_ID_PATTERN.test(id);
  }

  getRule() {
    return { ...this.rule };
  }

  // 先校验全部字段，再一次性写入；任何字段非法都不改动现有规则。
  updateRule(patch) {
    if (!patch || typeof patch !== "object" || Array.isArray(patch)) {
      return { ok: false, error: "invalid_request" };
    }

    const hasTruncate = Object.prototype.hasOwnProperty.call(patch, "truncate");
    const hasMask = Object.prototype.hasOwnProperty.call(patch, "mask");
    if (!hasTruncate && !hasMask) {
      return { ok: false, error: "invalid_request" };
    }

    if (hasTruncate) {
      const { truncate } = patch;
      if (
        !Number.isInteger(truncate) ||
        truncate < TRUNCATE_MIN ||
        truncate > TRUNCATE_MAX
      ) {
        return { ok: false, error: "invalid_truncate" };
      }
    }

    if (hasMask) {
      const { mask } = patch;
      if (mask !== 0 && mask !== 1) {
        return { ok: false, error: "invalid_mask" };
      }
    }

    if (hasTruncate) this.rule.truncate = patch.truncate;
    if (hasMask) this.rule.mask = patch.mask;
    return { ok: true, rule: this.getRule() };
  }

  getById(id) {
    if (!this.isValidId(id)) {
      return { status: 400, error: "invalid_id" };
    }
    const record = this.records.get(id);
    if (!record) {
      return { status: 404, error: "not_found" };
    }
    return { status: 200, body: this.present(record) };
  }

  // 对外呈现：按当前规则截断 points、按 mask 规则掩码 userId，隐藏内部字段。
  present(record) {
    const shouldMask = this.rule.mask === 1 && record.mask === 1;
    return {
      id: record.id,
      userId: shouldMask ? maskUserId(record.userId) : record.userId,
      points: record.points.slice(0, this.rule.truncate),
      // record.mask 原值保留（含非 0/1 的历史值），不做改写也不抛错。
      mask: record.mask,
      createdAt: record.createdAt,
    };
  }
}
