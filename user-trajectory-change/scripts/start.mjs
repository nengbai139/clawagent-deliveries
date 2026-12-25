import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const targetArg = process.argv[2] || process.env.TARGET_DIR || "solution";
const targetDir = path.isAbsolute(targetArg)
  ? targetArg
  : path.join(ROOT, targetArg);
const port = String(process.env.PORT || 3100);
const host = process.env.HOST || "127.0.0.1";
const clientPort = String(process.env.CLIENT_PORT || 5173);
const skipClient = process.env.NO_CLIENT === "1";

const children = [];

function launch(command, args, options = {}) {
  const child = spawn(command, args, {
    stdio: "inherit",
    cwd: options.cwd || ROOT,
    env: { ...process.env, ...(options.env || {}) },
  });
  child.on("exit", (code, signal) => {
    if (signal) return;
    if (code !== 0) {
      console.error(`[start] ${command} exited with code ${code}`);
      shutdown();
      process.exitCode = code || 1;
    }
  });
  children.push(child);
  return child;
}

function shutdown(signal = "SIGTERM") {
  for (const child of children) {
    if (!child.killed) child.kill(signal);
  }
}

process.on("SIGINT", () => {
  shutdown("SIGINT");
  process.exit(130);
});
process.on("SIGTERM", () => {
  shutdown("SIGTERM");
  process.exit(143);
});

launch(process.execPath, [path.join(targetDir, "server", "index.js")], {
  env: { PORT: port, HOST: host },
});

if (!skipClient) {
  const viteBin = path.join(ROOT, "node_modules", ".bin", "vite");
  launch(viteBin, ["--host", host, "--port", clientPort, "--strictPort"], {
    cwd: path.join(targetDir, "client"),
    env: { VITE_API_TARGET: `http://${host}:${port}` },
  });
}

console.log(
  `[start] target=${targetArg} api=http://${host}:${port}` +
    (skipClient ? "" : ` client=http://${host}:${clientPort}`),
);
