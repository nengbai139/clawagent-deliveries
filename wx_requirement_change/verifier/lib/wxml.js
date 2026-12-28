'use strict';

const fs = require('fs');

const VOID_TAGS = new Set(['import', 'include', 'wxs']);
const EXPR_CACHE = new Map();
const AST_CACHE = new Map();

function findTagEnd(source, start) {
  let quote = null;
  for (let i = start; i < source.length; i++) {
    const ch = source[i];
    if (quote) {
      if (ch === quote) {
        quote = null;
      }
    } else if (ch === '"' || ch === "'") {
      quote = ch;
    } else if (ch === '>') {
      return i;
    }
  }
  return -1;
}

function parseAttributes(text) {
  const attrs = {};
  const re = /([^\s=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
  let m;
  while ((m = re.exec(text)) !== null) {
    const key = m[1];
    if (m[2] !== undefined) {
      attrs[key] = m[2];
    } else if (m[3] !== undefined) {
      attrs[key] = m[3];
    } else if (m[4] !== undefined) {
      attrs[key] = m[4];
    } else {
      attrs[key] = true;
    }
  }
  return attrs;
}

function parseWxml(source) {
  const root = { type: 'root', tag: '#root', attrs: {}, children: [] };
  const stack = [root];
  let i = 0;
  function addText(text) {
    if (text) {
      stack[stack.length - 1].children.push({ type: 'text', value: text });
    }
  }
  while (i < source.length) {
    const lt = source.indexOf('<', i);
    if (lt === -1) {
      addText(source.slice(i));
      break;
    }
    if (lt > i) {
      addText(source.slice(i, lt));
    }
    if (source.startsWith('<!--', lt)) {
      const end = source.indexOf('-->', lt + 4);
      i = end === -1 ? source.length : end + 3;
      continue;
    }
    const gt = findTagEnd(source, lt + 1);
    if (gt === -1) {
      addText(source.slice(lt));
      break;
    }
    const raw = source.slice(lt + 1, gt).trim();
    i = gt + 1;
    if (!raw) {
      continue;
    }
    if (raw.startsWith('/')) {
      const name = raw.slice(1).trim();
      while (stack.length > 1 && stack[stack.length - 1].tag !== name) {
        stack.pop();
      }
      if (stack.length > 1) {
        stack.pop();
      }
      continue;
    }
    const selfClosing = raw.endsWith('/');
    const body = selfClosing ? raw.slice(0, -1).trim() : raw;
    const m = /^([A-Za-z0-9_:-]+)([\s\S]*)$/.exec(body);
    if (!m) {
      continue;
    }
    const tag = m[1];
    const node = {
      type: 'element',
      tag: tag,
      attrs: parseAttributes(m[2]),
      children: []
    };
    stack[stack.length - 1].children.push(node);
    if (!selfClosing && !VOID_TAGS.has(tag)) {
      stack.push(node);
    }
  }
  return root;
}

function compileExpression(expr) {
  let fn = EXPR_CACHE.get(expr);
  if (fn) {
    return fn;
  }
  try {
    // eslint-disable-next-line no-new-func
    fn = new Function('__ctx', 'with (__ctx) { return (' + expr + '); }');
  } catch (err) {
    fn = function () { return undefined; };
  }
  EXPR_CACHE.set(expr, fn);
  return fn;
}

function evaluateExpression(expr, ctx) {
  try {
    return compileExpression(expr)(ctx);
  } catch (err) {
    return undefined;
  }
}

function interpolate(text, ctx) {
  return String(text).replace(/\{\{([\s\S]*?)\}\}/g, function (all, expr) {
    const value = evaluateExpression(expr, ctx);
    if (value === undefined || value === null) {
      return '';
    }
    if (typeof value === 'object') {
      try {
        return JSON.stringify(value);
      } catch (err) {
        return String(value);
      }
    }
    return String(value);
  });
}

function evaluateAttribute(raw, ctx) {
  if (raw === undefined) {
    return undefined;
  }
  if (typeof raw !== 'string') {
    return raw;
  }
  const trimmed = raw.trim();
  if (trimmed.startsWith('{{') && trimmed.endsWith('}}')) {
    const inner = trimmed.slice(2, -2);
    if (!inner.includes('{{') && !inner.includes('}}')) {
      return evaluateExpression(inner, ctx);
    }
  }
  return interpolate(raw, ctx);
}

function attributeText(raw, ctx) {
  if (raw === true) {
    return true;
  }
  return interpolate(raw, ctx);
}

function makeRenderNode(tag, attrs) {
  return {
    tag: tag,
    attrs: attrs,
    dataset: {},
    segments: [],
    children: []
  };
}

function appendText(parent, text) {
  if (text) {
    parent.segments.push({ type: 'text', value: text });
  }
}

function appendNode(parent, node) {
  parent.segments.push({ type: 'node', value: node });
  parent.children.push(node);
}

function datasetKey(attrName) {
  return attrName.slice(5).replace(/-([a-zA-Z0-9])/g, function (all, ch) {
    return ch.toUpperCase();
  });
}

function toIterable(value) {
  if (Array.isArray(value)) {
    return value;
  }
  if (value && typeof value === 'object') {
    return Object.keys(value).map(function (key) { return value[key]; });
  }
  return [];
}

function renderChildren(children, ctx, parent) {
  let lastIf = null;
  for (const child of children) {
    if (child.type === 'text') {
      appendText(parent, interpolate(child.value, ctx));
      if (child.value.trim() !== '') {
        lastIf = null;
      }
      continue;
    }
    if (child.type !== 'element') {
      continue;
    }
    const attrs = child.attrs;
    const hasFor = attrs['wx:for'] !== undefined;
    const hasIf = attrs['wx:if'] !== undefined;
    const hasElif = attrs['wx:elif'] !== undefined;
    const hasElse = attrs['wx:else'] !== undefined;

    if (hasFor) {
      const list = toIterable(evaluateAttribute(attrs['wx:for'], ctx));
      const itemName = typeof attrs['wx:for-item'] === 'string' ? attrs['wx:for-item'] : 'item';
      const indexName = typeof attrs['wx:for-index'] === 'string' ? attrs['wx:for-index'] : 'index';
      for (let index = 0; index < list.length; index++) {
        const iterCtx = Object.create(ctx);
        iterCtx[itemName] = list[index];
        iterCtx[indexName] = index;
        if (hasIf && !evaluateAttribute(attrs['wx:if'], iterCtx)) {
          continue;
        }
        renderElement(child, iterCtx, parent);
      }
      lastIf = null;
      continue;
    }

    if (hasIf) {
      const condition = Boolean(evaluateAttribute(attrs['wx:if'], ctx));
      lastIf = condition;
      if (condition) {
        renderElement(child, ctx, parent);
      }
      continue;
    }
    if (hasElif) {
      if (lastIf === false) {
        const condition = Boolean(evaluateAttribute(attrs['wx:elif'], ctx));
        if (condition) {
          renderElement(child, ctx, parent);
          lastIf = true;
        }
      }
      continue;
    }
    if (hasElse) {
      if (lastIf === false) {
        renderElement(child, ctx, parent);
      }
      lastIf = null;
      continue;
    }
    renderElement(child, ctx, parent);
    lastIf = null;
  }
}

const DIRECTIVES = new Set(['wx:for', 'wx:for-item', 'wx:for-index', 'wx:key', 'wx:if', 'wx:elif', 'wx:else']);

function renderElement(element, ctx, parent) {
  const tag = element.tag;
  if (tag === 'block') {
    renderChildren(element.children, ctx, parent);
    return;
  }
  if (tag === 'wxs' || tag === 'import' || tag === 'include') {
    return;
  }
  const evaluatedAttrs = {};
  for (const key of Object.keys(element.attrs)) {
    if (DIRECTIVES.has(key)) {
      continue;
    }
    const raw = element.attrs[key];
    if (key.startsWith('data-')) {
      evaluatedAttrs[key] = evaluateAttribute(raw, ctx);
    } else if (key.startsWith('bind') || key.startsWith('catch')) {
      evaluatedAttrs[key] = attributeText(raw, ctx);
    } else {
      evaluatedAttrs[key] = evaluateAttribute(raw, ctx);
    }
  }
  const node = makeRenderNode(tag, evaluatedAttrs);
  for (const key of Object.keys(evaluatedAttrs)) {
    if (key.startsWith('data-')) {
      node.dataset[datasetKey(key)] = evaluatedAttrs[key];
    }
  }
  appendNode(parent, node);
  renderChildren(element.children, ctx, node);
}

function nodeText(node) {
  let out = '';
  for (const segment of node.segments) {
    if (segment.type === 'text') {
      out += segment.value;
    } else {
      out += nodeText(segment.value);
    }
  }
  return out;
}

const TAP_ATTRS = ['bindtap', 'catchtap', 'bind:tap', 'catch:tap'];

function collectTaps(node, list) {
  for (const child of node.children) {
    let handlerAttr = null;
    for (const key of TAP_ATTRS) {
      if (child.attrs[key] !== undefined) {
        handlerAttr = key;
        break;
      }
    }
    if (handlerAttr || child.tag === 'navigator') {
      const text = nodeText(child);
      list.push({
        tag: child.tag,
        handler: handlerAttr ? String(child.attrs[handlerAttr]) : null,
        handlerAttr: handlerAttr,
        url: child.attrs.url,
        openType: child.attrs['open-type'],
        dataset: child.dataset,
        attrs: child.attrs,
        text: text,
        compact: text.replace(/\s+/g, '')
      });
    }
    collectTaps(child, list);
  }
}

function loadAst(file) {
  let ast = AST_CACHE.get(file);
  if (!ast) {
    ast = parseWxml(fs.readFileSync(file, 'utf8'));
    AST_CACHE.set(file, ast);
  }
  return ast;
}

function collectLines(node, out) {
  for (const segment of node.segments) {
    if (segment.type === 'text') {
      const trimmed = segment.value.replace(/\s+/g, ' ').trim();
      if (trimmed) {
        out.push(trimmed);
      }
    } else {
      collectLines(segment.value, out);
    }
  }
}

function collectNodes(node, out) {
  for (const child of node.children) {
    const text = nodeText(child);
    const lines = [];
    collectLines(child, lines);
    out.push({
      tag: child.tag,
      attrs: child.attrs,
      dataset: child.dataset,
      text: text,
      compact: text.replace(/\s+/g, ''),
      lines: lines
    });
    collectNodes(child, out);
  }
}

function renderFile(file, data) {
  const ast = loadAst(file);
  const ctx = Object.assign(Object.create(null), data || {});
  const root = makeRenderNode('#root', {});
  renderChildren(ast.children, ctx, root);
  const taps = [];
  collectTaps(root, taps);
  const lines = [];
  collectLines(root, lines);
  const nodes = [];
  collectNodes(root, nodes);
  const text = nodeText(root);
  return {
    root: root,
    text: text,
    compact: text.replace(/\s+/g, ''),
    lines: lines,
    nodes: nodes,
    taps: taps
  };
}

module.exports = {
  parseWxml: parseWxml,
  renderFile: renderFile
};
