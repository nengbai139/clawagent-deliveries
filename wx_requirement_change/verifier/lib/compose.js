'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');

function copyTree(src, dest) {
  const stat = fs.statSync(src);
  if (stat.isDirectory()) {
    fs.mkdirSync(dest, { recursive: true });
    for (const name of fs.readdirSync(src)) {
      copyTree(path.join(src, name), path.join(dest, name));
    }
    return;
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.copyFileSync(src, dest);
}

// 把初始 workspace 复制到临时目录，再把候选实现（overlay）覆盖上去。
// overlayDir 为 null 时表示不做任何实现（空白初始状态）。
function compose(overlayDir, workspaceDir) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'wxrc-'));
  copyTree(workspaceDir, tmp);
  if (overlayDir) {
    copyTree(overlayDir, tmp);
  }
  return tmp;
}

function remove(dir) {
  if (dir && fs.existsSync(dir)) {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

module.exports = {
  compose: compose,
  remove: remove,
  copyTree: copyTree
};
