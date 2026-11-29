// SVG → PNG（可选）：把离线渲染的看板截图转成 PNG。
//
// ⚠️ **这一步不是必需的**：SVG 本身就是可用的截图（浏览器 / GitHub 都能打开），
//    PNG 只是方便贴到文档/IM 里。转换需要两个**一次性**的 Node 依赖
//    （不进入 Python 依赖，也不进镜像）：
//
//        mkdir -p /tmp/msp-svg2png && cd /tmp/msp-svg2png
//        npm install @resvg/resvg-js wawoff2 @fontsource/noto-sans-sc
//        node -e "const {decompress}=require('wawoff2');const fs=require('fs');"  # 见下
//
//    字体：@fontsource/noto-sans-sc 里是 woff2 分片，resvg 只吃 ttf/otf
//    ⇒ 先用 wawoff2 解压成 ttf：
//
//        node - <<'EOF'
//        const {decompress}=require('wawoff2'),fs=require('fs');
//        for (const n of ['noto-sans-sc-chinese-simplified-400-normal','noto-sans-sc-latin-400-normal'])
//          fs.writeFileSync(`fonts/${n}.ttf`, Buffer.from(await decompress(fs.readFileSync(`node_modules/@fontsource/noto-sans-sc/files/${n}.woff2`))));
//        EOF
//
// 用法：
//        node scripts/svg_to_png.mjs <svg 路径> <png 路径> [字体目录]

import { Resvg } from '@resvg/resvg-js';
import { readFileSync, writeFileSync } from 'fs';
import { resolve } from 'path';

const [, , input, output, fontDir = 'fonts'] = process.argv;
if (!input || !output) {
  console.error('用法：node scripts/svg_to_png.mjs <svg> <png> [字体目录]');
  process.exit(2);
}

const svg = readFileSync(input, 'utf8');
const resvg = new Resvg(svg, {
  fitTo: { mode: 'width', value: 1600 },
  font: {
    fontFiles: [
      resolve(fontDir, 'noto-sans-sc-chinese-simplified-400-normal.ttf'),
      resolve(fontDir, 'noto-sans-sc-latin-400-normal.ttf'),
    ],
    loadSystemFonts: true,
    defaultFontFamily: 'Noto Sans SC',
  },
});
writeFileSync(output, resvg.render().asPng());
console.log(`已生成 ${output}`);
