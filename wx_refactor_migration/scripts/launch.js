'use strict';

// 独立启动冒烟脚本（零依赖，不需要微信开发者工具）：
//   node scripts/launch.js --app workspace
//   node scripts/launch.js --app reference_solution
// 通过 harness 加载 app.json 首页并触发 onLoad，打印首屏数据规模与配置。

const path = require('path');
const harness = require('../verifier/lib/harness');

const WX_ROOT = path.resolve(__dirname, '..');

function argValue(flag, fallback) {
  const index = process.argv.indexOf(flag);
  return index !== -1 && process.argv[index + 1] ? process.argv[index + 1] : fallback;
}

async function main() {
  const appName = argValue('--app', 'workspace');
  const appRoot = path.join(WX_ROOT, appName);
  const pages = harness.readAppPages(appRoot);
  if (pages.length === 0) throw new Error('app.json pages missing');
  const firstPage = pages[0];
  const seed = harness.loadSeed(appRoot, WX_ROOT);

  if (appName === 'workspace') {
    const legacy = harness.loadLegacyWorkspace(appRoot, `${firstPage}.js`);
    const page = harness.instantiatePage(legacy.pageDef, legacy.wxStub);
    await page.onLoad();
    console.log(`app=${appName} started=true pages=${pages.join(',')} node=${process.version}`);
    console.log(
      `page=${firstPage} data_list=${page.data.list.length} total=${page.data.total} seeded=${seed.length} requests=${legacy.wxStub.calls.requests.length}`
    );
    return;
  }

  const candidate = harness.loadCandidate(appRoot, { pageFile: `${firstPage}.js` });
  const store = harness.createStore([]);
  await candidate.up(store, seed);
  await candidate.service.bindStore(store);
  const page = harness.instantiatePage(candidate.pageDef, candidate.wxStub);
  await page.onLoad({ pageSize: 5 });
  console.log(`app=${appName} started=true pages=${pages.join(',')} node=${process.version}`);
  console.log(
    `page=${firstPage} data_list=${page.data.list.length} total=${page.data.total} page=${page.data.page} pageSize=${page.data.pageSize} requests=${candidate.wxStub.calls.requests.length}`
  );
}

main().catch((error) => {
  console.error(`[launch] FAIL ${error && error.message ? error.message : error}`);
  process.exitCode = 1;
});
