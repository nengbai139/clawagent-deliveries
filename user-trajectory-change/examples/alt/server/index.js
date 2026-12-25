// 另一份独立正确实现：结构与 solution 不同（纯函数 + 数组查找 + Router），
// 用来验证 verifier 只检查接口行为，没有耦合 private 实现细节。
import express from "express";
import { pathToFileURL } from "node:url";

const DATA = [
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
];

let currentRule = { truncate: 30, mask: 0 };

const isValidTruncate = (value) =>
  Number.isInteger(value) && value >= 0 && value <= 200;
const isValidMask = (value) => value === 0 || value === 1;

function maskedId(userId) {
  const chars = Array.from(userId);
  if (chars.length <= 4) return "*".repeat(chars.length);
  const middle = chars.length - 4;
  return [
    ...chars.slice(0, 2),
    ...Array.from({ length: middle }, () => "*"),
    ...chars.slice(-2),
  ].join("");
}

export function buildApp() {
  const app = express();
  app.use(express.json());
  const router = express.Router();

  router.get("/rule", (_req, res) => res.json({ ...currentRule }));

  router.patch("/rule", (req, res) => {
    const body = req.body;
    if (!body || typeof body !== "object" || Array.isArray(body)) {
      return res.status(400).json({ error: "invalid_request" });
    }
    const hasT = Object.hasOwn(body, "truncate");
    const hasM = Object.hasOwn(body, "mask");
    if (!hasT && !hasM) {
      return res.status(400).json({ error: "invalid_request" });
    }
    if (hasT && !isValidTruncate(body.truncate)) {
      return res.status(400).json({ error: "invalid_truncate" });
    }
    if (hasM && !isValidMask(body.mask)) {
      return res.status(400).json({ error: "invalid_mask" });
    }
    currentRule = {
      truncate: hasT ? body.truncate : currentRule.truncate,
      mask: hasM ? body.mask : currentRule.mask,
    };
    return res.json({ ...currentRule });
  });

  router.get("/:id", (req, res) => {
    const { id } = req.params;
    if (!/^traj-\d{3}$/.test(id)) {
      return res.status(400).json({ error: "invalid_id" });
    }
    const record = DATA.find((item) => item.id === id);
    if (!record) {
      return res.status(404).json({ error: "not_found" });
    }
    const applyMask = currentRule.mask === 1 && record.mask === 1;
    return res.json({
      source: "alt-implementation",
      createdAt: record.createdAt,
      id: record.id,
      mask: record.mask,
      points: record.points.substring(0, currentRule.truncate),
      userId: applyMask ? maskedId(record.userId) : record.userId,
    });
  });

  app.use("/api/trajectory", router);

  app.use((err, _req, res, _next) => {
    if (err && err.type === "entity.parse.failed") {
      return res.status(400).json({ error: "invalid_json" });
    }
    return res.status(500).json({ error: "internal_error" });
  });

  return app;
}

function isMainModule() {
  if (!process.argv[1]) return false;
  return import.meta.url === pathToFileURL(process.argv[1]).href;
}

if (isMainModule()) {
  const port = Number(process.env.PORT || 3100);
  const host = process.env.HOST || "0.0.0.0";
  buildApp().listen(port, host, () => {
    console.log(`[alt-server] listening on http://${host}:${port}`);
  });
}
