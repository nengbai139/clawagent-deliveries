# 素材来源与授权表（assets/LICENSE.assets.md）

本题全部产品素材均为**虚构自建**，不含真实生产数据、个人隐私、有效凭证或无权对外交付的第三方内容。
模型、贴图与参考图由 `scripts/build_assets.py` 使用 Python 标准库、固定随机种子程序化生成；
允许 AI 模型训练、允许任意改写/再分发，无需署名（CC0-1.0）。

## 1. 素材清单（逐文件）

| 文件名 | 路径 | 来源 | 许可证 | 可改写 | 可训练 | 备注 |
|---|---|---|---|---|---|---|
| product.glb | `assets/product.glb` | 自建：`scripts/build_assets.py` 程序化生成（几何体 AURA Mini，单 mesh，材质 slot `body`/`accent`） | CC0-1.0 | 是 | 是 | 无外部 URI，BIN 内嵌；虚构产品，非真实商品 |
| ceramic.png | `assets/textures/ceramic.png` | 自建：`scripts/build_assets.py`（固定种子 0xCE4A0001） | CC0-1.0 | 是 | 是 | 256×256 陶瓷白漫反射贴图 |
| brushed-metal.png | `assets/textures/brushed-metal.png` | 自建：`scripts/build_assets.py`（固定种子 0xB4A50002） | CC0-1.0 | 是 | 是 | 256×256 拉丝铝漫反射贴图 |
| terrazzo.png | `assets/textures/terrazzo.png` | 自建：`scripts/build_assets.py`（固定种子 0x7E220003） | CC0-1.0 | 是 | 是 | 256×256 水磨石漫反射贴图 |
| reference.png | `assets/reference.png` | 自建：`scripts/build_assets.py`（程序化插画，种子 0x03797004） | CC0-1.0 | 是 | 是 | 960×540 设计参考图（构图/配色/材质色板） |

## 2. 第三方运行时库（非素材，但随包分发）

| 文件名 | 路径 | 来源 | 许可证 | 可改写 | 可训练 | 备注 |
|---|---|---|---|---|---|---|
| three.module.min.js | `solution/vendor/three.module.min.js` | three.js 0.160.0（npm `three@0.160.0`，MIT） | MIT | 是 | 是 | 本地 vendored，无 CDN 运行时请求 |
| OrbitControls.js | `solution/vendor/addons/controls/OrbitControls.js` | three.js 0.160.0 examples/jsm | MIT | 是 | 是 | 同上 |
| GLTFLoader.js | `solution/vendor/addons/loaders/GLTFLoader.js` | three.js 0.160.0 examples/jsm | MIT | 是 | 是 | 同上 |
| BufferGeometryUtils.js | `solution/vendor/addons/utils/BufferGeometryUtils.js` | three.js 0.160.0 examples/jsm | MIT | 是 | 是 | 同上 |
| THREE.LICENSE.txt | `solution/vendor/THREE.LICENSE.txt` | three.js 0.160.0 许可证原文 | MIT | 是 | 是 | Copyright © 2010-2023 three.js authors |

## 3. 可重建性

```bash
cd product-showcase-3d
python3 scripts/build_assets.py --out /tmp/showcase-assets-check
```

同一环境下重复生成得到**逐字节一致**的 GLB 与 PNG；跨 zlib 版本时 PNG 压缩字节可能不同、
但解码后的像素完全一致；GLB 为无压缩二进制，始终逐字节一致。
校验逻辑见 `scripts/verify_delivery.py` 与 `tests/showcase3d/test_showcase_delivery.py`。
