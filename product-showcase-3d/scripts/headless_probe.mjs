#!/usr/bin/env node
/**
 * Headless DOM + WebGL probe for solution/index.html.
 *
 * Used by scripts/check_launch.py when no real Chromium/Firefox binary is
 * available. It:
 *   1. fetches index.html from the running static HTTP server and parses it
 *      into a minimal DOM (elements, ids, data-*, classList, events);
 *   2. provides a WebGL2RenderingContext-compatible stub so Three.js
 *      WebGLRenderer constructs and renders;
 *   3. imports the real solution/main.js through Node's module hook, resolving
 *      `three` / `three/addons/*` to the vendored files;
 *   4. lets the page fetch assets/product-model.glb and
 *      assets/texture-diffuse.png over HTTP (config overrides point at base URL);
 *   5. verifies WebGL context, model nodes, handler binding, material/color
 *      switching, keyboard + reset, metrics and error-state fallbacks.
 *
 * Usage:
 *   node scripts/headless_probe.mjs --base-url http://127.0.0.1:8000 \
 *     [--search "?material=metal&color=cool"] [--no-webgl] [--expect-material matte]
 */
import { registerHooks } from 'node:module';
import { pathToFileURL, fileURLToPath } from 'node:url';
import path from 'node:path';
import fs from 'node:fs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PACKAGE_ROOT = path.resolve(HERE, '..');
const SOLUTION_DIR = path.join(PACKAGE_ROOT, 'solution');

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------
const argv = process.argv.slice(2);
function arg(name, fallback = null) {
  const index = argv.indexOf(name);
  if (index === -1) return fallback;
  const next = argv[index + 1];
  return next && !next.startsWith('--') ? next : true;
}
const BASE_URL = String(arg('--base-url', 'http://127.0.0.1:8000')).replace(/\/$/, '');
const SEARCH = String(arg('--search', ''));
const NO_WEBGL = Boolean(arg('--no-webgl', false));
const EXPECT_MATERIAL = String(arg('--expect-material', 'matte'));
const EXPECT_COLOR = String(arg('--expect-color', 'warm'));
const TIMEOUT_MS = Number(arg('--timeout-ms', 12000));
const QUIET = Boolean(arg('--quiet', false));

// ---------------------------------------------------------------------------
// Tiny DOM implementation
// ---------------------------------------------------------------------------
class FakeEvent {
  constructor(type, init = {}) {
    this.type = type;
    this.bubbles = Boolean(init.bubbles);
    this.cancelable = Boolean(init.cancelable);
    this.detail = init.detail;
    this.key = init.key;
    this.defaultPrevented = false;
    this.target = null;
    this.currentTarget = null;
    this._stopped = false;
  }
  preventDefault() {
    this.defaultPrevented = true;
  }
  stopPropagation() {
    this._stopped = true;
  }
}

class FakeProgressEvent extends FakeEvent {
  constructor(type, init = {}) {
    super(type, init);
    this.lengthComputable = Boolean(init.lengthComputable);
    this.loaded = Number(init.loaded || 0);
    this.total = Number(init.total || 0);
  }
}

class FakeCustomEvent extends FakeEvent {
  constructor(type, init = {}) {
    super(type, init);
    this.detail = init.detail;
  }
}

class FakeEventTarget {
  constructor() {
    this._listeners = new Map();
  }
  addEventListener(type, fn) {
    if (typeof fn !== 'function') return;
    if (!this._listeners.has(type)) this._listeners.set(type, []);
    this._listeners.get(type).push(fn);
  }
  removeEventListener(type, fn) {
    const list = this._listeners.get(type);
    if (!list) return;
    const index = list.indexOf(fn);
    if (index >= 0) list.splice(index, 1);
  }
  _invoke(event) {
    const list = this._listeners.get(event.type) || [];
    event.currentTarget = this;
    for (const fn of [...list]) {
      fn.call(this, event);
    }
  }
  dispatchEvent(event) {
    if (!event.target) event.target = this;
    let node = this;
    while (node) {
      node._invoke(event);
      if (!event.bubbles || event._stopped) break;
      node = node.parentNode || (node === this.ownerDocument ? node.defaultView : null);
      if (node === this) break;
    }
    return !event.defaultPrevented;
  }
}

function camelToKebab(value) {
  return value.replace(/[A-Z]/g, (ch) => `-${ch.toLowerCase()}`);
}

function kebabToCamel(value) {
  return value.replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
}

const VOID_TAGS = new Set([
  'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param',
  'source', 'track', 'wbr',
]);

class FakeElement extends FakeEventTarget {
  constructor(tagName, ownerDocument) {
    super();
    this.tagName = String(tagName).toUpperCase();
    this.nodeName = this.tagName;
    this.nodeType = 1;
    this.ownerDocument = ownerDocument;
    this.parentNode = null;
    this.children = [];
    this.childNodes = this.children;
    this._attributes = new Map();
    this._ownText = [];
    this._classSet = new Set();
    this.style = createStyle();
    this.dataset = new Proxy(
      {},
      {
        get: (_t, prop) =>
          typeof prop === 'string' ? this.getAttribute(`data-${camelToKebab(prop)}`) ?? undefined : undefined,
        set: (_t, prop, value) => {
          this.setAttribute(`data-${camelToKebab(String(prop))}`, String(value));
          return true;
        },
        deleteProperty: (_t, prop) => {
          this.removeAttribute(`data-${camelToKebab(String(prop))}`);
          return true;
        },
        ownKeys: () =>
          [...this._attributes.keys()]
            .filter((key) => key.startsWith('data-'))
            .map((key) => kebabToCamel(key.slice(5))),
        getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }),
      },
    );
    this.classList = {
      add: (...names) => {
        for (const name of names) this._classSet.add(name);
        this._syncClassAttribute();
      },
      remove: (...names) => {
        for (const name of names) this._classSet.delete(name);
        this._syncClassAttribute();
      },
      toggle: (name, force) => {
        const on = force === undefined ? !this._classSet.has(name) : Boolean(force);
        if (on) this._classSet.add(name);
        else this._classSet.delete(name);
        this._syncClassAttribute();
        return on;
      },
      contains: (name) => this._classSet.has(name),
    };
    this._clientWidth = 0;
    this._clientHeight = 0;
    this.width = 0;
    this.height = 0;
  }
  _syncClassAttribute() {
    this._attributes.set('class', [...this._classSet].join(' '));
  }
  get id() {
    return this._attributes.get('id') || '';
  }
  set id(value) {
    this.setAttribute('id', value);
  }
  get className() {
    return this._attributes.get('class') || '';
  }
  set className(value) {
    this._classSet = new Set(String(value).split(/\s+/).filter(Boolean));
    this._syncClassAttribute();
  }
  getAttribute(name) {
    const key = String(name).toLowerCase();
    return this._attributes.has(key) ? this._attributes.get(key) : null;
  }
  setAttribute(name, value) {
    const key = String(name).toLowerCase();
    const str = String(value);
    this._attributes.set(key, str);
    if (key === 'class') {
      this._classSet = new Set(str.split(/\s+/).filter(Boolean));
    }
  }
  removeAttribute(name) {
    const key = String(name).toLowerCase();
    this._attributes.delete(key);
    if (key === 'class') this._classSet.clear();
  }
  hasAttribute(name) {
    return this._attributes.has(String(name).toLowerCase());
  }
  appendChild(child) {
    child.parentNode = this;
    this.children.push(child);
    return child;
  }
  removeChild(child) {
    const index = this.children.indexOf(child);
    if (index >= 0) this.children.splice(index, 1);
    child.parentNode = null;
    return child;
  }
  get firstChild() {
    return this.children[0] || null;
  }
  get textContent() {
    let text = this._ownText.join('');
    for (const child of this.children) text += child.textContent;
    return text;
  }
  set textContent(value) {
    this._ownText = [String(value)];
    this.children.length = 0;
  }
  get innerText() {
    return this.textContent;
  }
  set innerText(value) {
    this.textContent = value;
  }
  get clientWidth() {
    return this._clientWidth || this.width || 1280;
  }
  get clientHeight() {
    return this._clientHeight || this.height || 800;
  }
  get scrollWidth() {
    return this.clientWidth;
  }
  getBoundingClientRect() {
    return {
      left: 0,
      top: 0,
      width: this.clientWidth,
      height: this.clientHeight,
      right: this.clientWidth,
      bottom: this.clientHeight,
      x: 0,
      y: 0,
    };
  }
  getRootNode() {
    return this.ownerDocument;
  }
  contains(node) {
    let current = node;
    while (current) {
      if (current === this) return true;
      current = current.parentNode;
    }
    return false;
  }
  focus() {}
  blur() {}
  setPointerCapture() {}
  releasePointerCapture() {}
  scrollIntoView() {}
  matches(selector) {
    return matchesSelector(this, selector);
  }
  querySelector(selector) {
    return this.querySelectorAll(selector)[0] || null;
  }
  querySelectorAll(selector) {
    const out = [];
    const selectors = String(selector).split(',').map((s) => s.trim()).filter(Boolean);
    const walk = (node) => {
      for (const child of node.children) {
        if (selectors.some((sel) => matchesSelector(child, sel))) out.push(child);
        walk(child);
      }
    };
    walk(this);
    return out;
  }
  click() {
    this.dispatchEvent(new FakeEvent('click', { bubbles: true, cancelable: true }));
  }
}

function createStyle() {
  const props = new Map();
  return {
    setProperty(name, value) {
      props.set(name, String(value));
    },
    getPropertyValue(name) {
      return props.get(name) || '';
    },
    removeProperty(name) {
      props.delete(name);
    },
    _props: props,
  };
}

function matchesSelector(element, selector) {
  if (!(element instanceof FakeElement)) return false;
  let rest = selector.trim();
  if (!rest) return false;
  const tagMatch = rest.match(/^([a-zA-Z][a-zA-Z0-9-]*)/);
  if (tagMatch) {
    if (element.tagName !== tagMatch[1].toUpperCase()) return false;
    rest = rest.slice(tagMatch[0].length);
  }
  while (rest.length > 0) {
    let match = rest.match(/^#([\w-]+)/);
    if (match) {
      if (element.id !== match[1]) return false;
      rest = rest.slice(match[0].length);
      continue;
    }
    match = rest.match(/^\.([\w-]+)/);
    if (match) {
      if (!element.classList.contains(match[1])) return false;
      rest = rest.slice(match[0].length);
      continue;
    }
    match = rest.match(/^\[([\w:-]+)(?:="([^"]*)"|='([^']*)'|=([^\]]*))?\]/);
    if (match) {
      const name = match[1];
      const expected = match[2] ?? match[3] ?? match[4];
      const actual = element.getAttribute(name);
      if (expected === undefined) {
        if (actual === null) return false;
      } else if (actual !== expected) {
        return false;
      }
      rest = rest.slice(match[0].length);
      continue;
    }
    return false;
  }
  return true;
}

class FakeCanvas extends FakeElement {
  constructor(ownerDocument) {
    super('canvas', ownerDocument);
    this.width = 300;
    this.height = 150;
    this._gl = null;
    this.getContext = (type, attrs) => {
      if (NO_WEBGL) return null;
      if (type === 'webgl2' || type === 'webgl' || type === 'experimental-webgl') {
        if (!this._gl) this._gl = createFakeGL(this, attrs || {});
        return this._gl;
      }
      return null;
    };
  }
}

class FakeImage extends FakeElement {
  constructor(ownerDocument) {
    super('img', ownerDocument);
    this.complete = false;
    this.naturalWidth = 0;
    this.naturalHeight = 0;
    this.crossOrigin = null;
    this._src = '';
    this.decode = () => Promise.resolve();
  }
  get src() {
    return this._src;
  }
  set src(value) {
    this._src = String(value);
    this.complete = false;
    fetch(this._src)
      .then((response) => {
        if (!response.ok && response.status !== 0) {
          throw new Error(`image fetch failed: HTTP ${response.status}`);
        }
        return response.arrayBuffer();
      })
      .then((buffer) => {
        this.complete = true;
        this.width = 512;
        this.height = 512;
        this.naturalWidth = 512;
        this.naturalHeight = 512;
        this._byteLength = buffer.byteLength;
        queueMicrotask(() => this.dispatchEvent(new FakeEvent('load')));
      })
      .catch((error) => {
        this._error = error;
        queueMicrotask(() => this.dispatchEvent(new FakeEvent('error')));
      });
  }
  get onload() {
    return this._onload || null;
  }
  set onload(fn) {
    this._onload = fn;
  }
  get onerror() {
    return this._onerror || null;
  }
  set onerror(fn) {
    this._onerror = fn;
  }
}

class FakeDocument extends FakeEventTarget {
  constructor() {
    super();
    this.nodeType = 9;
    this.readyState = 'complete';
    this.location = { protocol: 'http:', search: SEARCH, href: `${BASE_URL}/solution/index.html${SEARCH}` };
    this.defaultView = null;
    this.documentElement = new FakeElement('html', this);
    this.documentElement._clientWidth = 1280;
    this.documentElement._clientHeight = 800;
    this.head = new FakeElement('head', this);
    this.body = new FakeElement('body', this);
    this.documentElement.appendChild(this.head);
    this.documentElement.appendChild(this.body);
    this._byId = new Map();
    this._idsDirty = true;
  }
  createElement(tag) {
    if (String(tag).toLowerCase() === 'canvas') return new FakeCanvas(this);
    if (String(tag).toLowerCase() === 'img') return new FakeImage(this);
    return new FakeElement(tag, this);
  }
  createElementNS(_ns, tag) {
    return this.createElement(tag);
  }
  createTextNode(text) {
    return { nodeType: 3, textContent: String(text), parentNode: null };
  }
  _reindex() {
    this._byId.clear();
    const walk = (node) => {
      if (node instanceof FakeElement) {
        if (node.id && !this._byId.has(node.id)) this._byId.set(node.id, node);
        for (const child of node.children) walk(child);
      }
    };
    walk(this.documentElement);
    this._idsDirty = false;
  }
  getElementById(id) {
    if (this._idsDirty) this._reindex();
    return this._byId.get(id) || null;
  }
  querySelector(selector) {
    return this.documentElement.querySelector(selector);
  }
  querySelectorAll(selector) {
    return this.documentElement.querySelectorAll(selector);
  }
  getElementsByTagName(tag) {
    const upper = String(tag).toUpperCase();
    return this.querySelectorAll(upper);
  }
  addEventListener(type, fn) {
    super.addEventListener(type, fn);
  }
}

function parseHtml(html, document) {
  const stack = [document.body];
  // Clear the placeholder body children before parsing the real <body>.
  document.body.children.length = 0;
  document.body._ownText = [];
  const tokenPattern = /<!--[\s\S]*?-->|<!doctype[^>]*>|<\/?[a-zA-Z][^>]*>|[^<]+/gi;
  let inBody = false;
  let skipRawUntil = null;
  const tokens = html.match(tokenPattern) || [];
  for (const token of tokens) {
    if (skipRawUntil) {
      if (token.toLowerCase().startsWith(`</${skipRawUntil}`)) {
        skipRawUntil = null;
      }
      continue;
    }
    if (token.startsWith('<!--') || token.toLowerCase().startsWith('<!doctype')) continue;
    if (token.startsWith('</')) {
      const tag = token.slice(2, -1).trim().split(/\s+/)[0].toLowerCase();
      if (stack.length > 1 && stack[stack.length - 1].tagName === tag.toUpperCase()) {
        stack.pop();
      }
      continue;
    }
    if (token.startsWith('<')) {
      const selfClosing = /\/>$/.test(token);
      const inner = token.replace(/^</, '').replace(/\/?>$/, '');
      const tagMatch = inner.match(/^([a-zA-Z][a-zA-Z0-9-]*)/);
      if (!tagMatch) continue;
      const tag = tagMatch[1].toLowerCase();
      const attrText = inner.slice(tagMatch[0].length);
      const attrs = {};
      const attrPattern = /([a-zA-Z_:][-a-zA-Z0-9_:.]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
      let attrMatch;
      while ((attrMatch = attrPattern.exec(attrText)) !== null) {
        attrs[attrMatch[1]] = attrMatch[2] ?? attrMatch[3] ?? attrMatch[4] ?? '';
      }
      if (tag === 'body') {
        inBody = true;
        for (const [name, value] of Object.entries(attrs)) document.body.setAttribute(name, value);
        stack.length = 1;
        stack[0] = document.body;
        continue;
      }
      if (tag === 'html' || tag === 'head') {
        if (tag === 'html') {
          for (const [name, value] of Object.entries(attrs)) document.documentElement.setAttribute(name, value);
        }
        continue;
      }
      if (!inBody && tag !== 'title' && tag !== 'meta' && tag !== 'link' && tag !== 'style' && tag !== 'script') {
        // head elements are not needed for the runtime DOM
      }
      if (!inBody) {
        if (tag === 'script' || tag === 'style') {
          if (!selfClosing) skipRawUntil = tag;
        }
        continue;
      }
      let element = document.createElement(tag);
      element.ownerDocument = document;
      for (const [name, value] of Object.entries(attrs)) element.setAttribute(name, value);
      const parent = stack[stack.length - 1];
      parent.appendChild(element);
      if (tag === 'option') element.setAttribute('aria-pressed', 'false');
      if (tag === 'script' && element.getAttribute('type') !== 'module') {
        // skip inline classic scripts (file:// guard etc.)
      }
      if (tag === 'script') {
        if (!selfClosing) skipRawUntil = 'script';
        // Only keep the element for structure; inline script contents never execute.
      }
      if (!VOID_TAGS.has(tag) && !selfClosing) stack.push(element);
      continue;
    }
    if (!inBody) continue;
    const text = token.replace(/\s+/g, ' ');
    if (text.trim() === '') continue;
    const parent = stack[stack.length - 1];
    parent._ownText.push(text);
  }
  // mark generated ids
  document._idsDirty = true;
}

// ---------------------------------------------------------------------------
// Fake WebGL2 context
// ---------------------------------------------------------------------------
const GL_CONSTANTS = new Map();
const GL_NAMES = new Map();
let nextConstant = 0x9000;
function glConstant(name) {
  if (!GL_CONSTANTS.has(name)) {
    const value = nextConstant++;
    GL_CONSTANTS.set(name, value);
    GL_NAMES.set(value, name);
  }
  return GL_CONSTANTS.get(name);
}

function createExtensionProxy() {
  return new Proxy(
    {},
    {
      get(_target, prop) {
        if (typeof prop !== 'string') return undefined;
        if (/^[A-Z0-9_]+$/.test(prop)) return glConstant(prop);
        return () => undefined;
      },
    },
  );
}

function createFakeGL(canvas, contextAttributes) {
  const extensionProxy = createExtensionProxy();
  const constants = new Proxy(
    {},
    {
      get(_target, prop) {
        if (typeof prop === 'string' && /^[A-Z0-9_]+$/.test(prop)) return glConstant(prop);
        return undefined;
      },
    },
  );

  const special = {
    canvas,
    drawingBufferWidth: 1280,
    drawingBufferHeight: 800,
    getContextAttributes: () => ({
      alpha: contextAttributes.alpha ?? false,
      antialias: contextAttributes.antialias ?? true,
      depth: true,
      stencil: true,
      premultipliedAlpha: true,
      preserveDrawingBuffer: false,
      powerPreference: 'default',
      failIfMajorPerformanceCaveat: false,
    }),
    getParameter(pname) {
      const name = GL_NAMES.get(pname);
      switch (name) {
        case 'VERSION':
          return 'WebGL 2.0 (headless-probe)';
        case 'SHADING_LANGUAGE_VERSION':
          return 'WebGL GLSL ES 3.00 (headless-probe)';
        case 'VENDOR':
        case 'RENDERER':
          return 'headless-probe';
        case 'MAX_TEXTURE_SIZE':
        case 'MAX_CUBE_MAP_TEXTURE_SIZE':
        case 'MAX_RENDERBUFFER_SIZE':
          return 16384;
        case 'MAX_SAMPLES':
          return 4;
        case 'MAX_TEXTURE_IMAGE_UNITS':
        case 'MAX_COMBINED_TEXTURE_IMAGE_UNITS':
        case 'MAX_VERTEX_TEXTURE_IMAGE_UNITS':
        case 'MAX_VERTEX_ATTRIBS':
        case 'MAX_TEXTURE_MAX_ANISOTROPY_EXT':
          return 16;
        case 'MAX_VERTEX_UNIFORM_VECTORS':
        case 'MAX_FRAGMENT_UNIFORM_VECTORS':
          return 1024;
        case 'MAX_VARYING_VECTORS':
          return 30;
        case 'MAX_VIEWPORT_DIMS':
        case 'SCISSOR_BOX':
        case 'VIEWPORT':
          return new Int32Array([0, 0, 1280, 800]);
        case 'ALIASED_LINE_WIDTH_RANGE':
          return new Float32Array([1, 1]);
        default:
          return 16;
      }
    },
    getShaderPrecisionFormat: () => ({ rangeMin: 127, rangeMax: 127, precision: 23 }),
    getExtension: () => extensionProxy,
    getSupportedExtensions: () => [],
    getError: () => 0,
    isContextLost: () => false,
    getShaderParameter: () => true,
    getProgramInfoLog: () => '',
    getShaderInfoLog: () => '',
    getShaderSource: () => '',
    getUniformLocation: () => ({}),
    getAttribLocation: () => 0,
    getActiveUniform: () => null,
    getActiveAttrib: () => null,
    getUniformBlockIndex: () => 0,
    getActiveUniformBlockParameter: () => 0,
    getActiveUniformBlockName: () => '',
    checkFramebufferStatus: () => glConstant('FRAMEBUFFER_COMPLETE'),
    isEnabled: () => false,
    getUniformIndices: () => [],
    getActiveUniforms: () => [],
    createShader: () => ({}),
    createProgram: () => ({}),
    createBuffer: () => ({}),
    createTexture: () => ({}),
    createFramebuffer: () => ({}),
    createRenderbuffer: () => ({}),
    createVertexArray: () => ({}),
    createQuery: () => ({}),
    createSampler: () => ({}),
    createTransformFeedback: () => ({}),
    getProgramParameter: (program, pname) => {
      const name = GL_NAMES.get(pname);
      if (name === 'ACTIVE_UNIFORMS' || name === 'ACTIVE_ATTRIBUTES' || name === 'ACTIVE_UNIFORM_BLOCKS') {
        return 0;
      }
      return true;
    },
  };
  // Ensure GL_CONSTANTS exist for names referenced eagerly by Three.
  for (const name of [
    'FRAMEBUFFER_COMPLETE', 'LINK_STATUS', 'COMPILE_STATUS', 'ACTIVE_UNIFORMS', 'ACTIVE_ATTRIBUTES',
  ]) {
    glConstant(name);
  }

  const noopCache = new Map();
  const proxy = new Proxy(constants, {
    get(_target, prop) {
      if (prop === 'constructor') return WebGL2RenderingContext;
      if (typeof prop === 'symbol' || prop === 'then') return undefined;
      if (Object.prototype.hasOwnProperty.call(special, prop)) return special[prop];
      if (/^[A-Z0-9_]+$/.test(prop)) return glConstant(prop);
      if (!noopCache.has(prop)) noopCache.set(prop, () => undefined);
      return noopCache.get(prop);
    },
    set(_target, prop, value) {
      special[prop] = value;
      return true;
    },
    has() {
      return true;
    },
  });
  // constructor.name must be exactly "WebGL2RenderingContext" for Three r160.
  return proxy;
}

// ---------------------------------------------------------------------------
// Global environment setup
// ---------------------------------------------------------------------------
class WebGL2RenderingContext {}
class WebGLRenderingContext {}

const fakeDocument = new FakeDocument();
const fakeHTML = await (await fetch(`${BASE_URL}/solution/index.html`)).text();
parseHtml(fakeHTML, fakeDocument);

// Parse error checks on the raw HTML document.
const htmlChecks = {
  title: (fakeHTML.match(/<title>([^<]*)<\/title>/) || [])[1] || '',
  hasCanvas: fakeDocument.getElementById('scene-canvas') !== null,
  materialButtons: fakeDocument.querySelectorAll('[data-material]').length,
  colorButtons: fakeDocument.querySelectorAll('[data-color]').length,
  hasErrorPanel: fakeDocument.getElementById('error-panel') !== null,
  hasLoading: fakeDocument.getElementById('loading') !== null,
  hasHud: fakeDocument.getElementById('hud') !== null,
};

const rafTimers = new Set();
let rafCounter = 1;
const fakeWindow = new FakeEventTarget();
fakeWindow.window = fakeWindow;
fakeWindow.self = fakeWindow;
fakeWindow.document = fakeDocument;
fakeWindow.location = fakeDocument.location;
fakeWindow.navigator = { userAgent: 'headless-probe', platform: 'linux', maxTouchPoints: 0 };
fakeWindow.innerWidth = 1280;
fakeWindow.innerHeight = 800;
fakeWindow.devicePixelRatio = 1;
fakeWindow.matchMedia = (media) => ({
  media,
  matches: false,
  addEventListener() {},
  removeEventListener() {},
  addListener() {},
  removeListener() {},
});
fakeWindow.requestAnimationFrame = (callback) => {
  const id = rafCounter++;
  const timer = setTimeout(() => {
    rafTimers.delete(id);
    callback(performance.now());
  }, 16);
  rafTimers.add(id);
  return id;
};
fakeWindow.cancelAnimationFrame = (id) => {
  const timer = rafTimers.get ? null : null;
  clearTimeout(timer);
  rafTimers.delete(id);
};
fakeWindow.setTimeout = setTimeout.bind(globalThis);
fakeWindow.clearTimeout = clearTimeout.bind(globalThis);
fakeWindow.performance = performance;
fakeWindow.CustomEvent = FakeCustomEvent;
fakeWindow.Event = FakeEvent;
fakeDocument.defaultView = fakeWindow;

globalThis.window = fakeWindow;
globalThis.self = fakeWindow;
globalThis.document = fakeDocument;
try {
  Object.defineProperty(globalThis, 'location', { value: fakeDocument.location, configurable: true });
} catch {
  /* non-configurable in some runtimes; window.location still set */
}
try {
  Object.defineProperty(globalThis, 'navigator', { value: fakeWindow.navigator, configurable: true });
} catch {
  /* non-configurable in some runtimes; window.navigator still set */
}
globalThis.CustomEvent = FakeCustomEvent;
globalThis.Event = FakeEvent;
globalThis.ProgressEvent = FakeProgressEvent;
globalThis.WebGL2RenderingContext = WebGL2RenderingContext;
globalThis.WebGLRenderingContext = WebGLRenderingContext;
globalThis.HTMLCanvasElement = FakeCanvas;
globalThis.HTMLImageElement = FakeImage;
globalThis.HTMLElement = FakeElement;
globalThis.requestAnimationFrame = fakeWindow.requestAnimationFrame;
globalThis.cancelAnimationFrame = fakeWindow.cancelAnimationFrame;
globalThis.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};
globalThis.__SHOWCASE_ASSET_OVERRIDES__ = {
  model: `${BASE_URL}/assets/product-model.glb`,
  texture: `${BASE_URL}/assets/texture-diffuse.png`,
};

// Map browser import-map specifiers to the vendored Three.js files.
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === 'three') {
      return {
        url: pathToFileURL(path.join(SOLUTION_DIR, 'vendor/three.module.min.js')).href,
        shortCircuit: true,
      };
    }
    if (specifier.startsWith('three/addons/')) {
      const rel = specifier.slice('three/addons/'.length);
      return {
        url: pathToFileURL(path.join(SOLUTION_DIR, 'vendor/addons', rel)).href,
        shortCircuit: true,
      };
    }
    return nextResolve(specifier, context);
  },
});

// Capture console noise so it does not corrupt the JSON result line.
const consoleMessages = [];
const originalWarn = console.warn;
const originalError = console.error;
console.warn = (...args) => consoleMessages.push(`warn: ${args.join(' ')}`);
console.error = (...args) => consoleMessages.push(`error: ${args.join(' ')}`);

const failures = [];
function check(condition, message) {
  if (!condition) failures.push(message);
}
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
function closeTo(a, b, epsilon = 1e-3) {
  return Math.abs(a - b) <= epsilon;
}
function vectorCloseTo(a, b, epsilon = 1e-4) {
  return Array.isArray(a) && Array.isArray(b) && a.length === b.length &&
    a.every((value, index) => closeTo(value, b[index], epsilon));
}

let state = null;
let errorPanel = null;
try {
  await import(pathToFileURL(path.join(SOLUTION_DIR, 'main.js')).href);

  const deadline = Date.now() + TIMEOUT_MS;
  while (Date.now() < deadline) {
    const current = globalThis.window.__showcase.getState();
    if (current.ready || current.failed) break;
    await sleep(25);
  }
  // Let a few animation frames accumulate before sampling metrics.
  await sleep(120);
  state = globalThis.window.__showcase.getState();
  const config = globalThis.window.__showcase.config;
  const document = fakeDocument;

  if (NO_WEBGL) {
    check(state.failed === true, 'no-webgl: state.failed should be true');
    check(state.webgl === false, 'no-webgl: state.webgl should be false');
    check(state.ui.bodyState === 'error', `no-webgl: body state ${state.ui.bodyState} != error`);
    check(state.ui.errorPanelVisible === true, 'no-webgl: error panel should be visible');
    check(state.ui.loadingHidden === true, 'no-webgl: loading overlay should be hidden');
    check(state.ui.errorMessage.includes('WebGL'), `no-webgl: error message lacks WebGL: ${state.ui.errorMessage}`);
    check(state.handlersBound.materialButtons === true, 'no-webgl: material handlers should still bind');
    check(state.handlersBound.errorListeners === true, 'no-webgl: error listeners should be bound');
    check(state.ui.bodyState !== undefined, 'no-webgl: body state missing');
  } else {
    check(state.ready === true, 'page did not reach ready state');
    check(state.failed === false, 'unexpected error state');
    check(state.webgl === true, 'WebGL context was not created');
    check(state.modelLoaded === true, 'model not loaded');
    check(state.textureLoaded === true, 'texture not loaded');
    check(state.ui.bodyState === 'ready', `body state ${state.ui.bodyState} != ready`);
    check(state.ui.loadingHidden === true, 'loading overlay should hide after first frame');

    const requiredNodes = ['Base', 'BaseTrim', 'Switch', 'Stem', 'Joint', 'Arm', 'ArmJoint', 'Shade', 'Bulb'];
    for (const name of requiredNodes) {
      check(state.modelNodes.includes(name), `model missing node: ${name}`);
    }
    check(state.modelNodes.length >= 7, `modelNodes length ${state.modelNodes.length} < 7`);

    for (const key of [
      'materialButtons', 'colorButtons', 'resetButton', 'orbitControls',
      'keyboard', 'resize', 'errorListeners',
    ]) {
      check(state.handlersBound[key] === true, `handler not bound: ${key}`);
    }
    check(htmlChecks.materialButtons === 3, `expected 3 material buttons, got ${htmlChecks.materialButtons}`);
    check(htmlChecks.colorButtons === 3, `expected 3 color buttons, got ${htmlChecks.colorButtons}`);
    check(state.controls !== null, 'OrbitControls missing');
    check(state.controls.enabled === true, 'OrbitControls disabled');
    check(state.controls.damping === true, 'OrbitControls damping off');
    check(state.controls.minDistance === config.camera.minDistance, 'minDistance mismatch');
    check(state.controls.maxDistance === config.camera.maxDistance, 'maxDistance mismatch');
    check(vectorCloseTo(state.controls.target, config.camera.target, 1e-3), 'controls target mismatch');
    check(state.layout === 'wide', `layout ${state.layout} != wide at 1280`);

    // Initial selection honours defaults / URL query overrides.
    check(state.material === EXPECT_MATERIAL, `initial material ${state.material} != ${EXPECT_MATERIAL}`);
    check(state.color === EXPECT_COLOR, `initial color ${state.color} != ${EXPECT_COLOR}`);
    check(
      state.ui.materialPressed.length === 1 && state.ui.materialPressed[0] === EXPECT_MATERIAL,
      `aria-pressed material=${JSON.stringify(state.ui.materialPressed)}`,
    );
    check(
      state.ui.colorPressed.length === 1 && state.ui.colorPressed[0] === EXPECT_COLOR,
      `aria-pressed color=${JSON.stringify(state.ui.colorPressed)}`,
    );

    // Material button clicks update state, aria-pressed and status text.
    for (const id of ['metal', 'walnut', 'matte']) {
      document.querySelector(`button[data-material="${id}"]`).click();
      const after = globalThis.window.__showcase.getState();
      check(after.material === id, `material click ${id} -> ${after.material}`);
      check(
        after.ui.materialPressed.length === 1 && after.ui.materialPressed[0] === id,
        `material aria-pressed after ${id}: ${JSON.stringify(after.ui.materialPressed)}`,
      );
      check(after.ui.status.includes(config.materials[id].label), `status lacks ${config.materials[id].label}`);
      check(after.ui.bodyState === 'ready', 'body state changed during material switch');
    }

    // Color button clicks update state, CSS variable and status text.
    for (const id of ['neutral', 'cool', 'warm']) {
      document.querySelector(`button[data-color="${id}"]`).click();
      const after = globalThis.window.__showcase.getState();
      check(after.color === id, `color click ${id} -> ${after.color}`);
      check(
        after.ui.colorPressed.length === 1 && after.ui.colorPressed[0] === id,
        `color aria-pressed after ${id}: ${JSON.stringify(after.ui.colorPressed)}`,
      );
      check(after.ui.status.includes(config.colors[id].label), `status lacks ${config.colors[id].label}`);
      const glow = document.documentElement.style.getPropertyValue('--glow-color');
      check(glow === config.colors[id].cssVar, `--glow-color ${glow} != ${config.colors[id].cssVar}`);
    }

    // Keyboard rotate + R reset.
    const canvas = document.getElementById('scene-canvas');
    const before = globalThis.window.__showcase.getState().camera.position.slice();
    canvas.dispatchEvent(new FakeEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }));
    const rotated = globalThis.window.__showcase.getState().camera.position;
    check(!vectorCloseTo(before, rotated, 1e-4), 'ArrowRight did not change camera position');
    canvas.dispatchEvent(new FakeEvent('keydown', { key: 'r', bubbles: true, cancelable: true }));
    const reset = globalThis.window.__showcase.getState();
    check(vectorCloseTo(reset.camera.position, config.camera.position, 1e-4), 'R reset did not restore camera');
    check(vectorCloseTo(reset.controls.target, config.camera.target, 1e-4), 'R reset changed target');

    // Reset button and programmatic API.
    document.getElementById('reset-view').click();
    const afterResetButton = globalThis.window.__showcase.getState();
    check(vectorCloseTo(afterResetButton.camera.position, config.camera.position, 1e-4), 'reset button failed');
    check(globalThis.window.__showcase.setMaterial('metal') === true, 'API setMaterial(metal) returned false');
    check(globalThis.window.__showcase.setColor('cool') === true, 'API setColor(cool) returned false');
    check(globalThis.window.__showcase.setMaterial('does-not-exist') === false, 'unknown material should be rejected');
    check(globalThis.window.__showcase.setColor('does-not-exist') === false, 'unknown color should be rejected');

    const finalState = globalThis.window.__showcase.getState();
    const metrics = finalState.metrics;
    check(Number.isFinite(metrics.firstFrameMs) && metrics.firstFrameMs >= 0, 'firstFrameMs invalid');
    check(Number.isFinite(metrics.fpsP95) && metrics.fpsP95 > 0, `fpsP95 invalid: ${metrics.fpsP95}`);
    check(metrics.errors === 0, `unexpected errors: ${metrics.errors}`);
    check(metrics.interactions >= 13, `interactions counted ${metrics.interactions} < 13`);
    check(metrics.errorRate === 0, `errorRate ${metrics.errorRate} != 0`);
    check(metrics.evaluation.firstFramePass === true, 'firstFrame budget failed in probe');
    check(metrics.evaluation.fpsPass === true, 'fps threshold failed in probe');
    check(metrics.evaluation.errorRatePass === true, 'errorRate threshold failed in probe');
    check(typeof htmlChecks.title === 'string' && htmlChecks.title.includes('HALO 01'), 'title lacks HALO 01');
    check(htmlChecks.hasCanvas && htmlChecks.hasErrorPanel && htmlChecks.hasLoading && htmlChecks.hasHud, 'missing DOM nodes');
  }
} catch (error) {
  failures.push(`uncaught exception: ${error && error.stack ? error.stack : String(error)}`);
  try {
    state = globalThis.window.__showcase ? globalThis.window.__showcase.getState() : null;
  } catch {
    state = null;
  }
}

console.warn = originalWarn;
console.error = originalError;

const result = {
  ok: failures.length === 0,
  mode: NO_WEBGL ? 'no-webgl' : 'webgl',
  search: SEARCH,
  baseUrl: BASE_URL,
  failures,
  htmlChecks,
  state,
  consoleMessages,
};
for (const id of rafTimers) clearTimeout(id);
if (!QUIET) {
  process.stdout.write(`PROBE_RESULT ${JSON.stringify(result)}\n`);
} else if (!result.ok) {
  process.stdout.write(`PROBE_FAIL ${JSON.stringify(result)}\n`);
}
process.exit(result.ok ? 0 : 1);
