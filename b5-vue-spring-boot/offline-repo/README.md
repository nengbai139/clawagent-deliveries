# offline-repo（可选依赖缓存目录）

为了避免把数百 MB 的依赖二进制提交进 Git 仓库，本目录**不预置**缓存内容；
需要离线复跑时，在可联网环境执行：

```bash
bash scripts/prepare-offline.sh
```

脚本会在本目录生成：

- `offline-repo/m2/`：Maven 本地仓库缓存（参考解、workspace、另一套实现的全部依赖）
- `offline-repo/npm-cache/`：npm 缓存（前端与 verifier 依赖）

随后 `verifier/verify.sh` 会自动检测这两个目录并优先使用；加 `OFFLINE=1` 时额外启用
`mvn -o` 与 `npm --offline`：

```bash
OFFLINE=1 bash verifier/verify.sh
```

注意：

1. Maven Wrapper 自身首次运行会下载 Maven 3.9.9 到 `~/.m2/wrapper`；离线环境请先缓存
   该发行包，或使用系统预装的 Maven 3.9+（`MVN_CMD=mvn bash verifier/verify.sh`）。
2. 未检测到 `offline-repo/m2` 与 `offline-repo/npm-cache` 时，`verify.sh` 照常在联网
   环境从 Maven Central / npm registry 拉取依赖；不需要任何账号或密钥。
