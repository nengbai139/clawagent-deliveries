# 素材来源与授权说明 · KERN 01（#03800）

本目录全部产品、品牌、文案、模型、贴图与参考图均为**虚构自建**：
- 素材重建脚本：`scripts/build_assets.py`（Python 3 标准库，固定种子 / 确定性输出，重复运行字节一致）。
- 授权覆盖：**AI 模型训练与评测**，并**允许改写加工**（CC0-1.0）。
- 不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。

## 自建素材授权表

| 文件（相对 `assets/`） | 来源 | 许可证 | 可改写 | 可训练 | 覆盖 AI 训练与评测 | SHA-256 |
|---|---|---|---|---|---|---|
| `reference.png` | 程序化自建（`scripts/build_assets.py::build_reference`，固定种子 0x0380_0004） | CC0-1.0 | 是 | 是 | 是 | `2bab5f88978ae1694bccd5f859e8da3802f4760730366ee1cd83ca84e3496edf` |
| `model.glb` | 程序化自建 glTF 2.0（`scripts/build_assets.py::build_model`，纯标准库写入 9 节点 / 3 材质槽） | CC0-1.0 | 是 | 是 | 是 | `4377dd42c59e09701efe2f9bb1129a833eec1b016fa01acbb06704556d521c59` |
| `textures/ceramic-mist.png` | 程序化自建（`scripts/build_assets.py::build_ceramic_mist`，seed 0xCE7A0380） | CC0-1.0 | 是 | 是 | 是 | `a6750088378e153d3667dc82c5b4c2cde0859e4f230c106d10ebabd6f59e7c44` |
| `textures/walnut-grain.png` | 程序化自建（`scripts/build_assets.py::build_walnut_grain`，seed 0x3A1F0380） | CC0-1.0 | 是 | 是 | 是 | `49243bbb98c7ee54b5be7883e8d4547089b3bef1569d3897573f60fc5aee42b4` |
| `textures/brushed-steel.png` | 程序化自建（`scripts/build_assets.py::build_brushed_steel`，seed 0x57EE0380） | CC0-1.0 | 是 | 是 | 是 | `a0534b09635d693438c4b24c00915467374f60d42fdaddb2d247ecca31de0224` |

说明：CC0-1.0 为公有领域贡献，不保留任何权利，允许复制、修改、分发、商用，并用于 AI 模型训练与评测；
素材可逐字节由 `python3 scripts/build_assets.py` 重建（交付自检第 6 项会对比两次重建与已提交文件的字节）。

## 第三方运行库（非本单创作，随包附许可证）

| 文件 | 来源 | 版本 | 许可证 | 可改写 | 可训练 | 许可证文件 |
|---|---|---|---|---|---|---|
| `solution/vendor/three.module.min.js` | three.js 官方 npm 包 `three@0.160.0`（`build/three.module.min.js`） | 0.160.0 | MIT | 是 | 是 | `solution/vendor/THREE.LICENSE.txt` |
| `solution/vendor/addons/loaders/GLTFLoader.js` | 同上（`examples/jsm/loaders/GLTFLoader.js`） | 0.160.0 | MIT | 是 | 是 | `solution/vendor/THREE.LICENSE.txt` |
| `solution/vendor/addons/utils/BufferGeometryUtils.js` | 同上（`examples/jsm/utils/BufferGeometryUtils.js`） | 0.160.0 | MIT | 是 | 是 | `solution/vendor/THREE.LICENSE.txt` |

## 未使用声明

- 未使用任何真实品牌、商标、摄影图、扫描模型或付费素材。
- 全部虚构产品规格（H 217 mm / D 116 mm / 研磨 1–24 档）仅用于题目演示。
