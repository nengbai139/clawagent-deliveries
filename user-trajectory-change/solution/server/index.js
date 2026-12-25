import express from "express";
import { pathToFileURL } from "node:url";
import { TrajectoryStore } from "./trajectoryStore.js";

const DEFAULT_PORT = 3100;

export function createApp(store = new TrajectoryStore()) {
  const app = express();
  app.use(express.json());

  // 规则路由必须早于 /:id 注册，否则 GET /api/trajectory/rule 会被当作 id。
  app.get("/api/trajectory/rule", (_req, res) => {
    res.json(store.getRule());
  });

  app.patch("/api/trajectory/rule", (req, res) => {
    const result = store.updateRule(req.body);
    if (!result.ok) {
      return res.status(400).json({ error: result.error });
    }
    res.json(result.rule);
  });

  app.get("/api/trajectory/:id", (req, res) => {
    const result = store.getById(req.params.id);
    if (result.status !== 200) {
      return res.status(result.status).json({ error: result.error });
    }
    res.json(result.body);
  });

  // 非法 JSON 也返回结构化 400，避免落入 Express 默认 HTML 错误页。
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
  const port = Number(process.env.PORT || DEFAULT_PORT);
  const host = process.env.HOST || "0.0.0.0";
  createApp().listen(port, host, () => {
    console.log(`[solution-server] listening on http://${host}:${port}`);
  });
}
