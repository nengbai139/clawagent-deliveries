'use strict';

const fs = require('fs');
const path = require('path');
const paths = require('../lib/paths');
const { runCases, assert } = require('../lib/check_runner');
const { runDirectCli } = require('../lib/cli');

function walkFiles(dir, out) {
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name);
    const stat = fs.statSync(full);
    if (stat.isDirectory()) {
      walkFiles(full, out);
    } else {
      out.push(full);
    }
  }
  return out;
}

function relativeFiles() {
  return walkFiles(paths.ROOT, []).map(function (full) {
    return path.relative(paths.ROOT, full).split(path.sep).join('/');
  }).sort();
}

function parseSourceRows(source) {
  const rows = [];
  for (const line of source.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed.startsWith('|')) {
      continue;
    }
    const cells = trimmed.split('|').slice(1, -1).map(function (cell) { return cell.trim(); });
    if (cells.length < 5) {
      continue;
    }
    if (/^-+$/.test(cells[0].replace(/[:\s]/g, ''))) {
      continue;
    }
    if (cells[0] === '文件') {
      continue;
    }
    const match = /^`([^`]+)`$/.exec(cells[0]);
    const rel = match ? match[1] : cells[0];
    rows.push({
      rel: rel,
      source: cells[1],
      license: cells[2],
      authorization: cells[3],
      note: cells[4]
    });
  }
  return rows;
}

const cases = {
  verify_sources_covers_all_delivered_files: function () {
    const sourcesPath = path.join(paths.ROOT, 'SOURCES.md');
    assert(fs.existsSync(sourcesPath), 'SOURCES.md missing');
    const source = fs.readFileSync(sourcesPath, 'utf8');
    const rows = parseSourceRows(source);
    assert(rows.length > 0, 'SOURCES.md has no table rows');
    const listed = new Set();
    for (const row of rows) {
      assert(!listed.has(row.rel), 'duplicate SOURCES.md row for ' + row.rel);
      listed.add(row.rel);
      assert(row.source.length > 0, 'empty 来源 for ' + row.rel);
      assert(/MIT/.test(row.license), 'license for ' + row.rel + ' must be MIT');
      assert(/允许/.test(row.authorization) && /训练/.test(row.authorization) && /改写/.test(row.authorization), 'training/rewrite authorization missing for ' + row.rel);
      assert(row.note.length > 0, 'note missing for ' + row.rel);
    }
    const actual = relativeFiles();
    const missing = actual.filter(function (rel) { return !listed.has(rel); });
    const extra = Array.from(listed).filter(function (rel) { return actual.indexOf(rel) === -1; });
    assert(missing.length === 0, 'SOURCES.md does not cover: ' + missing.join(', '));
    assert(extra.length === 0, 'SOURCES.md lists non-existent files: ' + extra.join(', '));
    return 'SOURCES.md covers all ' + actual.length + ' delivered files, each with MIT + training/rewrite authorization';
  },

  verify_license_grants_training_and_rewrite: function () {
    const licensePath = path.join(paths.ROOT, 'LICENSE.md');
    assert(fs.existsSync(licensePath), 'LICENSE.md missing');
    const license = fs.readFileSync(licensePath, 'utf8');
    const required = [
      'MIT License',
      'SPDX-License-Identifier: MIT',
      'AI 模型训练',
      '改写',
      '虚构',
      '不含真实',
      '个人信息',
      '凭证'
    ];
    const lacking = required.filter(function (token) { return !license.includes(token); });
    assert(lacking.length === 0, 'LICENSE.md missing tokens: ' + lacking.join(', '));
    assert(license.includes('Copyright'), 'LICENSE.md missing copyright line');
    return 'LICENSE.md contains MIT text, SPDX identifier, fictional-data statement, training/rewrite grant (' + required.length + ' tokens)';
  },

  verify_delivered_files_contain_no_real_credentials_or_pii: function () {
    const files = relativeFiles();
    let scanned = 0;
    for (const rel of files) {
      const full = path.join(paths.ROOT, rel);
      if (!/\.(js|json|md|wxml|wxss|sh)$/.test(rel)) {
        continue;
      }
      const content = fs.readFileSync(full, 'utf8');
      scanned += 1;
      assert(!/-----BEGIN [A-Z ]*PRIVATE KEY-----/.test(content), 'private key material found in ' + rel);
      assert(!/AKIA[0-9A-Z]{16}/.test(content), 'AWS access key pattern found in ' + rel);
      assert(!/sk-[A-Za-z0-9]{20,}/.test(content), 'API secret key pattern found in ' + rel);
      if (rel.endsWith('mock/api.js')) {
        const phones = content.match(/\b1\d{10}\b/g) || [];
        for (const phone of phones) {
          assert(/^1380000000\d$/.test(phone), 'non-fictional phone number in ' + rel + ': ' + phone);
        }
      }
    }
    const project = JSON.parse(fs.readFileSync(path.join(paths.ROOT, 'workspace/project.config.json'), 'utf8'));
    assert(project.appid === 'touristappid', 'project.config.json must use the WeChat test appid touristappid, got ' + project.appid);
    return 'scanned ' + scanned + ' delivered files: no private keys / cloud keys / API secrets; phones are fictional 1380000000x; appid=touristappid';
  }
};

if (require.main === module) {
  runDirectCli('sources_check', cases);
}

module.exports = {
  moduleName: 'sources_check',
  cases: cases,
  run: function (ctx, opts) {
    return runCases('sources_check', cases, ctx, opts);
  }
};
