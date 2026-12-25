#!/usr/bin/env node
/* DOM 交互/渲染行为检查：用内置的极简 DOM 替身模拟三个页面，不依赖 jsdom 或浏览器。
 * 运行：node scripts/check_dom.js
 */
"use strict";

const assert = require("node:assert/strict");
const data = require("../solution/js/data.js");
const portal = require("../solution/js/portal.js");

let checks = 0;
function ok(condition, message) {
  assert.ok(condition, message);
  checks += 1;
}
function eq(actual, expected, message) {
  assert.deepEqual(actual, expected, message);
  checks += 1;
}
function includes(actual, needle, message) {
  assert.ok(String(actual).includes(needle), message + " (got: " + actual + ")");
  checks += 1;
}
function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

class FakeElement {
  constructor(doc, tag) {
    this.ownerDocument = doc;
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.attributes = {};
    this.listeners = {};
    this.className = "";
    this.id = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.href = "";
    this._text = "";
  }
  get textContent() {
    if (this.children.length > 0) {
      return this.children.map((child) => child.textContent).join("");
    }
    return this._text;
  }
  set textContent(value) {
    this.children = [];
    this._text = String(value === null || value === undefined ? "" : value);
  }
  appendChild(child) {
    this.children.push(child);
    child.parentNode = this;
    return child;
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name === "id") {
      this.id = String(value);
      this.ownerDocument._register(this);
    }
    if (name === "class") {
      this.className = String(value);
    }
    if (name === "href") {
      this.href = String(value);
    }
  }
  getAttribute(name) {
    if (name === "id") {
      return this.id || null;
    }
    if (name === "class") {
      return this.className || null;
    }
    return Object.prototype.hasOwnProperty.call(this.attributes, name) ? this.attributes[name] : null;
  }
  removeAttribute(name) {
    delete this.attributes[name];
  }
  addEventListener(type, handler) {
    if (!this.listeners[type]) {
      this.listeners[type] = [];
    }
    this.listeners[type].push(handler);
  }
  removeEventListener(type, handler) {
    if (!this.listeners[type]) {
      return;
    }
    this.listeners[type] = this.listeners[type].filter((fn) => fn !== handler);
  }
  dispatch(type) {
    const event = {
      type,
      target: this,
      defaultPrevented: false,
      preventDefault() {
        this.defaultPrevented = true;
      }
    };
    const handlers = (this.listeners[type] || []).slice();
    handlers.forEach((handler) => handler(event));
    return event;
  }
}

class FakeWindow {
  constructor(search, pathname) {
    this.location = { search: search || "", pathname: pathname || "/index.html" };
    this.timers = [];
    this.nextTimerId = 1;
    this.history = {
      lastUrl: null,
      replaceState: (_state, _title, url) => {
        this.history.lastUrl = url;
      }
    };
  }
  setTimeout(fn, ms) {
    const id = this.nextTimerId;
    this.nextTimerId += 1;
    this.timers.push({ id, fn, ms, cancelled: false });
    return id;
  }
  clearTimeout(id) {
    const found = this.timers.find((timer) => timer.id === id);
    if (found) {
      found.cancelled = true;
    }
  }
  pendingTimers() {
    return this.timers.filter((timer) => !timer.cancelled);
  }
  flushTimers() {
    const list = this.timers.splice(0);
    list.forEach((timer) => {
      if (!timer.cancelled) {
        timer.fn();
      }
    });
  }
}

class FakeDocument {
  constructor(page, search, pathname) {
    this._elements = new Map();
    this.body = new FakeElement(this, "body");
    this.body.setAttribute("data-page", page);
    this.title = "";
    this.readyState = "complete";
    this.defaultView = new FakeWindow(search, pathname);
    this.location = this.defaultView.location;
    this.history = this.defaultView.history;
  }
  createElement(tag) {
    return new FakeElement(this, tag);
  }
  _register(element) {
    if (element.id) {
      this._elements.set(element.id, element);
    }
  }
  add(id, tag, options) {
    const el = this.createElement(tag || "div");
    el.id = id;
    this._elements.set(id, el);
    this.body.appendChild(el);
    if (options) {
      Object.assign(el, options);
    }
    return el;
  }
  getElementById(id) {
    return this._elements.get(id) || null;
  }
  addEventListener() {}
}

function buildListDoc(search, configOverride) {
  const doc = new FakeDocument("list", search || "", "/list.html");
  doc.add("search-input", "input");
  doc.add("search-form", "form");
  doc.add("category-filter", "select");
  doc.add("news-list", "div");
  doc.add("result-summary", "p");
  doc.add("empty-state", "div", { hidden: true });
  doc.add("empty-query", "p");
  doc.add("pagination", "nav");
  doc.add("prev-page", "button");
  doc.add("next-page", "button");
  doc.add("page-indicator", "span");
  doc.add("reset-filters", "button");
  doc.add("empty-reset", "button");
  doc.add("live-status", "p");
  const payload = clone(data);
  if (configOverride) {
    payload.config = Object.assign({}, payload.config, configOverride);
  }
  return { doc, payload, win: doc.defaultView };
}

function idsOf(element) {
  return element.children.map((child) => child.getAttribute("data-article-id"));
}

// ---------- 列表页：初始 URL 参数 + 分类筛选 ----------
{
  const { doc, payload, win } = buildListDoc("?category=tech");
  const controller = portal.initList(doc, payload, win);
  eq(doc.getElementById("search-input").value, "", "initial query empty");
  eq(doc.getElementById("category-filter").value, "tech", "category select synced from URL");
  eq(idsOf(doc.getElementById("news-list")), ["qh-001", "qh-007"], "tech filter renders 2 articles");
  eq(doc.getElementById("result-summary").textContent, "共 2 条结果，第 1 / 1 页", "summary text");
  eq(doc.getElementById("empty-state").hidden, true, "empty state hidden");
  eq(doc.getElementById("pagination").hidden, false, "pagination visible");
  eq(doc.getElementById("prev-page").disabled, true, "prev disabled on page 1");
  eq(doc.getElementById("next-page").disabled, true, "next disabled on single page");
  eq(doc.getElementById("page-indicator").textContent, "第 1 / 1 页", "page indicator");
  eq(doc.getElementById("live-status").textContent, "共 2 条结果", "live status announces count");
  eq(win.history.lastUrl, "/list.html?category=tech", "URL canonicalised");
  eq(controller.state.category, "tech", "controller state category");

  // 输入防抖：150ms 后才渲染
  const input = doc.getElementById("search-input");
  input.value = "红绿灯";
  input.dispatch("input");
  eq(idsOf(doc.getElementById("news-list")), ["qh-001", "qh-007"], "no render before debounce fires");
  const pending = win.pendingTimers();
  eq(pending.length, 1, "one debounce timer queued");
  eq(pending[0].ms, 150, "default debounce is 150ms");
  win.flushTimers();
  eq(idsOf(doc.getElementById("news-list")), ["qh-001"], "debounced query filters to qh-001");
  eq(doc.getElementById("result-summary").textContent, "共 1 条结果，第 1 / 1 页", "summary after search");
  includes(win.history.lastUrl, "q=%E7%BA%A2%E7%BB%BF%E7%81%AF", "query encoded in URL");
  includes(win.history.lastUrl, "category=tech", "category kept in URL");

  // 连续输入只保留最后一次
  input.value = "地铁";
  input.dispatch("input");
  input.value = "马拉松";
  input.dispatch("input");
  eq(win.pendingTimers().length, 1, "only latest debounce timer remains");
  win.flushTimers();
  eq(idsOf(doc.getElementById("news-list")), [], "tech + 马拉松 has no results");
  eq(doc.getElementById("result-summary").textContent, "共 0 条结果", "zero count summary");
  eq(doc.getElementById("empty-state").hidden, false, "empty state shown");
  eq(doc.getElementById("pagination").hidden, true, "pagination hidden when empty");
  eq(doc.getElementById("live-status").textContent, "无匹配新闻", "live status empty text");
  includes(doc.getElementById("empty-query").textContent, "马拉松", "empty state echoes query");
  eq(doc.getElementById("page-indicator").textContent, "第 1 / 1 页", "page indicator reset");
  controller.destroy();
}

// ---------- 列表页：重置 / 分页 / URL / 分类切换 / 提交 ----------
{
  const { doc, payload, win } = buildListDoc("");
  portal.initList(doc, payload, win);
  eq(idsOf(doc.getElementById("news-list")), ["qh-001", "qh-002", "qh-003", "qh-004", "qh-005", "qh-006"], "page 1 first 6");
  eq(doc.getElementById("result-summary").textContent, "共 12 条结果，第 1 / 2 页", "all summary");

  doc.getElementById("next-page").dispatch("click");
  eq(idsOf(doc.getElementById("news-list")), ["qh-007", "qh-008", "qh-009", "qh-010", "qh-011", "qh-012"], "page 2 second 6");
  eq(doc.getElementById("page-indicator").textContent, "第 2 / 2 页", "page indicator page 2");
  eq(doc.getElementById("prev-page").disabled, false, "prev enabled page 2");
  eq(doc.getElementById("next-page").disabled, true, "next disabled page 2");
  eq(win.history.lastUrl, "/list.html?page=2", "page in URL");
  doc.getElementById("prev-page").dispatch("click");
  eq(doc.getElementById("page-indicator").textContent, "第 1 / 2 页", "back to page 1");
  eq(win.history.lastUrl, "/list.html", "defaults removed from URL");

  // 分类切换重置到第 1 页
  doc.getElementById("next-page").dispatch("click");
  const select = doc.getElementById("category-filter");
  select.value = "health";
  select.dispatch("change");
  eq(idsOf(doc.getElementById("news-list")), ["qh-003", "qh-011"], "health category renders 2");
  eq(doc.getElementById("page-indicator").textContent, "第 1 / 1 页", "category change resets page");
  eq(win.history.lastUrl, "/list.html?category=health", "category in URL");

  // 提交立即生效（不经防抖）；先回到全部分类
  select.value = "all";
  select.dispatch("change");
  const input = doc.getElementById("search-input");
  input.value = "马拉松";
  const submitEvent = doc.getElementById("search-form").dispatch("submit");
  eq(submitEvent.defaultPrevented, true, "submit prevents default navigation");
  eq(idsOf(doc.getElementById("news-list")), ["qh-004"], "submit filters immediately");
  eq(win.pendingTimers().length, 0, "submit cancels pending debounce");
  includes(win.history.lastUrl, "q=%E9%A9%AC%E6%8B%89%E6%9D%BE", "submitted query in URL");

  // 重置按钮
  doc.getElementById("reset-filters").dispatch("click");
  eq(doc.getElementById("search-input").value, "", "reset clears input");
  eq(doc.getElementById("category-filter").value, "all", "reset sets category to all");
  eq(idsOf(doc.getElementById("news-list")).length, 6, "reset returns page 1 of all");
  eq(doc.getElementById("result-summary").textContent, "共 12 条结果，第 1 / 2 页", "reset summary");
  eq(win.history.lastUrl, "/list.html", "reset clears URL params");
}

// ---------- 列表页：越界页码回退 + 空态重置 + 销毁定时器 ----------
{
  const { doc, payload, win } = buildListDoc("?page=99");
  const controller = portal.initList(doc, payload, win);
  eq(doc.getElementById("page-indicator").textContent, "第 2 / 2 页", "page=99 clamps to 2");
  eq(idsOf(doc.getElementById("news-list")).length, 6, "clamped page still 6 items");
  eq(win.history.lastUrl, "/list.html?page=2", "URL canonicalised to page 2");

  // 空态里的重置按钮
  const input = doc.getElementById("search-input");
  input.value = "不存在的关键词XYZ";
  input.dispatch("input");
  win.flushTimers();
  eq(doc.getElementById("empty-state").hidden, false, "empty state visible");
  doc.getElementById("empty-reset").dispatch("click");
  eq(doc.getElementById("empty-state").hidden, true, "empty reset hides empty state");
  eq(idsOf(doc.getElementById("news-list")).length, 6, "empty reset restores list");

  // destroy 清理未触发的定时器
  input.value = "地铁";
  input.dispatch("input");
  eq(win.pendingTimers().length, 1, "timer pending before destroy");
  controller.destroy();
  eq(win.pendingTimers().length, 0, "destroy cancels pending debounce timer");
}

// ---------- 列表页：运行时配置覆盖（证明非硬编码） ----------
{
  const { doc, payload, win } = buildListDoc("", { pageSize: 2, searchDebounceMs: 40 });
  portal.initList(doc, payload, win);
  eq(idsOf(doc.getElementById("news-list")), ["qh-001", "qh-002"], "pageSize override shows 2 items");
  eq(doc.getElementById("result-summary").textContent, "共 12 条结果，第 1 / 6 页", "pageSize override yields 6 pages");
  eq(doc.getElementById("next-page").disabled, false, "next enabled with override");
  const input = doc.getElementById("search-input");
  input.value = "马拉松";
  input.dispatch("input");
  const pending = win.pendingTimers();
  eq(pending.length, 1, "override debounce timer queued");
  eq(pending[0].ms, 40, "debounce override is 40ms");
  win.flushTimers();
  eq(idsOf(doc.getElementById("news-list")), ["qh-004"], "override search works");
}

// ---------- 首页 ----------
{
  const doc = new FakeDocument("home", "", "/index.html");
  doc.add("hero-title", "h1");
  doc.add("hero-summary", "p");
  doc.add("hero-meta", "p");
  doc.add("hero-link", "a");
  doc.add("hero-category", "a");
  doc.add("category-grid", "div");
  doc.add("latest-list", "div");
  const result = portal.initHome(doc, data);
  eq(result.featured.id, "qh-001", "home featured is qh-001");
  eq(doc.getElementById("hero-title").textContent, data.articles[0].title, "hero title rendered");
  includes(doc.getElementById("hero-summary").textContent, "18%", "hero summary rendered");
  includes(doc.getElementById("hero-meta").textContent, "2026年12月14日", "hero meta date");
  eq(doc.getElementById("hero-link").getAttribute("href"), "detail.html?id=qh-001", "hero link");
  eq(doc.getElementById("hero-category").textContent, "科技", "hero category badge");
  eq(doc.getElementById("hero-category").getAttribute("href"), "list.html?category=tech", "hero category link");
  const grid = doc.getElementById("category-grid");
  eq(grid.children.length, 6, "6 category cards");
  eq(grid.children[0].getAttribute("data-category"), "tech", "first category tech");
  includes(grid.children[0].textContent, "2 篇", "category card shows count");
  const latest = doc.getElementById("latest-list");
  eq(latest.children.length, 6, "latest list shows 6 by default");
  eq(latest.children[0].getAttribute("data-article-id"), "qh-001", "latest first is newest");
  eq(latest.children[5].getAttribute("data-article-id"), "qh-006", "latest sixth");

  const custom = clone(data);
  custom.config = { searchDebounceMs: 150, pageSize: 2 };
  const doc2 = new FakeDocument("home", "", "/index.html");
  doc2.add("hero-title", "h1");
  doc2.add("hero-summary", "p");
  doc2.add("hero-meta", "p");
  doc2.add("hero-link", "a");
  doc2.add("hero-category", "a");
  doc2.add("category-grid", "div");
  doc2.add("latest-list", "div");
  portal.initHome(doc2, custom);
  eq(doc2.getElementById("latest-list").children.length, 2, "home respects pageSize override");
}

// ---------- 详情页：正常 ----------
{
  const doc = new FakeDocument("detail", "?id=qh-006", "/detail.html");
  doc.add("detail-content", "article");
  doc.add("detail-error", "section", { hidden: true });
  doc.add("detail-title", "h1");
  doc.add("detail-summary", "p");
  doc.add("detail-date", "span");
  doc.add("detail-source", "span");
  doc.add("detail-reading-time", "span");
  doc.add("detail-category", "a");
  doc.add("breadcrumb-category", "a");
  doc.add("detail-tags", "ul");
  doc.add("detail-body", "div");
  doc.add("related-list", "div");
  doc.add("related-section", "section");
  const result = portal.initDetail(doc, data, doc.defaultView);
  eq(result.article.id, "qh-006", "detail resolves article");
  eq(doc.getElementById("detail-content").hidden, false, "detail content visible");
  eq(doc.getElementById("detail-error").hidden, true, "detail error hidden");
  eq(doc.getElementById("detail-title").textContent, "三号线的“静音车厢”试行一周：乘客怎么说", "detail title");
  eq(doc.getElementById("detail-summary").textContent, data.articles[5].summary, "detail summary");
  eq(doc.getElementById("detail-date").textContent, "2026年12月9日", "detail date formatted");
  eq(doc.getElementById("detail-source").textContent, "青禾城市频道", "detail source");
  eq(doc.getElementById("detail-reading-time").textContent, "4 分钟阅读", "detail reading time");
  eq(doc.getElementById("detail-category").textContent, "城市", "detail category text");
  eq(doc.getElementById("detail-category").getAttribute("href"), "list.html?category=city", "detail category link");
  eq(doc.getElementById("breadcrumb-category").textContent, "城市", "breadcrumb category");
  eq(doc.getElementById("detail-tags").children.length, 3, "detail tags count");
  eq(doc.getElementById("detail-tags").children[0].textContent, "#地铁", "detail tag text");
  eq(doc.getElementById("detail-body").children.length, 4, "detail body paragraphs");
  includes(doc.getElementById("detail-body").children[0].textContent, "上周一起", "detail body first paragraph");
  eq(doc.getElementById("related-list").children.length, 3, "related max 3");
  eq(doc.getElementById("related-list").children[0].getAttribute("data-article-id"), "qh-012", "same category related first");
  eq(doc.getElementById("related-section").hidden, false, "related section visible");
  includes(doc.title, "三号线的“静音车厢”试行一周：乘客怎么说", "document title updated");
  includes(doc.title, "青禾资讯", "document title has site name");
}

// ---------- 详情页：错误态（无效 ID / 缺失 ID） ----------
{
  const doc = new FakeDocument("detail", "?id=not-exist", "/detail.html");
  doc.add("detail-content", "article");
  doc.add("detail-error", "section", { hidden: true });
  doc.add("detail-title", "h1");
  doc.add("detail-summary", "p");
  doc.add("detail-date", "span");
  doc.add("detail-source", "span");
  doc.add("detail-reading-time", "span");
  doc.add("detail-category", "a");
  doc.add("breadcrumb-category", "a");
  doc.add("detail-tags", "ul");
  doc.add("detail-body", "div");
  doc.add("related-list", "div");
  doc.add("related-section", "section");
  doc.add("error-id", "code");
  const result = portal.initDetail(doc, data, doc.defaultView);
  eq(result.article, null, "invalid id resolves to null");
  eq(doc.getElementById("detail-content").hidden, true, "content hidden on error");
  eq(doc.getElementById("detail-error").hidden, false, "error section shown");
  eq(doc.getElementById("error-id").textContent, "not-exist", "error echoes invalid id");
  eq(doc.getElementById("related-section").hidden, true, "related hidden on error");
  eq(doc.title, "未找到新闻 · 青禾资讯", "error document title");

  const doc2 = new FakeDocument("detail", "", "/detail.html");
  doc2.add("detail-content", "article");
  doc2.add("detail-error", "section", { hidden: true });
  doc2.add("error-id", "code");
  doc2.add("related-section", "section");
  portal.initDetail(doc2, data, doc2.defaultView);
  eq(doc2.getElementById("detail-content").hidden, true, "missing id hides content");
  eq(doc2.getElementById("detail-error").hidden, false, "missing id shows error");
  eq(doc2.getElementById("error-id").textContent, "（空）", "missing id placeholder");
}

// ---------- boot 按 data-page 分派 ----------
{
  const doc = new FakeDocument("list", "", "/list.html");
  doc.add("search-input", "input");
  doc.add("search-form", "form");
  doc.add("category-filter", "select");
  doc.add("news-list", "div");
  doc.add("result-summary", "p");
  doc.add("empty-state", "div", { hidden: true });
  doc.add("empty-query", "p");
  doc.add("pagination", "nav");
  doc.add("prev-page", "button");
  doc.add("next-page", "button");
  doc.add("page-indicator", "span");
  doc.add("reset-filters", "button");
  doc.add("empty-reset", "button");
  doc.add("live-status", "p");
  const controller = portal.boot(doc, doc.defaultView);
  ok(controller && typeof controller.render === "function", "boot dispatches list page");
  eq(idsOf(doc.getElementById("news-list")).length, 6, "boot renders list");
}

console.log(`dom checks passed: ${checks} assertions`);
