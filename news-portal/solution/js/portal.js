/* 青禾资讯 · 门户交互脚本
 *
 * 纯原生 JavaScript，无构建、无第三方依赖、无外部请求。
 * - 纯函数（过滤、分页、参数解析等）可在 Node.js 中单独测试；
 * - DOM 初始化函数接受 doc / win 参数，便于无浏览器的行为测试；
 * - 浏览器中在 DOMContentLoaded 后按 <body data-page="..."> 自动挂载。
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./data.js"));
  } else {
    root.Portal = factory(root.PORTAL_DATA);
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (data) {
  "use strict";

  var DEFAULT_CONFIG = {
    searchDebounceMs: 150,
    pageSize: 6
  };

  var DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

  /* ---------------------------------------------------------------
   * 配置与数据校验
   * ------------------------------------------------------------- */

  function resolveConfig(source) {
    var raw = (source && source.config) || {};
    var debounce = Number(raw.searchDebounceMs);
    var pageSize = Number(raw.pageSize);
    return {
      searchDebounceMs: isFinite(debounce) && debounce >= 0 ? Math.floor(debounce) : DEFAULT_CONFIG.searchDebounceMs,
      pageSize: isFinite(pageSize) && pageSize >= 1 ? Math.floor(pageSize) : DEFAULT_CONFIG.pageSize
    };
  }

  function siteName(source) {
    return (source && source.site && source.site.name) || "青禾资讯";
  }

  function validateData(source) {
    var errors = [];
    if (!source || typeof source !== "object") {
      return ["数据根对象缺失"];
    }
    var categories = source.categories;
    var articles = source.articles;
    if (!Array.isArray(categories) || categories.length === 0) {
      errors.push("categories 必须是非空数组");
      categories = [];
    }
    if (!Array.isArray(articles) || articles.length === 0) {
      errors.push("articles 必须是非空数组");
      articles = [];
    }
    var categoryIds = {};
    var i;
    for (i = 0; i < categories.length; i++) {
      var category = categories[i];
      if (!category || !category.id || !category.name) {
        errors.push("分类缺少 id 或 name: 索引 " + i);
        continue;
      }
      if (categoryIds[category.id]) {
        errors.push("分类 id 重复: " + category.id);
      }
      categoryIds[category.id] = true;
    }
    var seenIds = {};
    var required = ["id", "title", "category", "date", "source", "body", "tags"];
    for (i = 0; i < articles.length; i++) {
      var article = articles[i];
      if (!article || typeof article !== "object") {
        errors.push("文章不是对象: 索引 " + i);
        continue;
      }
      var key;
      for (key = 0; key < required.length; key++) {
        var field = required[key];
        if (article[field] === undefined || article[field] === null || article[field] === "") {
          errors.push("文章缺少字段 " + field + ": " + (article.id || "索引 " + i));
        }
      }
      if (article.id) {
        if (seenIds[article.id]) {
          errors.push("文章 id 重复: " + article.id);
        }
        seenIds[article.id] = true;
      }
      if (article.category && !categoryIds[article.category]) {
        errors.push("文章分类不存在: " + article.id + " -> " + article.category);
      }
      if (article.date && !DATE_PATTERN.test(String(article.date))) {
        errors.push("文章日期格式应为 YYYY-MM-DD: " + article.id);
      }
      if (!Array.isArray(article.tags) || article.tags.length === 0) {
        errors.push("文章 tags 必须是非空数组: " + article.id);
      }
      if (typeof article.body === "string" && article.body.trim().length < 40) {
        errors.push("文章正文过短: " + article.id);
      }
    }
    return errors;
  }

  /* ---------------------------------------------------------------
   * 纯函数：搜索、筛选、分页、参数
   * ------------------------------------------------------------- */

  function normalizeText(value) {
    return String(value === null || value === undefined ? "" : value)
      .trim()
      .toLowerCase()
      .replace(/\s+/g, " ");
  }

  function normalizeQuery(value) {
    return String(value === null || value === undefined ? "" : value)
      .trim()
      .replace(/\s+/g, " ");
  }

  function categoryNameFor(categoryId, categories) {
    var list = categories || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === categoryId) {
        return list[i].name;
      }
    }
    return categoryId || "";
  }

  function normalizeCategory(value, categories) {
    var id = normalizeText(value);
    if (!id || id === "all") {
      return "all";
    }
    var list = categories || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) {
        return id;
      }
    }
    return "all";
  }

  function sortArticles(articles) {
    return (Array.isArray(articles) ? articles.slice() : []).sort(function (a, b) {
      var dateA = String(a.date || "");
      var dateB = String(b.date || "");
      if (dateA !== dateB) {
        return dateA < dateB ? 1 : -1;
      }
      return String(a.id || "").localeCompare(String(b.id || ""));
    });
  }

  function tokenizeQuery(query) {
    var normalized = normalizeText(query);
    if (!normalized) {
      return [];
    }
    return normalized.split(" ").filter(function (token) {
      return token.length > 0;
    });
  }

  function articleHaystack(article, categories) {
    var tags = Array.isArray(article.tags) ? article.tags.join(" ") : "";
    return normalizeText([
      article.title,
      article.summary,
      article.body,
      tags,
      article.source,
      categoryNameFor(article.category, categories)
    ].join(" "));
  }

  function matchesQuery(article, query, categories) {
    var tokens = tokenizeQuery(query);
    if (tokens.length === 0) {
      return true;
    }
    var haystack = articleHaystack(article, categories);
    for (var i = 0; i < tokens.length; i++) {
      if (haystack.indexOf(tokens[i]) === -1) {
        return false;
      }
    }
    return true;
  }

  function filterArticles(articles, filters, categories) {
    var list = Array.isArray(articles) ? articles : [];
    var opts = filters || {};
    var category = normalizeCategory(opts.category, categories);
    var query = normalizeQuery(opts.query);
    var tokens = tokenizeQuery(query);
    var matched = [];
    for (var i = 0; i < list.length; i++) {
      var article = list[i];
      if (category !== "all" && article.category !== category) {
        continue;
      }
      if (tokens.length > 0 && !matchesQuery(article, query, categories)) {
        continue;
      }
      matched.push(article);
    }
    return sortArticles(matched);
  }

  function categoryCounts(articles, categories) {
    var list = Array.isArray(articles) ? articles : [];
    var cats = Array.isArray(categories) ? categories : [];
    var counts = { all: list.length };
    var i;
    for (i = 0; i < cats.length; i++) {
      counts[cats[i].id] = 0;
    }
    for (i = 0; i < list.length; i++) {
      var id = list[i].category;
      counts[id] = (counts[id] || 0) + 1;
    }
    var out = [{ id: "all", name: "全部", description: "查看所有栏目", count: counts.all }];
    for (i = 0; i < cats.length; i++) {
      out.push({
        id: cats[i].id,
        name: cats[i].name,
        description: cats[i].description || "",
        accent: cats[i].accent || "",
        count: counts[cats[i].id] || 0
      });
    }
    return out;
  }

  function paginate(items, page, pageSize) {
    var list = Array.isArray(items) ? items : [];
    var numericSize = Number(pageSize);
    var size = isFinite(numericSize) && numericSize >= 1 ? Math.floor(numericSize) : DEFAULT_CONFIG.pageSize;
    var total = list.length;
    var totalPages = Math.max(1, Math.ceil(total / size));
    var numericPage = Number(page);
    var current = isFinite(numericPage) && numericPage >= 1 ? Math.floor(numericPage) : 1;
    if (current > totalPages) {
      current = totalPages;
    }
    var start = (current - 1) * size;
    var slice = list.slice(start, start + size);
    return {
      items: slice,
      page: current,
      pageSize: size,
      total: total,
      totalPages: totalPages,
      startIndex: total === 0 ? 0 : start + 1,
      endIndex: total === 0 ? 0 : start + slice.length,
      hasPrev: current > 1,
      hasNext: current < totalPages
    };
  }

  function getArticleById(articles, id) {
    var list = Array.isArray(articles) ? articles : [];
    var wanted = String(id === null || id === undefined ? "" : id);
    for (var i = 0; i < list.length; i++) {
      if (String(list[i].id) === wanted) {
        return list[i];
      }
    }
    return null;
  }

  function getRelatedArticles(articles, current, limit) {
    var list = Array.isArray(articles) ? articles : [];
    var max = Number(limit) >= 1 ? Math.floor(Number(limit)) : 3;
    if (!current) {
      return sortArticles(list).slice(0, max);
    }
    var same = [];
    var others = [];
    var sorted = sortArticles(list);
    for (var i = 0; i < sorted.length; i++) {
      if (sorted[i].id === current.id) {
        continue;
      }
      if (sorted[i].category === current.category) {
        same.push(sorted[i]);
      } else {
        others.push(sorted[i]);
      }
    }
    return same.concat(others).slice(0, max);
  }

  function decodeComponent(value) {
    var text = String(value === null || value === undefined ? "" : value).replace(/\+/g, " ");
    try {
      return decodeURIComponent(text);
    } catch (error) {
      return text;
    }
  }

  function parseQueryString(search) {
    var raw = String(search || "");
    var marker = raw.indexOf("?");
    if (marker !== -1) {
      raw = raw.slice(marker + 1);
    }
    var hash = raw.indexOf("#");
    if (hash !== -1) {
      raw = raw.slice(0, hash);
    }
    var out = {};
    if (!raw) {
      return out;
    }
    var parts = raw.split("&");
    for (var i = 0; i < parts.length; i++) {
      var pair = parts[i];
      if (!pair) {
        continue;
      }
      var eq = pair.indexOf("=");
      var key = eq === -1 ? pair : pair.slice(0, eq);
      var value = eq === -1 ? "" : pair.slice(eq + 1);
      out[decodeComponent(key)] = decodeComponent(value);
    }
    return out;
  }

  function parseListParams(search, categories) {
    var params = parseQueryString(search);
    var page = parseInt(params.page, 10);
    return {
      query: normalizeQuery(params.q || ""),
      category: normalizeCategory(params.category || "all", categories),
      page: isFinite(page) && page >= 1 ? page : 1
    };
  }

  function buildListSearchParams(state) {
    var opts = state || {};
    var pairs = [];
    var query = normalizeQuery(opts.query || "");
    var category = normalizeText(opts.category || "all") || "all";
    var page = Number(opts.page);
    if (!isFinite(page) || page < 1) {
      page = 1;
    } else {
      page = Math.floor(page);
    }
    if (query) {
      pairs.push("q=" + encodeURIComponent(query));
    }
    if (category && category !== "all") {
      pairs.push("category=" + encodeURIComponent(category));
    }
    if (page > 1) {
      pairs.push("page=" + encodeURIComponent(String(page)));
    }
    return pairs.join("&");
  }

  function formatDate(isoDate) {
    var match = DATE_PATTERN.exec(String(isoDate || ""));
    if (!match) {
      return String(isoDate || "");
    }
    return match[1] + "年" + String(Number(match[2])) + "月" + String(Number(match[3])) + "日";
  }

  function readingMinutes(article) {
    if (!article) {
      return 1;
    }
    if (isFinite(Number(article.readingMinutes)) && Number(article.readingMinutes) > 0) {
      return Math.ceil(Number(article.readingMinutes));
    }
    var length = String(article.body || "").replace(/\s+/g, "").length;
    return Math.max(1, Math.ceil(length / 300));
  }

  /* ---------------------------------------------------------------
   * DOM 辅助
   * ------------------------------------------------------------- */

  function createElement(doc, tag, options) {
    var el = doc.createElement(tag);
    var opts = options || {};
    if (opts.className) {
      el.className = opts.className;
    }
    if (opts.text !== null && opts.text !== undefined) {
      el.textContent = String(opts.text);
    }
    if (opts.attrs) {
      var keys = Object.keys(opts.attrs);
      for (var i = 0; i < keys.length; i++) {
        var value = opts.attrs[keys[i]];
        if (value !== null && value !== undefined) {
          el.setAttribute(keys[i], String(value));
        }
      }
    }
    return el;
  }

  function clearNode(node) {
    if (node) {
      node.textContent = "";
    }
  }

  function appendAll(parent, children) {
    if (!parent) {
      return;
    }
    for (var i = 0; i < children.length; i++) {
      if (children[i]) {
        parent.appendChild(children[i]);
      }
    }
  }

  function setText(doc, id, text) {
    var node = doc.getElementById(id);
    if (node) {
      node.textContent = String(text === null || text === undefined ? "" : text);
    }
  }

  function setHidden(doc, id, hidden) {
    var node = doc.getElementById(id);
    if (node) {
      node.hidden = Boolean(hidden);
    }
  }

  function attach(node, type, handler, disposers) {
    if (!node || typeof node.addEventListener !== "function") {
      return;
    }
    node.addEventListener(type, handler);
    if (disposers) {
      disposers.push(function () {
        if (typeof node.removeEventListener === "function") {
          node.removeEventListener(type, handler);
        }
      });
    }
  }

  function articleCard(doc, article, categories, compact) {
    var card = createElement(doc, "article", {
      className: "news-card" + (compact ? " news-card--compact" : ""),
      attrs: { "data-article-id": article.id }
    });
    var badge = createElement(doc, "a", {
      className: "category-badge",
      text: categoryNameFor(article.category, categories),
      attrs: { href: "list.html?category=" + encodeURIComponent(article.category) }
    });
    var title = createElement(doc, "h3", { className: "news-card__title" });
    var link = createElement(doc, "a", {
      text: article.title,
      attrs: { href: "detail.html?id=" + encodeURIComponent(article.id) }
    });
    title.appendChild(link);
    var summary = createElement(doc, "p", {
      className: "news-card__summary",
      text: article.summary || ""
    });
    var meta = createElement(doc, "p", {
      className: "news-card__meta",
      text: formatDate(article.date) + " · " + article.source + " · " + readingMinutes(article) + " 分钟阅读"
    });
    appendAll(card, [badge, title, summary, meta]);
    return card;
  }

  /* ---------------------------------------------------------------
   * 首页
   * ------------------------------------------------------------- */

  function initHome(doc, source) {
    var payload = source || data;
    var categories = payload.categories || [];
    var articles = sortArticles(payload.articles || []);
    var cfg = resolveConfig(payload);
    var featured = null;
    var i;
    for (i = 0; i < articles.length; i++) {
      if (articles[i].featured) {
        featured = articles[i];
        break;
      }
    }
    if (!featured && articles.length > 0) {
      featured = articles[0];
    }
    if (featured) {
      setText(doc, "hero-title", featured.title);
      setText(doc, "hero-summary", featured.summary || "");
      setText(doc, "hero-meta", formatDate(featured.date) + " · " + featured.source + " · " + readingMinutes(featured) + " 分钟阅读");
      var heroLink = doc.getElementById("hero-link");
      if (heroLink) {
        heroLink.setAttribute("href", "detail.html?id=" + encodeURIComponent(featured.id));
      }
      var heroCategory = doc.getElementById("hero-category");
      if (heroCategory) {
        heroCategory.textContent = categoryNameFor(featured.category, categories);
        heroCategory.setAttribute("href", "list.html?category=" + encodeURIComponent(featured.category));
      }
    }

    var grid = doc.getElementById("category-grid");
    if (grid) {
      clearNode(grid);
      var cards = categoryCounts(articles, categories);
      for (i = 0; i < cards.length; i++) {
        var item = cards[i];
        if (item.id === "all") {
          continue;
        }
        var cardLink = createElement(doc, "a", {
          className: "category-card category-card--" + item.id,
          attrs: {
            href: "list.html?category=" + encodeURIComponent(item.id),
            "data-category": item.id
          }
        });
        cardLink.appendChild(createElement(doc, "span", { className: "category-card__name", text: item.name }));
        cardLink.appendChild(createElement(doc, "span", { className: "category-card__desc", text: item.description }));
        cardLink.appendChild(createElement(doc, "span", {
          className: "category-card__count",
          text: item.count + " 篇"
        }));
        grid.appendChild(cardLink);
      }
    }

    var latest = doc.getElementById("latest-list");
    if (latest) {
      clearNode(latest);
      var latestItems = articles.slice(0, cfg.pageSize);
      for (i = 0; i < latestItems.length; i++) {
        latest.appendChild(articleCard(doc, latestItems[i], categories, false));
      }
    }
    return { featured: featured, categories: categories, pageSize: cfg.pageSize };
  }

  /* ---------------------------------------------------------------
   * 列表页
   * ------------------------------------------------------------- */

  function initList(doc, source, win) {
    var payload = source || data;
    var categories = payload.categories || [];
    var allArticles = payload.articles || [];
    var view = win || doc.defaultView || null;
    var disposers = [];

    var queryInput = doc.getElementById("search-input");
    var searchForm = doc.getElementById("search-form");
    var categorySelect = doc.getElementById("category-filter");
    var listEl = doc.getElementById("news-list");
    var summaryEl = doc.getElementById("result-summary");
    var emptyEl = doc.getElementById("empty-state");
    var emptyQueryEl = doc.getElementById("empty-query");
    var paginationEl = doc.getElementById("pagination");
    var prevBtn = doc.getElementById("prev-page");
    var nextBtn = doc.getElementById("next-page");
    var pageIndicator = doc.getElementById("page-indicator");
    var resetBtn = doc.getElementById("reset-filters");
    var emptyResetBtn = doc.getElementById("empty-reset");
    var liveStatus = doc.getElementById("live-status");

    var initial = parseListParams(view && view.location ? view.location.search : "", categories);
    var state = {
      query: initial.query,
      category: initial.category,
      page: initial.page
    };
    var pendingQuery = state.query;
    var timer = null;

    if (queryInput) {
      queryInput.value = state.query;
    }
    if (categorySelect) {
      clearNode(categorySelect);
      var allOption = createElement(doc, "option", { text: "全部分类", attrs: { value: "all" } });
      categorySelect.appendChild(allOption);
      var i;
      for (i = 0; i < categories.length; i++) {
        categorySelect.appendChild(createElement(doc, "option", {
          text: categories[i].name,
          attrs: { value: categories[i].id }
        }));
      }
      categorySelect.value = state.category;
    }

    function currentConfig() {
      return resolveConfig(payload);
    }

    function activeTimerHost() {
      if (view && typeof view.setTimeout === "function") {
        return view;
      }
      return {
        setTimeout: function (fn, ms) { return setTimeout(fn, ms); },
        clearTimeout: function (id) { clearTimeout(id); }
      };
    }

    function clearPendingTimer() {
      if (timer !== null) {
        var host = activeTimerHost();
        if (host && typeof host.clearTimeout === "function") {
          host.clearTimeout(timer);
        }
        timer = null;
      }
    }

    function syncUrl() {
      if (!view || !view.history || typeof view.history.replaceState !== "function" || !view.location) {
        return;
      }
      var pathname = view.location.pathname || "list.html";
      var qs = buildListSearchParams(state);
      try {
        view.history.replaceState(null, "", pathname + (qs ? "?" + qs : ""));
      } catch (error) {
        /* file:// 等环境可能禁止 history 写入，忽略即可，页面功能不受影响 */
      }
    }

    function render() {
      var cfg = currentConfig();
      var filtered = filterArticles(allArticles, {
        query: state.query,
        category: state.category
      }, categories);
      var pageData = paginate(filtered, state.page, cfg.pageSize);
      state.page = pageData.page;

      if (listEl) {
        clearNode(listEl);
        for (var n = 0; n < pageData.items.length; n++) {
          listEl.appendChild(articleCard(doc, pageData.items[n], categories, false));
        }
      }
      if (summaryEl) {
        if (pageData.total === 0) {
          summaryEl.textContent = "共 0 条结果";
        } else {
          summaryEl.textContent = "共 " + pageData.total + " 条结果，第 " + pageData.page + " / " + pageData.totalPages + " 页";
        }
      }
      if (emptyEl) {
        emptyEl.hidden = pageData.total !== 0;
      }
      if (emptyQueryEl) {
        if (state.query) {
          emptyQueryEl.textContent = "没有找到与“" + state.query + "”相关的新闻。";
        } else if (state.category !== "all") {
          emptyQueryEl.textContent = "该分类下暂无新闻。";
        } else {
          emptyQueryEl.textContent = "请调整关键词或分类后重试。";
        }
      }
      if (paginationEl) {
        paginationEl.hidden = pageData.total === 0;
      }
      if (pageIndicator) {
        pageIndicator.textContent = "第 " + pageData.page + " / " + pageData.totalPages + " 页";
      }
      if (prevBtn) {
        prevBtn.disabled = !pageData.hasPrev;
        prevBtn.setAttribute("aria-disabled", pageData.hasPrev ? "false" : "true");
      }
      if (nextBtn) {
        nextBtn.disabled = !pageData.hasNext;
        nextBtn.setAttribute("aria-disabled", pageData.hasNext ? "false" : "true");
      }
      if (liveStatus) {
        liveStatus.textContent = pageData.total === 0
          ? "无匹配新闻"
          : "共 " + pageData.total + " 条结果";
      }
      syncUrl();
      return pageData;
    }

    function applyQuerySoon(value) {
      pendingQuery = normalizeQuery(value);
      clearPendingTimer();
      var cfg = currentConfig();
      var host = activeTimerHost();
      timer = host.setTimeout(function () {
        timer = null;
        state.query = pendingQuery;
        state.page = 1;
        render();
      }, cfg.searchDebounceMs);
    }

    function commitQueryImmediately(value) {
      clearPendingTimer();
      pendingQuery = normalizeQuery(value);
      state.query = pendingQuery;
      state.page = 1;
      return render();
    }

    function resetAll() {
      clearPendingTimer();
      state.query = "";
      state.category = "all";
      state.page = 1;
      pendingQuery = "";
      if (queryInput) {
        queryInput.value = "";
      }
      if (categorySelect) {
        categorySelect.value = "all";
      }
      return render();
    }

    attach(queryInput, "input", function () {
      applyQuerySoon(queryInput ? queryInput.value : "");
    }, disposers);

    if (searchForm) {
      attach(searchForm, "submit", function (event) {
        if (event && typeof event.preventDefault === "function") {
          event.preventDefault();
        }
        commitQueryImmediately(queryInput ? queryInput.value : "");
      }, disposers);
    }

    attach(categorySelect, "change", function () {
      state.category = normalizeCategory(categorySelect ? categorySelect.value : "all", categories);
      state.page = 1;
      render();
    }, disposers);

    attach(prevBtn, "click", function () {
      if (state.page > 1) {
        state.page -= 1;
        render();
      }
    }, disposers);

    attach(nextBtn, "click", function () {
      var cfg = currentConfig();
      var filtered = filterArticles(allArticles, state, categories);
      var pageData = paginate(filtered, state.page, cfg.pageSize);
      if (pageData.hasNext) {
        state.page = pageData.page + 1;
        render();
      }
    }, disposers);

    attach(resetBtn, "click", resetAll, disposers);
    attach(emptyResetBtn, "click", resetAll, disposers);

    render();

    return {
      state: state,
      render: render,
      reset: resetAll,
      destroy: function () {
        clearPendingTimer();
        for (var i = 0; i < disposers.length; i++) {
          disposers[i]();
        }
      }
    };
  }

  /* ---------------------------------------------------------------
   * 详情页
   * ------------------------------------------------------------- */

  function initDetail(doc, source, win) {
    var payload = source || data;
    var categories = payload.categories || [];
    var articles = payload.articles || [];
    var view = win || doc.defaultView || null;
    var params = parseQueryString(view && view.location ? view.location.search : "");
    var requestedId = params.id || "";
    var article = getArticleById(articles, requestedId);

    var content = doc.getElementById("detail-content");
    var errorBox = doc.getElementById("detail-error");

    if (!article) {
      if (content) {
        content.hidden = true;
      }
      if (errorBox) {
        errorBox.hidden = false;
      }
      setText(doc, "error-id", requestedId || "（空）");
      if (doc.title !== undefined) {
        doc.title = "未找到新闻 · " + siteName(payload);
      }
      setHidden(doc, "related-section", true);
      return { article: null, related: [] };
    }

    if (errorBox) {
      errorBox.hidden = true;
    }
    if (content) {
      content.hidden = false;
    }
    setText(doc, "detail-title", article.title);
    setText(doc, "detail-summary", article.summary || "");
    setText(doc, "detail-date", formatDate(article.date));
    setText(doc, "detail-source", article.source);
    setText(doc, "detail-reading-time", readingMinutes(article) + " 分钟阅读");

    var categoryLink = doc.getElementById("detail-category");
    if (categoryLink) {
      categoryLink.textContent = categoryNameFor(article.category, categories);
      categoryLink.setAttribute("href", "list.html?category=" + encodeURIComponent(article.category));
    }
    var breadcrumbCategory = doc.getElementById("breadcrumb-category");
    if (breadcrumbCategory) {
      breadcrumbCategory.textContent = categoryNameFor(article.category, categories);
      breadcrumbCategory.setAttribute("href", "list.html?category=" + encodeURIComponent(article.category));
    }

    var tagsEl = doc.getElementById("detail-tags");
    if (tagsEl) {
      clearNode(tagsEl);
      var tags = Array.isArray(article.tags) ? article.tags : [];
      for (var t = 0; t < tags.length; t++) {
        tagsEl.appendChild(createElement(doc, "li", {
          className: "tag",
          text: "#" + tags[t]
        }));
      }
    }

    var bodyEl = doc.getElementById("detail-body");
    if (bodyEl) {
      clearNode(bodyEl);
      var paragraphs = String(article.body || "").split(/\n\s*\n/);
      for (var p = 0; p < paragraphs.length; p++) {
        var text = paragraphs[p].trim();
        if (text) {
          bodyEl.appendChild(createElement(doc, "p", { text: text }));
        }
      }
    }

    var related = getRelatedArticles(articles, article, 3);
    var relatedList = doc.getElementById("related-list");
    if (relatedList) {
      clearNode(relatedList);
      for (var r = 0; r < related.length; r++) {
        relatedList.appendChild(articleCard(doc, related[r], categories, true));
      }
    }
    setHidden(doc, "related-section", related.length === 0);

    if (doc.title !== undefined) {
      doc.title = article.title + " · " + siteName(payload);
    }

    return { article: article, related: related };
  }

  /* ---------------------------------------------------------------
   * 自动挂载
   * ------------------------------------------------------------- */

  function boot(doc, win) {
    var body = doc.body;
    var page = body && typeof body.getAttribute === "function" ? body.getAttribute("data-page") : "";
    if (!page && doc.location && doc.location.pathname) {
      var file = String(doc.location.pathname).split("/").pop();
      if (file === "list.html") {
        page = "list";
      } else if (file === "detail.html") {
        page = "detail";
      } else {
        page = "home";
      }
    }
    if (page === "home") {
      return initHome(doc, data);
    }
    if (page === "list") {
      return initList(doc, data, win);
    }
    if (page === "detail") {
      return initDetail(doc, data, win);
    }
    return null;
  }

  if (typeof document !== "undefined" && document && typeof document.createElement === "function") {
    var start = function () {
      if (data) {
        boot(document, typeof window !== "undefined" ? window : null);
      }
    };
    if (document.readyState === "loading" && typeof document.addEventListener === "function") {
      document.addEventListener("DOMContentLoaded", start);
    } else {
      start();
    }
  }

  return {
    DEFAULT_CONFIG: DEFAULT_CONFIG,
    resolveConfig: resolveConfig,
    siteName: siteName,
    validateData: validateData,
    normalizeText: normalizeText,
    normalizeQuery: normalizeQuery,
    normalizeCategory: normalizeCategory,
    categoryNameFor: categoryNameFor,
    tokenizeQuery: tokenizeQuery,
    matchesQuery: matchesQuery,
    filterArticles: filterArticles,
    categoryCounts: categoryCounts,
    sortArticles: sortArticles,
    paginate: paginate,
    getArticleById: getArticleById,
    getRelatedArticles: getRelatedArticles,
    parseQueryString: parseQueryString,
    parseListParams: parseListParams,
    buildListSearchParams: buildListSearchParams,
    formatDate: formatDate,
    readingMinutes: readingMinutes,
    initHome: initHome,
    initList: initList,
    initDetail: initDetail,
    boot: boot
  };
});
