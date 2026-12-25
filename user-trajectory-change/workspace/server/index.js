import express from "express";
import { pathToFileURL } from "node:url";
import { TrajectoryStore } from "./trajectoryStore.js";

const DEFAULT_PORT = 3100;

export function createApp(store = new TrajectoryStore()) {
  const app = express();
  app.use(express.json());

  app.get("/api/trajectory/rule", (_req, res) => {
    res.json(store.getRule());
  });

  app.patch("/api/trajectory/rule", (req, res) => {
    const rule = store.updateRule(req.body);
    res.json(rule);
  });

  app.get("/api/trajectory/:id", (req, res) => {
    const record = store.getById(req.params.id);
    if (!record) {
      return res.status(404).json({ error: "not_found" });
    }
    res.json(record);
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
    console.log(`[workspace-server] listening on http://${host}:${port}`);
  });
}
