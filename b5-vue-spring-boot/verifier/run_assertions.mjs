#!/usr/bin/env node
// Dependency-free runner for verifier/assertions.http.
// Usage: node run_assertions.mjs --file assertions.http --base http://127.0.0.1:18181

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

function parseArgs(argv) {
  const args = { file: path.join(__dirname, 'assertions.http'), base: 'http://127.0.0.1:18181' }
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--file') args.file = argv[++i]
    else if (argv[i] === '--base') args.base = argv[++i]
  }
  return args
}

const MISSING = Symbol('missing')

function tokenize(p) {
  if (!p.startsWith('$')) throw new Error(`Invalid JSONPath: ${p}`)
  const tokens = []
  let rest = p.slice(1)
  while (rest.length) {
    let m
    if ((m = /^\.([A-Za-z_$][\w$-]*)/.exec(rest))) {
      tokens.push(m[1])
      rest = rest.slice(m[0].length)
    } else if ((m = /^\[(\d+)\]/.exec(rest))) {
      tokens.push(Number(m[1]))
      rest = rest.slice(m[0].length)
    } else if ((m = /^\[['"]([^'"]+)['"]\]/.exec(rest))) {
      tokens.push(m[1])
      rest = rest.slice(m[0].length)
    } else {
      throw new Error(`Invalid JSONPath near "${rest}"`)
    }
  }
  return tokens
}

function evalPath(root, p) {
  let cur = root
  for (const token of tokenize(p)) {
    if (cur === null || cur === undefined) return { found: false }
    if (typeof token === 'number') {
      if (!Array.isArray(cur) || token >= cur.length) return { found: false }
      cur = cur[token]
    } else {
      if (Array.isArray(cur) && token === 'length') {
        cur = cur.length
      } else if (typeof cur === 'string' && token === 'length') {
        cur = cur.length
      } else if (typeof cur === 'object' && Object.prototype.hasOwnProperty.call(cur, token)) {
        cur = cur[token]
      } else {
        return { found: false }
      }
    }
  }
  return { found: true, value: cur }
}

function parseLiteral(raw) {
  const r = raw.trim()
  if (/^\/.*\/[a-z]*$/.test(r)) {
    const last = r.lastIndexOf('/')
    return { regex: new RegExp(r.slice(1, last), r.slice(last + 1)) }
  }
  if ((r.startsWith('"') && r.endsWith('"')) || (r.startsWith("'") && r.endsWith("'"))) {
    return r.slice(1, -1)
  }
  if (r === 'true') return true
  if (r === 'false') return false
  if (r === 'null') return null
  if (/^-?\d+(\.\d+)?$/.test(r)) return Number(r)
  return r
}

function looseEqual(actual, expected) {
  if (expected === null) return actual === null
  if (typeof expected === 'number') return typeof actual === 'number' && actual === expected
  if (typeof expected === 'boolean') return actual === expected
  return String(actual) === String(expected)
}

function preview(value) {
  if (value === undefined) return 'undefined'
  const s = JSON.stringify(value)
  return s.length > 160 ? s.slice(0, 157) + '...' : s
}

function substitute(text, vars) {
  if (text === undefined || text === null) return text
  return String(text).replace(/\{\{(\w+)\}\}/g, (_, name) => {
    if (!(name in vars)) throw new Error(`Unknown variable: ${name}`)
    return String(vars[name])
  })
}

function parseBlocks(content) {
  const blocks = []
  const lines = content.split(/\r?\n/)
  let current = null
  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (line.startsWith('###')) {
      if (current) blocks.push(current)
      current = { name: line.replace(/^#+\s*/, '').trim(), lines: [] }
    } else if (line && !line.startsWith('#') && current) {
      current.lines.push(line)
    }
  }
  if (current) blocks.push(current)
  return blocks
}

function parseBlock(block) {
  const spec = { name: block.name, method: 'GET', path: '', body: undefined, capture: [], checks: [] }
  let requestLineSeen = false
  for (const line of block.lines) {
    if (!requestLineSeen) {
      const m = /^([A-Z]+)\s+(\S+)$/.exec(line)
      if (!m) throw new Error(`Expected "METHOD /path" but got: ${line}`)
      spec.method = m[1]
      spec.path = m[2]
      requestLineSeen = true
      continue
    }
    if (line.startsWith('Expect-Status:')) {
      spec.checks.push({ kind: 'status', expected: Number(line.slice('Expect-Status:'.length).trim()) })
    } else if (line.startsWith('Expect-Json:')) {
      spec.checks.push({ kind: 'json', expr: line.slice('Expect-Json:'.length).trim() })
    } else if (line.startsWith('Capture:')) {
      const rest = line.slice('Capture:'.length).trim()
      const m = /^(\w+)\s*=\s*(.+)$/.exec(rest)
      if (!m) throw new Error(`Bad Capture line: ${line}`)
      spec.capture.push({ name: m[1], path: m[2].trim() })
    } else if (line.startsWith('Body:')) {
      spec.body = line.slice('Body:'.length).trim()
    } else if (line.startsWith('Content-Type:')) {
      spec.contentType = line.slice('Content-Type:'.length).trim()
    } else {
      throw new Error(`Unrecognized line: ${line}`)
    }
  }
  return spec
}

function checkJson(expr, payload) {
  const existsMatch = /^(\$.+?)\s+(exists|absent)$/.exec(expr)
  if (existsMatch) {
    const { found, value } = evalPath(payload, existsMatch[1])
    if (existsMatch[2] === 'exists') {
      return { ok: found, message: found ? '' : `expected ${existsMatch[1]} to exist` }
    }
    return { ok: !found, message: !found ? '' : `expected ${existsMatch[1]} to be absent, got ${preview(value)}` }
  }
  const m = /^(\$.+?)\s+(==|!=|>=|<=|>|<|contains|matches)\s+(.+)$/.exec(expr)
  if (!m) throw new Error(`Unsupported Expect-Json expression: ${expr}`)
  const [, jsonPath, op, rawExpected] = m
  const expected = parseLiteral(rawExpected)
  const { found, value } = evalPath(payload, jsonPath)
  if (!found) {
    return { ok: false, message: `${jsonPath} missing (expected ${op} ${rawExpected})` }
  }
  let ok = false
  switch (op) {
    case '==':
      ok = looseEqual(value, expected)
      break
    case '!=':
      ok = !looseEqual(value, expected)
      break
    case '>':
      ok = Number(value) > Number(expected)
      break
    case '>=':
      ok = Number(value) >= Number(expected)
      break
    case '<':
      ok = Number(value) < Number(expected)
      break
    case '<=':
      ok = Number(value) <= Number(expected)
      break
    case 'contains':
      if (Array.isArray(value)) {
        ok = value.some((item) => String(item).includes(String(expected)))
      } else {
        ok = String(value).includes(String(expected))
      }
      break
    case 'matches':
      ok = expected && expected.regex instanceof RegExp && expected.regex.test(String(value))
      break
  }
  return ok ? { ok: true, message: '' } : {
    ok: false,
    message: `${jsonPath}: expected ${op} ${rawExpected}, got ${preview(value)}`
  }
}

async function main() {
  const args = parseArgs(process.argv)
  const content = fs.readFileSync(args.file, 'utf8')
  const blocks = parseBlocks(content)
  const vars = {}
  let caseCount = 0
  let checkCount = 0
  let passCount = 0
  const failures = []

  for (const block of blocks) {
    caseCount++
    const spec = parseBlock(block)
    let blockPassed = true
    let blockChecks = 0
    const blockFailures = []

    try {
      const url = args.base.replace(/\/$/, '') + substitute(spec.path, vars)
      const headers = { Accept: 'application/json' }
      if (spec.body !== undefined) {
        headers['Content-Type'] = spec.contentType || 'application/json'
      }
      const init = { method: spec.method, headers }
      if (spec.body !== undefined) init.body = substitute(spec.body, vars)
      const res = await fetch(url, init)
      const text = await res.text()
      let payload = null
      let jsonOk = true
      try {
        payload = text ? JSON.parse(text) : null
      } catch (_) {
        jsonOk = false
      }

      for (const check of spec.checks) {
        blockChecks++
        checkCount++
        if (check.kind === 'status') {
          if (res.status === check.expected) {
            passCount++
          } else {
            blockPassed = false
            blockFailures.push(`status: expected ${check.expected}, got ${res.status} body=${text.slice(0, 200)}`)
          }
        } else {
          if (!jsonOk) {
            blockPassed = false
            blockFailures.push(`${check.expr}: response is not JSON: ${text.slice(0, 120)}`)
            continue
          }
          let result
          try {
            result = checkJson(check.expr, payload)
          } catch (e) {
            result = { ok: false, message: e.message }
          }
          if (result.ok) {
            passCount++
          } else {
            blockPassed = false
            blockFailures.push(result.message)
          }
        }
      }

      if (jsonOk && payload !== null) {
        for (const cap of spec.capture) {
          const result = evalPath(payload, cap.path)
          if (!result.found) {
            blockPassed = false
            blockFailures.push(`capture ${cap.name}: path ${cap.path} missing`)
          } else {
            vars[cap.name] = result.value
          }
        }
      }
    } catch (e) {
      blockPassed = false
      blockFailures.push(e.message)
    }

    if (blockPassed) {
      console.log(`PASS  ${spec.name} (${blockChecks} checks)`)
    } else {
      console.log(`FAIL  ${spec.name}`)
      for (const f of blockFailures) console.log(`      - ${f}`)
      failures.push({ name: spec.name, messages: blockFailures })
    }
  }

  console.log('')
  console.log(`HTTP assertions: ${caseCount} cases, ${checkCount} checks, ${passCount} passed, ${checkCount - passCount} failed`)
  if (failures.length) {
    console.log(`FAILED cases: ${failures.length}`)
    process.exit(1)
  }
  console.log('All HTTP assertions passed')
}

main().catch((e) => {
  console.error('Runner error:', e)
  process.exit(1)
})
