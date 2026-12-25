// Smoke test for solution/standalone.html (generated single-file fallback).
// Runs the two inline <script> blocks inside a stub DOM with no WebGL context:
// proves the bundle parses, executes as a classic script, builds the 3 material
// buttons from config.js, exposes window.__showcase, and fails gracefully.
//   node scripts/smoke_standalone.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const html = fs.readFileSync(path.join(root, 'solution/standalone.html'), 'utf8');

const blocks = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
assert.equal(blocks.length, 2, 'standalone.html should contain embed block + bundle block');

const sandbox = {
  console,
  URL,
  URLSearchParams,
  performance,
  setTimeout,
  clearTimeout,
  setInterval: () => 0,
  clearInterval: () => undefined,
  requestAnimationFrame: () => 0,
  devicePixelRatio: 1,
  innerWidth: 1280,
  innerHeight: 720,
  location: { search: '', href: 'file:///standalone.html', protocol: 'file:' },
  navigator: { userAgent: 'node-smoke' },
  addEventListener: () => undefined,
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;

function makeElement(tag = 'div') {
  const classes = new Set();
  return {
    tagName: tag.toUpperCase(),
    style: {},
    dataset: {},
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      toggle: (c, on) => {
        const want = on === undefined ? !classes.has(c) : Boolean(on);
        if (want) classes.add(c);
        else classes.delete(c);
      },
      contains: (c) => classes.has(c),
    },
    children: [],
    textContent: '',
    hidden: false,
    setAttribute: () => undefined,
    getAttribute: () => null,
    addEventListener: () => undefined,
    appendChild(child) {
      this.children.push(child);
    },
    querySelectorAll() {
      return this.children;
    },
    getBoundingClientRect: () => ({ width: 1280, height: 720 }),
    clientWidth: 1280,
    clientHeight: 720,
    getContext: () => null,
  };
}

const ids = [
  'showcase-canvas',
  'loading',
  'status-text',
  'material-buttons',
  'light-toggle',
  'light-toggle-text',
  'reset-view',
  'telemetry-rotate',
  'telemetry-p95',
  'telemetry-error',
];
const elements = Object.fromEntries(ids.map((id) => [id, makeElement(id === 'showcase-canvas' ? 'canvas' : 'div')]));
sandbox.document = {
  getElementById: (id) => elements[id] ?? null,
  createElement: (tag) => makeElement(tag),
  createElementNS: (_ns, tag) => makeElement(tag),
  addEventListener: () => undefined,
  body: makeElement('body'),
  currentScript: null,
};

vm.createContext(sandbox);
vm.runInContext(blocks[0], sandbox);
vm.runInContext(blocks[1], sandbox);

const showcase = sandbox.__showcase;
assert.ok(showcase, '__showcase should be exposed');
const state = showcase.state();
assert.equal(state.breakpointPx, 768);
assert.equal(state.lightOn, true);
assert.equal(state.layout, 'wide');
assert.equal(state.compact, false);
const buttonLabels = elements['material-buttons'].children.map((b) => b.textContent);
assert.deepEqual(buttonLabels, ['陶瓷白', '拉丝铝', '水磨石']);
// In a stub DOM there is no WebGL: the bundle must fail gracefully, not throw.
assert.equal(state.webgl, false);
assert.equal(state.failed, true);
assert.match(state.error, /WebGL/);
assert.match(elements['status-text'].textContent, /WebGL/);
assert.equal(typeof showcase.snapshot().meets.all, 'boolean');
console.log('standalone smoke OK:', JSON.stringify({ buttonLabels, failed: state.failed, error: state.error }));
