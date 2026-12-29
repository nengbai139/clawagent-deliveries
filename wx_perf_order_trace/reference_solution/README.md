# 参考解

`pages/index/index.js` 为 `workspace/pages/index/index.js` 的修复版完整文件：

- `Promise.all` 并行拉取 500 条订单，单个订单失败最多重试 3 次；
- 进入页面仅调用 2 次 `setData`（初始化状态 + 一次性写回首屏 20 条）；
- 滚动到底每次追加 20 条，保留价格格式化、点击跳转与详情页契约；
- 不匹配变量名/注释，verifier 只校验行为与指标。

替换方式见 `TASK.md` 的 `--solution` 参数，或用测试套件复跑。
