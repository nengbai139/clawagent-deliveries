#!/usr/bin/env node
'use strict';

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { createCard } = require('./common.cjs');

function readJson(file, card, id) {
  try {
    const value = JSON.parse(fs.readFileSync(file, 'utf8'));
    card.add(id, true, 'valid JSON');
    return value;
  } catch (err) {
    card.add(id, false, err.message);
    return null;
  }
}

function main() {
  const targetArg = process.argv[2];
  if (!targetArg) {
    console.error('usage: deploy_check.cjs <target-workspace-dir>');
    process.exitCode = 1;
    return;
  }
  const target = path.resolve(targetArg);
  const card = createCard('deploy');

  const appJson = readJson(path.join(target, 'app.json'), card, 'manifest.app_json_valid');
  const project = readJson(
    path.join(target, 'project.config.json'),
    card,
    'manifest.project_config_valid'
  );

  const appJs = path.join(target, 'app.js');
  let appJsOk = fs.existsSync(appJs);
  let appJsDetail = appJsOk ? 'exists' : 'missing';
  if (appJsOk) {
    const check = spawnSync(process.execPath, ['--check', appJs], { encoding: 'utf8' });
    appJsOk = check.status === 0;
    appJsDetail = appJsOk ? 'syntax ok' : String(check.stderr || 'syntax error').trim();
  }
  card.add('manifest.app_js_loadable', appJsOk, appJsDetail);

  if (project) {
    card.add('config.no_real_appid', project.appid === 'touristappid', `appid=${project.appid}`);
    card.add(
      'config.miniprogram_project',
      project.compileType === 'miniprogram' &&
        typeof project.miniprogramRoot === 'string' &&
        project.miniprogramRoot.length > 0,
      `compileType=${project.compileType} miniprogramRoot=${project.miniprogramRoot}`
    );
  } else {
    card.add('config.no_real_appid', false, 'project.config.json unreadable');
    card.add('config.miniprogram_project', false, 'project.config.json unreadable');
  }

  if (!appJson) {
    card.add('subpackages.present', false, 'app.json unreadable');
    card.finish();
    return;
  }

  const subpackages = Array.isArray(appJson.subpackages) ? appJson.subpackages : [];
  card.add('subpackages.present', subpackages.length >= 1, `count=${subpackages.length}`);

  subpackages.forEach((entry, index) => {
    const item = entry || {};
    const root = typeof item.root === 'string' ? item.root : '';
    const segments = root.split('/');
    const rootLooksNormalized =
      root.endsWith('/') &&
      !root.startsWith('/') &&
      root.length > 1 &&
      !segments.includes('..');

    let dirExists = false;
    let dirIsDirectory = false;
    if (rootLooksNormalized) {
      const rootDir = path.join(target, root);
      dirExists = fs.existsSync(rootDir);
      dirIsDirectory = dirExists && fs.statSync(rootDir).isDirectory();
    }
    card.add(
      `subpackage[${index}].root_matches_directory`,
      rootLooksNormalized && dirExists && dirIsDirectory,
      `root="${root}" dirExists=${dirExists} dirIsDirectory=${dirIsDirectory}`
    );

    const pages = Array.isArray(item.pages) ? item.pages : [];
    const missing = [];
    let pagesOk = pages.length >= 1;
    for (const page of pages) {
      const rel = typeof page === 'string' ? page : '';
      const relSegments = rel.split('/');
      const relOk =
        rel.length > 0 && !rel.startsWith('/') && !relSegments.includes('..');
      const jsPath = path.join(target, root, `${rel}.js`);
      const wxmlPath = path.join(target, root, `${rel}.wxml`);
      if (!relOk || !fs.existsSync(jsPath) || !fs.existsSync(wxmlPath)) {
        pagesOk = false;
        missing.push(rel || '(empty)');
      }
    }
    card.add(
      `subpackage[${index}].pages_files_exist`,
      pagesOk,
      `pages=${pages.join(',') || '(none)'} missing=${missing.join(',') || 'none'}`
    );
  });

  const mainPages = Array.isArray(appJson.pages) ? appJson.pages : [];
  const missingMain = [];
  let mainOk = mainPages.length >= 1;
  for (const page of mainPages) {
    const rel = typeof page === 'string' ? page : '';
    const jsPath = path.join(target, `${rel}.js`);
    const wxmlPath = path.join(target, `${rel}.wxml`);
    if (!rel || !fs.existsSync(jsPath) || !fs.existsSync(wxmlPath)) {
      mainOk = false;
      missingMain.push(rel || '(empty)');
    }
  }
  card.add(
    'pages.main_pages_exist',
    mainOk,
    `pages=${mainPages.join(',') || '(none)'} missing=${missingMain.join(',') || 'none'}`
  );

  card.finish();
}

main();