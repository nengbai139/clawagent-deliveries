# 素材来源与授权说明（`product-showcase-3d/assets/`）

题号：`#03803` ｜ 订单：`12814` ｜ 产品：`HALO 01 桌面氛围灯`（虚构品牌 Lumen Atelier）

本交付包内全部产品模型、贴图与参考图均为**本单独立制作**：
由 `scripts/build_assets.py` 以固定种子 `SEED=3803` 程序化生成，无外部下载、
无真实商品数据、无个人隐私、无有效凭证、无第三方受限内容。

| 文件 | 来源 | 许可证 | 可改写 | 可训练 | 生成方式 | SHA-256 |
|---|---|---|---|---|---|---|
| `reference.png` | 本单自建（程序化绘制，虚构产品） | CC0-1.0 | 是 | 是 | `scripts/build_assets.py::render_reference` | `31ef6ea58b082c4272f8418be8f6b2fd6ac79bab5ddd9f5e0a9dbcfc4cfb658e` |
| `product-model.glb` | 本单自建（程序化建模，虚构产品） | CC0-1.0 | 是 | 是 | `scripts/build_assets.py::build_glb` | `177633bb5ae541ff3087b08b8602e413a1fb7b0968f2fc202ed35c33d271a27f` |
| `texture-diffuse.png` | 本单自建（程序化噪声贴图） | CC0-1.0 | 是 | 是 | `scripts/build_assets.py::render_texture` | `49f2785fc256c552460124befb9b2b1e3b76c3d5d8f1ab36848117db9a2ed24b` |

## 第三方运行库（非素材，随包 vendored）

| 文件 | 来源 | 许可证 | 可改写 | 可训练 | 说明 |
|---|---|---|---|---|---|
| `../solution/vendor/three.module.min.js` 及 `../solution/vendor/addons/` | three.js r160（`three@0.160.0`，npm 包内 build 与 examples/jsm 原样拷贝） | MIT（见 `../solution/vendor/LICENSE.three.txt`） | 是 | 是 | MIT 许可证授予复制、修改、分发许可，未限制模型训练用途；随附版权与许可声明 |

## 声明

- 许可覆盖 AI 模型训练与评测，并允许改写、再加工与再分发；自建素材按 CC0-1.0 放弃著作权。
- 如未来替换任一素材，必须同步更新本表、`manifest.json` 中的 SHA-256 与 `scripts/check_deliverable.py` 的校验结果。
- 复现生成：`python3 product-showcase-3d/scripts/build_assets.py`（固定种子，输出逐字节一致）。
