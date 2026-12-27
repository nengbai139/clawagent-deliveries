import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const frontendDir = process.argv[2]
if (!frontendDir) {
  console.error('usage: node frontend_probe.mjs <frontend-dir>')
  process.exit(2)
}

const failures = []
const checks = []

function expect(condition, message) {
  if (!condition) {
    failures.push(message)
    checks.push({ ok: false, message })
  } else {
    checks.push({ ok: true, message })
  }
}

function sameSet(actual, expected, label) {
  const a = Array.isArray(actual) ? [...actual].sort() : []
  const e = [...expected].sort()
  expect(JSON.stringify(a) === JSON.stringify(e), `${label}: expected ${JSON.stringify(e)}, got ${JSON.stringify(actual)}`)
}

const utilsPath = path.join(frontendDir, 'src', 'utils', 'membership.js')
const apiPath = path.join(frontendDir, 'src', 'api', 'membership.js')
const viewPath = path.join(frontendDir, 'src', 'views', 'MemberTrace.vue')

const utils = await import(pathToFileURL(utilsPath).href)

sameSet(utils.targetsFor('ACTIVE'), ['FROZEN', 'CANCELLED'], 'targetsFor(ACTIVE)')
sameSet(utils.targetsFor('FROZEN'), ['ACTIVE', 'CANCELLED'], 'targetsFor(FROZEN)')
sameSet(utils.targetsFor('CANCELLED'), [], 'targetsFor(CANCELLED)')
sameSet(utils.targetsFor('UNKNOWN'), [], 'targetsFor(UNKNOWN)')
expect(typeof utils.statusLabel('ACTIVE') === 'string' && utils.statusLabel('ACTIVE').length > 0,
  'statusLabel(ACTIVE) returns non-empty label')
expect(utils.statusLabel('ACTIVE') !== 'ACTIVE', 'statusLabel(ACTIVE) maps to a display label')
expect(utils.formatApiError({ response: { status: 409, data: { code: 'status_mismatch', message: '状态不匹配' } } }) === '状态不匹配',
  'formatApiError surfaces backend response.data.message')
expect(String(utils.formatApiError(new Error('网络错误'))).includes('网络错误'),
  'formatApiError falls back to error.message')
expect(typeof utils.formatApiError(null) === 'string' && utils.formatApiError(null).length > 0,
  'formatApiError returns a non-empty fallback')
expect(typeof utils.createRequestId() === 'string' && utils.createRequestId().startsWith('req-'),
  'createRequestId returns req-* string')

const apiSource = fs.readFileSync(apiPath, 'utf-8')
expect(apiSource.includes('axios'), 'api module uses axios')
expect(apiSource.includes('/membership/records'), 'api module calls /membership/records')
expect(apiSource.includes('/logs'), 'api module calls /membership/records/{id}/logs')
expect(apiSource.includes('/membership/transition'), 'api module calls /membership/transition')
expect(apiSource.includes('post('), 'api module POSTs transition')

const viewSource = fs.readFileSync(viewPath, 'utf-8')
for (const token of ['listRecords', 'listLogs', 'submitTransition', 'targetsFor', 'formatApiError', 'v-for']) {
  expect(viewSource.includes(token), `MemberTrace.vue wires ${token}`)
}

const result = { ok: failures.length === 0, checks, failures }
console.log(JSON.stringify(result))
process.exit(failures.length === 0 ? 0 : 1)
