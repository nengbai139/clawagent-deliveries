# 子任务依赖图

```mermaid
flowchart TD
    M1["M1 环境与虚构种子<br/>检查点: setup.sh 空库 0 表 / seed 3+6+60"]
    M2["M2 迁移与聚合参考解<br/>检查点: up=6 表 3 索引 / down=0 表"]
    M3["M3 判分测试与 judge<br/>检查点: solution=YES / empty=NO"]
    M4["M4 变异测试<br/>检查点: 53 变异体 / 杀死 53 / 100.0%"]
    M5["M5 里程碑·审计·授权文档<br/>检查点: 6 项交付文档齐全"]
    M6["M6 全量复跑与提交<br/>检查点: pytest 全绿 + git commit"]

    M1 --> M2
    M2 --> M3
    M3 --> M4
    M2 --> M5
    M4 --> M5
    M3 --> M6
    M5 --> M6
```

依赖关系与 `task/milestones.md` 的「依赖」列一一对应：

- `M1` 无依赖；
- `M2` 依赖 `M1`；
- `M3` 依赖 `M2`；
- `M4` 依赖 `M3`；
- `M5` 依赖 `M2`、`M4`；
- `M6` 依赖 `M3`、`M5`。
