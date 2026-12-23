// Usage: node verifier/frontend_runner.mjs <loaderPath> <baseUrl> <page> <pageSize>
// Imports the project's src/data/loadOrders.js, runs loadOrdersPage with a counting
// fetch wrapper against the live server and prints {requests, urls, result} as JSON.
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , loaderPath, baseUrl, pageArg = '1', pageSizeArg = '20'] = process.argv;
if (!loaderPath || !baseUrl) {
  console.error('usage: node frontend_runner.mjs <loaderPath> <baseUrl> <page> <pageSize>');
  process.exit(2);
}

const mod = await import(pathToFileURL(path.resolve(loaderPath)).href);
if (typeof mod.loadOrdersPage !== 'function') {
  console.error(`loadOrdersPage export missing in ${loaderPath}`);
  process.exit(3);
}

const urls = [];
async function countingFetch(url, opts) {
  urls.push(String(url));
  return fetch(new URL(String(url), baseUrl).toString(), opts);
}

const result = await mod.loadOrdersPage(countingFetch, {
  page: Number(pageArg),
  pageSize: Number(pageSizeArg),
  baseUrl
});

process.stdout.write(JSON.stringify({ requests: urls.length, urls: urls.slice(0, 5), result }));
