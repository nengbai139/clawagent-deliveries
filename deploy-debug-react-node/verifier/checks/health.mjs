import path from 'node:path';
import {
  httpGet,
  modeFromEnv,
  report,
  sleep,
  startStack,
  tmpRootFromEnv,
  workspaceFromEnv,
} from '../lib.mjs';

const workspace = workspaceFromEnv();
const mode = modeFromEnv();
const root = tmpRootFromEnv();

for (let i = 1; i <= 5; i += 1) {
  const id = `health.cold_start_${i}`;
  let stack = null;
  try {
    // eslint-disable-next-line no-await-in-loop
    stack = await startStack({
      workspace,
      mode,
      slowEvery: 0,
      withClient: true,
      logDir: path.join(root, `health-${i}`),
    });
    // eslint-disable-next-line no-await-in-loop
    const { api: apiPort, client: clientPort, proxy: proxyPort } = stack.ports;
    const health = await httpGet(`http://127.0.0.1:${apiPort}/health`, { timeoutMs: 2000 });
    // eslint-disable-next-line no-await-in-loop
    const client = await httpGet(`http://127.0.0.1:${clientPort}/`, { timeoutMs: 2000 });
    // eslint-disable-next-line no-await-in-loop
    const api = await httpGet(`http://127.0.0.1:${proxyPort}/api/sessions`, { timeoutMs: 2000 });
    const healthy = health.status === 200 && client.status === 200 && api.status > 0;
    report(
      healthy,
      id,
      `server health=${health.status}, client=/ status=${client.status}, proxy /api/sessions status=${api.status}`
    );
  } catch (err) {
    report(false, id, `startup failed: ${err.message}`);
  } finally {
    if (stack) {
      // eslint-disable-next-line no-await-in-loop
      await stack.stop();
    }
    // eslint-disable-next-line no-await-in-loop
    await sleep(120);
  }
}
