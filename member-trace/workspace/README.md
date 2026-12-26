# 初始 workspace

本目录是题目交给作答者的起始工程（前后端可编译启动，核心业务逻辑为 TODO）。

- 需求与接口口径：`../requirements/brief.md`
- 数据库迁移与种子数据已就绪：`backend/src/main/resources/db/migration/V1__init.sql`
- 参考解：`../solution/`
- 独立验证器：`../verifier/`

## 启动骨架

```bash
cd backend && mvn -q -DskipTests package
java -jar target/member-trace-backend-0.0.1-SNAPSHOT.jar
# GET http://127.0.0.1:8080/api/health -> {"code":"ok",...}

cd ../frontend && npm install && npm run dev   # http://127.0.0.1:5173
```

骨架启动后 `/api/membership/*` 返回 `501 not_implemented`，等待实现。
