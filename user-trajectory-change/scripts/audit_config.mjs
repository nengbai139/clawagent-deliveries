// 静态配置审计：证明端口、规则阈值、验证轮数/性能阈值来自环境变量或运行时接口，
// 不是散落在代码里的不可覆盖字面量。
// 用“源码扫描”等价于 AST 检查：确认每个配置项都有 env 读取入口，且关键调用不接收硬编码端口字面量。
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function read(relativePath) {
  return fs.readFileSync(path.join(ROOT, relativePath), "utf8");
}

const checks = [];
function check(name, condition, detail) {
  checks.push({ name, ok: Boolean(condition), detail });
}

const solutionServer = read("solution/server/index.js");
const workspaceServer = read("workspace/server/index.js");
const startScript = read("scripts/start.mjs");
const verifyScript = read("verifier/verify.sh");
const perfTest = read("verifier/perf.test.js");

check(
  "server_port_from_env",
  /process\.env\.PORT/.test(solutionServer) &&
    /process\.env\.PORT/.test(workspaceServer),
  "solution/server/index.js 与 workspace/server/index.js 均读取 process.env.PORT",
);
check(
  "server_host_from_env",
  /process\.env\.HOST/.test(solutionServer) &&
    /process\.env\.HOST/.test(workspaceServer),
  "server 读取 process.env.HOST",
);
check(
  "server_listen_has_no_numeric_literal",
  !/\.listen\(\s*\d+/.test(solutionServer) &&
    !/\.listen\(\s*\d+/.test(workspaceServer),
  "listen 调用未直接传入数字端口字面量",
);
check(
  "start_ports_from_env",
  /process\.env\.PORT \|\| 3100/.test(startScript) &&
    /process\.env\.CLIENT_PORT \|\| 5173/.test(startScript),
  "scripts/start.mjs 支持 PORT / CLIENT_PORT 覆盖并带默认值",
);
check(
  "verify_rounds_from_env",
  /VERIFY_ROUNDS=.*\$\{VERIFY_ROUNDS:-3\}|VERIFY_ROUNDS:\s*\$\{VERIFY_ROUNDS:-3\}/.test(
    verifyScript,
  ),
  "verifier/verify.sh 轮数由 VERIFY_ROUNDS 控制，默认 3",
);
check(
  "verify_target_from_env",
  /TARGET_DIR=/.test(verifyScript) && /PORT=/.test(verifyScript),
  "verifier/verify.sh 支持 TARGET_DIR 与 PORT 覆盖",
);
check(
  "perf_threshold_from_env",
  /PERF_P95_MS/.test(perfTest) && /process\.env\.PERF_P95_MS/.test(perfTest),
  "verifier/perf.test.js 的 P95 阈值读取 process.env.PERF_P95_MS",
);
check(
  "rule_defaults_not_hardcoded_in_present",
  !/points\.slice\(0,\s*\d+\)/.test(read("solution/server/trajectoryStore.js")) &&
    /points\.slice\(0,\s*this\.rule\.truncate\)/.test(
      read("solution/server/trajectoryStore.js"),
    ),
  "solution/server/trajectoryStore.js 的截断使用 this.rule.truncate 而非数字字面量",
);
check(
  "rule_defaults_not_hardcoded_in_client",
  !/truncate:\s*\d+,\s*mask:\s*\d+/.test(read("solution/client/api.js")),
  "solution/client/api.js 不含硬编码规则对象",
);

let failed = 0;
for (const item of checks) {
  console.log(`${item.ok ? "PASS" : "FAIL"} ${item.name} — ${item.detail}`);
  if (!item.ok) failed += 1;
}
console.log(`AUDIT ${failed === 0 ? "PASS" : "FAIL"} (${checks.length} checks, ${failed} failures)`);
process.exit(failed === 0 ? 0 : 1);
