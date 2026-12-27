# Windows 构建说明

- 交付环境未安装 Unity Editor，因此**未提交**预编译 Windows 二进制包（`Builds/RelicGuardian_win64.zip`）。
  这是一处与投标方案 §3「兜底」条款的偏差，原因与二进制体积/环境有关；源码仍是主验入口。
- 在装有 Unity 2022.3 LTS 的机器上可一条命令复现构建：

```bash
Unity.exe -batchmode -nographics -quit \
  -projectPath relic-guardian/UnityProject \
  -executeMethod RelicGuardian.EditorTools.BuildScript.BuildWindows \
  -logFile -
```

- 输出：`relic-guardian/Builds/RelicGuardian_win64/RelicGuardian.exe`。
- 主验入口请按 `README.md` 在 Unity 2022.3 LTS 中打开 `UnityProject/` 并运行场景 `Assets/Scenes/Level1_5.unity`。
