# 素材来源与授权说明

- 适用交付目录：`news-portal/`（订单 8424）
- 更新日期：2026-12-25
- 授权口径：全部素材均为本项目**自绘 / 脚本生成 / 手写**，不含第三方截图、图库、字体或新闻内容；许可证为 **CC0 1.0 Universal（公共领域贡献，无署名要求）**，**明确允许用于 AI 模型训练**，**明确允许改写、裁剪、重绘与再分发**。
- 素材之外的数据：`solution/js/data.js` 中 12 条新闻、栏目、机构名与人物均为**完全虚构**，由本项目逐条撰写，同样按 CC0-1.0 授权并允许训练与改写；不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
- 运行时无外部资源：页面不加载任何外部 CDN、字体、图片或接口。

## 授权表

| 文件名 | 来源 | 许可证 | 是否允许训练 | 是否允许改写 | SHA-256 |
|---|---|---|---|---|---|
| `assets/reference-home.png` | 本项目自绘：`scripts/generate_assets.py` 纯 Python 标准库生成（1200×1000） | CC0-1.0 | 允许 | 允许 | `cd3f7198bf8f6dd7f8a3e4f33f7f86234a2b95fe56b36d045432c2815fa41f6d` |
| `assets/reference-detail.png` | 本项目自绘：`scripts/generate_assets.py` 纯 Python 标准库生成（1200×1000） | CC0-1.0 | 允许 | 允许 | `740b21f23bb7038227f2f3d0c23f0abc82b7f540e73562dc73bcc93b09ff25e4` |
| `solution/assets/logo.svg` | 本项目手写 SVG 矢量标志（`<path>`/`<circle>`/`<rect>` 均为原创坐标） | CC0-1.0 | 允许 | 允许 | `71c977c0e3fc5c2c9fdba43da93d2fad3111311d54869e6251f3f9f255e76fde` |
| `solution/js/data.js`（虚构新闻数据） | 本项目逐条撰写，人物/机构/事件均虚构 | CC0-1.0 | 允许 | 允许 | 以仓库提交为准 |

## 可追溯与复现

参考图可用下列命令重新生成，输出字节与上表 SHA-256 一致：

```bash
cd news-portal && python3 scripts/generate_assets.py
```

`assets/LICENSE.assets.md` 与两张参考图、`logo.svg` 随交付包一起分发；缺失来源、许可证、禁止训练或禁止改写任意一项即视为第 4 条验收标准不通过。
