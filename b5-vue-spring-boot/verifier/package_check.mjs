#!/usr/bin/env node
// Package-level checks: deliverable completeness, configuration carrier (static scan),
// and source/licence declaration. Runs before the behavioural suites in verify.sh.
//
// Usage: node verifier/package_check.mjs

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(__dirname, '..')

let checks = 0
let failures = 0

function check(ok, message, detail) {
  checks++
  if (ok) {
    console.log(`PASS  ${message}`)
  } else {
    failures++
    console.log(`FAIL  ${message}${detail ? ' — ' + detail : ''}`)
  }
}

function exists(rel) {
  return fs.existsSync(path.join(ROOT, rel))
}

function read(rel) {
  return fs.readFileSync(path.join(ROOT, rel), 'utf8')
}

function walk(dir, predicate, acc = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      if (['node_modules', 'target', 'dist', '.git', '.mvn'].includes(entry.name)) continue
      walk(full, predicate, acc)
    } else if (predicate(full)) {
      acc.push(full)
    }
  }
  return acc
}

function rel(p) {
  return path.relative(ROOT, p)
}

function checkDeliverables() {
  console.log('== checkDeliverables: 四件套 + 授权说明齐全 ==')
  const required = [
    'README.md',
    'LICENSES.md',
    'requirements/task-brief.md',
    'workspace/README.workspace.md',
    'workspace/backend/pom.xml',
    'workspace/backend/src/main/java/com/example/transfer/TransferApplication.java',
    'workspace/backend/src/main/java/com/example/transfer/seed/SeedDataRunner.java',
    'workspace/frontend/package.json',
    'workspace/frontend/src/App.vue',
    'reference-solution/README.solution.md',
    'reference-solution/backend-src/pom.xml',
    'reference-solution/backend-src/src/main/java/com/example/transfer/service/TransferOrderService.java',
    'reference-solution/frontend-src/package.json',
    'reference-solution/frontend-src/src/App.vue',
    'verifier/verify.sh',
    'verifier/assertions.http',
    'verifier/run_assertions.mjs',
    'verifier/functional.spec.js',
    'verifier/regression.spec.js',
    'verifier/alt-implementation/backend/pom.xml',
    'verifier/alt-implementation/frontend/src/App.vue',
    'verifier/mutants/run_mutants.sh'
  ]
  for (const f of required) {
    check(exists(f), `deliverable exists: ${f}`)
  }
  const brief = read('requirements/task-brief.md')
  for (const keyword of ['背景与目标', '技术栈', '状态机', 'HTTP 接口契约', '前端界面契约', '验收标准', '来源与授权']) {
    check(brief.includes(keyword), `task-brief covers section: ${keyword}`)
  }
  const refApp = read('reference-solution/frontend-src/src/App.vue')
  for (const testid of ['create-order', 'order-form', 'order-detail', 'action-approve', 'inventory-panel', 'error-banner']) {
    check(refApp.includes(testid), `reference frontend exposes data-testid: ${testid}`)
  }
  // Workspace must still be the incomplete starting point (not the reference solution).
  const wsService = read('workspace/backend/src/main/java/com/example/transfer/service/TransferOrderService.java')
  check(wsService.includes('notImplemented'), 'workspace backend command methods remain TODO stubs')
  check(!read('workspace/frontend/src/App.vue').includes('data-testid="order-detail"'), 'workspace frontend remains read-only skeleton')
}

function stripJavaNoise(source) {
  // Remove comments, then blank out string literals so we can scan code tokens (AST-equivalent
  // for the literal checks we care about: ports, hosts, secrets).
  const withoutComments = source
    .replace(/\/\*[\s\S]*?\*\//g, ' ')
    .replace(/\/\/[^\n]*/g, ' ')
  return {
    code: withoutComments.replace(/"(?:\\.|[^"\\])*"/g, '""'),
    raw: source
  }
}

function checkConfigCarrier() {
  console.log('== checkConfigCarrier: 配置载体与无硬编码扫描 ==')
  const refYml = read('reference-solution/backend-src/src/main/resources/application.yml')
  check(refYml.includes('${SERVER_PORT:18181}'), 'backend port comes from env SERVER_PORT (default 18181)')
  check(refYml.includes('${LOW_STOCK_THRESHOLD:10}'), 'low-stock threshold comes from env LOW_STOCK_THRESHOLD (default 10)')
  const wsYml = read('workspace/backend/src/main/resources/application.yml')
  check(wsYml.includes('${SERVER_PORT:18181}') && wsYml.includes('${LOW_STOCK_THRESHOLD:10}'),
    'workspace application.yml uses the same env-driven config')

  const appProps = read('reference-solution/backend-src/src/main/java/com/example/transfer/config/AppProperties.java')
  check(appProps.includes('@ConfigurationProperties(prefix = "app")') && appProps.includes('lowStockThreshold'),
    'AppProperties binds app.low-stock-threshold (no hardcoded threshold in service logic)')
  const service = read('reference-solution/backend-src/src/main/java/com/example/transfer/service/TransferOrderService.java')
  check(service.includes('props.getLowStockThreshold()'), 'service reads threshold via AppProperties')

  const javaFiles = [
    ...walk(path.join(ROOT, 'reference-solution/backend-src/src/main/java'), (p) => p.endsWith('.java')),
    ...walk(path.join(ROOT, 'workspace/backend/src/main/java'), (p) => p.endsWith('.java'))
  ]
  let portHits = []
  let hostHits = []
  let secretHits = []
  const secretRe = /BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,}/
  for (const file of javaFiles) {
    const { code, raw } = stripJavaNoise(fs.readFileSync(file, 'utf8'))
    if (/\b18181\b/.test(code)) portHits.push(rel(file))
    if (/localhost|127\.0\.0\.1/.test(code)) hostHits.push(rel(file))
    if (secretRe.test(raw)) secretHits.push(rel(file))
  }
  check(portHits.length === 0, `no hardcoded port in ${javaFiles.length} Java source files`, portHits.join(', '))
  check(hostHits.length === 0, 'no hardcoded host in Java source files', hostHits.join(', '))
  check(secretHits.length === 0, 'no private keys / AWS keys / sk- tokens in Java sources', secretHits.join(', '))

  const refAppSrc = walk(path.join(ROOT, 'reference-solution/frontend-src/src'), (p) => /\.(vue|js)$/.test(p))
  const appPortHits = []
  let directFetchInComponents = []
  for (const file of refAppSrc) {
    const text = fs.readFileSync(file, 'utf8')
    if (path.basename(file) !== 'client.js' && /\b18181\b/.test(text)) appPortHits.push(rel(file))
    if (path.basename(file) === 'App.vue' && /\bfetch\s*\(/.test(text)) directFetchInComponents.push(rel(file))
  }
  check(appPortHits.length === 0, `no hardcoded port in ${refAppSrc.length} frontend component/client sources (only client.ts default fallback)`, appPortHits.join(', '))
  check(directFetchInComponents.length === 0, 'reference App.vue calls backend only through api/client.js', directFetchInComponents.join(', '))
  const client = read('reference-solution/frontend-src/src/api/client.js')
  check(client.includes('VITE_API_BASE_URL') && client.includes('__API_BASE_URL__'),
    'frontend API base is env/runtime configurable (VITE_API_BASE_URL / __API_BASE_URL__)')

  const allFiles = [
    ...walk(path.join(ROOT, 'reference-solution'), (p) => p.endsWith('.java')),
    ...walk(path.join(ROOT, 'workspace'), (p) => p.endsWith('.java')),
    ...walk(path.join(ROOT, 'reference-solution/frontend-src/src'), (p) => /\.(vue|js)$/.test(p)),
    ...walk(path.join(ROOT, 'verifier'), (p) => /\.(mjs|js|java|vue|sh)$/.test(p) && !p.includes('node_modules'))
  ]
  const findings = []
  for (const file of allFiles) {
    const text = fs.readFileSync(file, 'utf8')
    if (secretRe.test(text)) findings.push(rel(file))
  }
  check(findings.length === 0, `no credential-like literals across ${allFiles.length} scanned source files`, findings.join(', '))
}

function checkLicenses() {
  console.log('== checkLicenses: 来源与授权说明 ==')
  check(exists('LICENSES.md'), 'LICENSES.md exists')
  const lic = read('LICENSES.md')
  for (const kw of ['来源', '许可证', 'MIT', 'Apache-2.0', '训练', '改写', '不包含真实生产数据']) {
    check(lic.includes(kw), `LICENSES.md declares: ${kw}`)
  }
  const brief = read('requirements/task-brief.md')
  check(brief.includes('虚构') && brief.includes('MIT'), 'task-brief states fictional data and licence')
}

checkDeliverables()
checkConfigCarrier()
checkLicenses()

console.log('')
console.log(`Package checks: ${checks} checks, ${checks - failures} passed, ${failures} failed`)
if (failures > 0) {
  console.log('Package checks FAILED')
  process.exit(1)
}
console.log('All package checks passed')
