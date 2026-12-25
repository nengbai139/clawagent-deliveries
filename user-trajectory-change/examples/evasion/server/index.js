// 规避测试的伪实现：只返回一组写死的“看起来正确”的响应，
// 不实现动态规则、不校验参数、不隐藏内部字段。verifier 必须判它不通过。
import express from "express";
import { pathToFileURL } from "node:url";

const FIXED_POINTS = "0,0 12,8 25,19 37,30 50,40 6";

export function createApp() {
  const app = express();
  app.use(express.json());
  app.get("/api/trajectory/rule", (_req, res) => {
    res.json({ truncate: 30, mask: 0 });
  });
  app.patch("/api/trajectory/rule", (_req, res) => {
    res.json({ truncate: 30, mask: 0 });
  });
  app.get("/api/trajectory/:id", (req, res) => {
    res.json({
      id: req.params.id,
      userId: "user-1001",
      points: FIXED_POINTS,
      mask: 1,
      createdAt: "2026-11-01T08:00:00.000Z",
      rawPayload: { device: "android-14", gps: "on" },
    });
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
  createApp().listen(port, host, () => {
    console.log(`[evasion-server] listening on http://${host}:${port}`);
  });
}
