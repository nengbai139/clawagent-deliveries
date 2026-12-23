# 初始 workspace（跨端学习轨迹看板）

这是题目起点：依赖、种子数据、服务入口与桌面态骨架已就位，但跨端适配、轨迹接口与新增表单尚未完成。

```bash
npm install
npm run dev      # API: http://127.0.0.1:4000  Web: http://127.0.0.1:5173
# 或生产模式
npm run build && PORT=4000 npm start   # http://127.0.0.1:4000
```

完整需求、接口契约、UI 契约与验收口径见 `challenge/TASK.md`。

修改过程中可以继续使用 `challenge/verifier/check.sh` 自检；参考实现位于 `challenge/reference/`，解题时不要直接拷贝目录结构以外的隐藏约定，按 `TASK.md` 的公开契约实现即可。
