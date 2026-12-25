#!/usr/bin/env node
/* 纯函数行为检查：无需浏览器、无需第三方依赖，只使用 Node.js 内置 assert。
 * 运行：node scripts/check_logic.js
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

// 1. 数据完整性
eq(portal.validateData(data), [], "validateData should report no errors");
eq(data.articles.length, 12, "12 fictional articles");
eq(data.categories.length, 6, "6 categories");
ok(data.articles.every((a) => a.id.startsWith("qh-")), "article ids use qh- prefix");
ok(data.site.disclaimer.includes("虚构"), "fictional disclaimer present");
ok(data.config.searchDebounceMs === 150 && data.config.pageSize === 6, "default config 150/6");

// 2. 排序与空搜索
const all = portal.filterArticles(data.articles, { query: "", category: "all" }, data.categories);
eq(all.length, 12, "empty query returns all 12");
eq(all[0].id, "qh-001", "newest first");
eq(all[11].id, "qh-012", "oldest last");
eq(portal.filterArticles(data.articles, {}, data.categories).length, 12, "missing filters defaults to all");

// 3. 关键词匹配（标题/正文/标签/摘要/来源）
const metro = portal.filterArticles(data.articles, { query: "地铁" }, data.categories);
ok(metro.some((a) => a.id === "qh-006"), "keyword 地铁 matches qh-006");
ok(metro.every((a) => portal.matchesQuery(a, "地铁", data.categories)), "all metro results match");
const winterKit = portal.filterArticles(data.articles, { query: "冬季 药箱" }, data.categories);
ok(winterKit.some((a) => a.id === "qh-003"), "multi-keyword AND matches qh-003");
const ocr = portal.filterArticles(data.articles, { query: "ocr" }, data.categories);
eq(ocr.map((a) => a.id), ["qh-007"], "case-insensitive tag search OCR -> qh-007");
const algo = portal.filterArticles(data.articles, { query: "算法" }, data.categories);
ok(algo.some((a) => a.id === "qh-001"), "algorithm keyword matches qh-001");
const sourceHit = portal.filterArticles(data.articles, { query: "青禾文化周刊" }, data.categories);
eq(sourceHit.map((a) => a.id), ["qh-005", "qh-009"], "source keyword matches culture articles");
const categoryHit = portal.filterArticles(data.articles, { query: "体育" }, data.categories);
ok(categoryHit.length >= 2, "category name keyword matches sports articles");
const noHit = portal.filterArticles(data.articles, { query: "不存在的关键词XYZ" }, data.categories);
eq(noHit.length, 0, "unknown keyword returns 0");

// 4. 分类与叠加筛选
const tech = portal.filterArticles(data.articles, { category: "tech" }, data.categories);
eq(tech.map((a) => a.id), ["qh-001", "qh-007"], "tech category returns 2");
const techOpen = portal.filterArticles(data.articles, { category: "tech", query: "开源" }, data.categories);
eq(techOpen.map((a) => a.id), ["qh-007"], "category + keyword combine");
const cityMetro = portal.filterArticles(data.articles, { category: "city", query: "地铁" }, data.categories);
eq(cityMetro.map((a) => a.id), ["qh-006"], "city + 地铁 combine");
eq(portal.filterArticles(data.articles, { category: "unknown" }, data.categories).length, 12, "unknown category falls back to all");
const counts = portal.categoryCounts(data.articles, data.categories);
eq(counts[0].id, "all", "counts include all row");
eq(counts[0].count, 12, "all count 12");
eq(counts.length, 7, "all + 6 categories");
eq(counts.slice(1).reduce((sum, c) => sum + c.count, 0), 12, "category counts sum to 12");
ok(counts.slice(1).every((c) => c.count === 2), "each category has 2 articles");

// 5. 分页与边界
const p1 = portal.paginate(all, 1, 6);
eq(p1.items.length, 6, "page 1 has 6 items");
eq(p1.totalPages, 2, "12 / 6 = 2 pages");
eq(p1.page, 1, "page stays 1");
ok(p1.hasNext && !p1.hasPrev, "page 1 boundaries");
eq(p1.startIndex, 1, "page 1 start index");
eq(p1.endIndex, 6, "page 1 end index");
const p2 = portal.paginate(all, 2, 6);
eq(p2.items.map((a) => a.id), ["qh-007", "qh-008", "qh-009", "qh-010", "qh-011", "qh-012"], "page 2 items");
ok(!p2.hasNext && p2.hasPrev, "page 2 boundaries");
const p99 = portal.paginate(all, 99, 6);
eq(p99.page, 2, "out-of-range page clamps to last page");
const p0 = portal.paginate(all, 0, 6);
eq(p0.page, 1, "page 0 clamps to 1");
const pEmpty = portal.paginate([], 1, 6);
eq(pEmpty.total, 0, "empty total 0");
eq(pEmpty.totalPages, 1, "empty totalPages 1");
eq(pEmpty.items.length, 0, "empty items");
ok(!pEmpty.hasPrev && !pEmpty.hasNext, "empty boundaries");

// 6. 配置驱动（非硬编码）
const custom = portal.resolveConfig({ config: { searchDebounceMs: 25, pageSize: 2 } });
eq(custom.searchDebounceMs, 25, "config override debounce");
eq(custom.pageSize, 2, "config override pageSize");
eq(portal.paginate(all, 1, custom.pageSize).totalPages, 6, "pageSize override yields 6 pages");
const fallback = portal.resolveConfig({ config: { searchDebounceMs: "bad", pageSize: 0 } });
eq(fallback, { searchDebounceMs: 150, pageSize: 6 }, "invalid config falls back to 150/6");

// 7. 详情与相关阅读
eq(portal.getArticleById(data.articles, "qh-012").title, "老城区口袋公园开放：从闲置边角地到街角客厅", "getArticleById valid");
eq(portal.getArticleById(data.articles, "not-exist"), null, "getArticleById invalid -> null");
eq(portal.getArticleById(data.articles, ""), null, "getArticleById empty -> null");
const rel = portal.getRelatedArticles(data.articles, data.articles[0], 3);
eq(rel.length, 3, "related max 3");
ok(rel.every((a) => a.id !== "qh-001"), "related excludes current");
eq(rel[0].id, "qh-007", "same category article first in related");

// 8. URL 参数与格式化
const parsed = portal.parseListParams("?q=%E5%9C%B0%E9%93%81&category=city&page=2", data.categories);
eq(parsed, { query: "地铁", category: "city", page: 2 }, "parseListParams decodes params");
eq(portal.parseListParams("?category=bad&page=abc", data.categories), { query: "", category: "all", page: 1 }, "parseListParams sanitises");
eq(portal.buildListSearchParams({ query: "地铁", category: "city", page: 2 }), "q=%E5%9C%B0%E9%93%81&category=city&page=2", "buildListSearchParams encodes");
eq(portal.buildListSearchParams({ query: "", category: "all", page: 1 }), "", "defaults omitted from URL");
eq(portal.formatDate("2026-12-14"), "2026年12月14日", "formatDate");
eq(portal.formatDate("bad"), "bad", "formatDate fallback");
eq(portal.readingMinutes(data.articles[0]), 5, "readingMinutes uses field");

// 9. 数据校验能抓错
const broken = JSON.parse(JSON.stringify(data));
broken.articles[1].id = broken.articles[0].id;
broken.articles[2] = Object.assign({}, broken.articles[2], { title: "", date: "2026/12/12" });
const errors = portal.validateData(broken);
ok(errors.some((e) => e.includes("文章 id 重复")), "validateData catches duplicate id");
ok(errors.some((e) => e.includes("缺少字段 title")), "validateData catches missing title");
ok(errors.some((e) => e.includes("日期格式")), "validateData catches bad date");

console.log(`logic checks passed: ${checks} assertions`);
