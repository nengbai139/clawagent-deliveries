import { defaultRule, seedTrajectories } from "./seed.js";

// 初始实现：仅提供基础的读写能力。
// 尚未实现需求变更里的“按 truncate 截断”“按 mask 掩码”“隐藏 rawPayload”。
export class TrajectoryStore {
  constructor(records = seedTrajectories, rule = defaultRule) {
    this.records = new Map(
      records.map((record) => [record.id, structuredClone(record)]),
    );
    this.rule = { ...rule };
  }

  getRule() {
    return { ...this.rule };
  }

  // 初始实现只认识 truncate，且不做参数校验、不认识 mask。
  updateRule(patch) {
    if (patch && Object.prototype.hasOwnProperty.call(patch, "truncate")) {
      this.rule.truncate = patch.truncate;
    }
    return { ...this.rule };
  }

  // 初始实现直接把记录整体返回（因此会泄露 rawPayload，也没有截断与掩码）。
  getById(id) {
    const record = this.records.get(id);
    return record ? structuredClone(record) : null;
  }
}
