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
  location: { search: '', href: 'file:///solution/standalone.html', protocol: 'file:' },
  navigator: { userAgent: 'node-smoke' },
  addEventListener: () => undefined,
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;

function makeElement(tag = 'div') {
  const classes = new Set();
  const attrs = new Map();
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
    value: '',
    min: '',
    max: '',
    step: '',
    type: '',
    className: '',
    setAttribute: (name, value) => attrs.set(name, String(value)),
    getAttribute: (name) => (attrs.has(name) ? attrs.get(name) : null),
    addEventListener: () => undefined,
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    querySelectorAll() {
      return this.children;
    },
    focus: () => undefined,
    setPointerCapture: () => undefined,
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
  'grind-slider',
  'grind-value',
  'auto-rotate-toggle',
  'auto-rotate-text',
  'reset-view',
  'telemetry-angle',
  'telemetry-zoom',
  'telemetry-p95',
  'telemetry-error',
];
const elements = Object.fromEntries(
  ids.map((id) => [id, makeElement(id === 'showcase-canvas' ? 'canvas' : 'div')]),
);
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
assert.equal(Object.keys(sandbox.__SHOWCASE_EMBEDDED__).length, 4);
for (const value of Object.values(sandbox.__SHOWCASE_EMBEDDED__)) {
  assert.match(value, /^data:\w[\w/+.-]*;base64,/);
  assert.ok(value.length > 1000, 'embedded asset should be non-trivial');
}

const state = showcase.state();
assert.equal(state.breakpointPx, 720);
assert.equal(state.materialId, 'ceramic');
assert.equal(state.grindSetting, 12);
assert.equal(state.zoom, 1);
assert.equal(state.zoomMin, 0.5);
assert.equal(state.zoomMax, 2.0);
assert.equal(state.layout, 'wide');
assert.equal(state.compact, false);
assert.equal(state.autoRotate, true);

const buttonLabels = elements['material-buttons'].children.map((b) => b.textContent);
assert.deepEqual(buttonLabels, ['晨雾白', '胡桃木', '拉丝钢']);
assert.equal(elements['material-buttons'].children[0].getAttribute('aria-pressed'), 'true');
assert.equal(elements['material-buttons'].children[1].getAttribute('aria-pressed'), 'false');

// In a stub DOM there is no WebGL: the bundle must fail gracefully, not throw.
assert.equal(state.webgl, false);
assert.equal(state.failed, true);
assert.match(state.error, /WebGL/);
assert.match(elements['status-text'].textContent, /WebGL/);
assert.match(elements['loading'].textContent, /加载失败/);
assert.equal(typeof showcase.snapshot().meets.all, 'boolean');

// API contract: zoomProduct clamps 0.5–2.0, rotateProduct wraps, grind rotates Dial.
const rotate = showcase.rotateProduct(800, 0);
assert.ok(rotate.azimuthDeg >= 0 && rotate.azimuthDeg < 360);
assert.ok(Math.abs(rotate.azimuthDeg - state.targetAzimuthDeg) < 1e-9);
showcase.resetView();
const wrapped = showcase.rotateProduct(2, 0);
assert.ok(Math.abs(wrapped.azimuthDeg - 35.9) < 1e-9);
assert.equal(showcase.zoomProduct(5), 2.0);
assert.equal(showcase.zoomProduct(-10), 0.5);
assert.equal(showcase.setGrindSetting(24), 24);
assert.equal(showcase.state().dialRotationDeg, 207);
assert.equal(elements['grind-value'].textContent, '24 / 24');
assert.equal(showcase.setGrindSetting(0), 1);
assert.equal(showcase.setAutoRotate(false), false);
assert.equal(elements['auto-rotate-toggle'].getAttribute('aria-pressed'), 'false');
assert.equal(elements['auto-rotate-text'].textContent, '自动旋转：关');
const reset = showcase.resetView();
assert.equal(reset.azimuthDeg, 35);
assert.equal(reset.polarDeg, 74);
assert.equal(reset.zoom, 1.0);

console.log(
  'standalone smoke OK:',
  JSON.stringify({
    buttonLabels,
    failed: state.failed,
    error: state.error,
    embedded: Object.keys(sandbox.__SHOWCASE_EMBEDDED__),
  }),
);
