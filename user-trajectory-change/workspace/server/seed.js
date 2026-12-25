// 初始 workspace 的虚构种子数据与默认采集规则。
// 所有数据均为虚构，仅用于本地任务演练，不含真实生产数据或个人信息。

export const defaultRule = Object.freeze({ truncate: 30, mask: 0 });

export const seedTrajectories = Object.freeze([
  {
    id: "traj-001",
    userId: "user-1001",
    points: "0,0 12,8 25,19 37,30 50,40 62,51 75,63 88,74 100,85",
    mask: 1,
    createdAt: "2026-11-01T08:00:00.000Z",
    rawPayload: { device: "android-14", gps: "on" },
  },
  {
    id: "traj-002",
    userId: "user-2002",
    points: "1,1 2,2 3,3 4,4 5,5 6,6 7,7 8,8 9,9 10,10 11,11 12,12",
    mask: 0,
    createdAt: "2026-11-15T09:30:00.000Z",
    rawPayload: { device: "ios-17", gps: "on" },
  },
  {
    id: "traj-003",
    userId: "user-3003",
    points: "5,5 15,15 25,25 35,35 45,45",
    mask: "legacy",
    createdAt: "2026-12-01T10:00:00.000Z",
    rawPayload: { device: "web", gps: "off" },
  },
]);
