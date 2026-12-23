# 参考解（跨端学习轨迹看板）

```bash
npm install
npm run dev                              # API: http://127.0.0.1:4000  Web: http://127.0.0.1:5173
# 或生产模式（verifier 使用此方式）
npm run build && PORT=4000 npm start     # http://127.0.0.1:4000
```

环境变量见 `.env.example`：`PORT`、`HOST`、`SEED_DIR`、`MAX_TITLE_LENGTH`、`MAX_DURATION_MIN`、`APP_VERSION`、`VITE_PORT`。

实现要点：

- `server.js`：Express 4；启动时读取 `SEED_DIR` 下 `sessions.json` / `tracks.json`；响应按公开字段白名单裁剪，不泄露 `seed_path` / `internal_note`；`POST /api/tracks` 校验字段、未知会话 404、`track_id = 历史最大值 + 1` 并返回 201。
- `src/App.jsx`：`matchMedia('(max-width: 767px)')` 驱动断点；`>=768px` 显示侧栏并隐藏汉堡按钮；`<768px` 隐藏侧栏、显示汉堡按钮与抽屉导航（支持遮罩、关闭按钮、Esc、选择会话后自动收起）；会话与轨迹联动、新增轨迹成功后局部更新列表。
- `src/styles.css`：桌面双栏（260px 侧栏 + 主内容）；`<=767px` 单栏、无横向溢出。
