# 初始 workspace（迁移前）

- `backend/`：Spring Boot 3.3.5 + MyBatis 3 + Flyway + H2（MODE=MySQL）/ MySQL 8
- `frontend/`：Vue 3.4 + Vite 5 + Vitest
- `migrations/`：当前只有 `V1__init.sql`（遗留表结构 + 6 条遗留订单快照）

## 启动（默认 H2，无需 Docker）

```bash
cd workspace/backend
./mvnw -q -DskipTests package
java -jar target/app.jar --server.port=8080
# 健康检查
curl -s http://127.0.0.1:8080/api/products
```

不要提交 `target/`、`node_modules/`、`data/`（已在 `.gitignore`）。

## 前端

```bash
cd workspace/frontend
npm install
npm run dev     # http://127.0.0.1:5173，/api 代理到 127.0.0.1:8080
```

## 可选：MySQL 8

```bash
cd task-09877 && docker compose up -d
cd workspace/backend
java -jar target/app.jar \
  --spring.datasource.url='jdbc:mysql://127.0.0.1:3306/shop?useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=UTC' \
  --spring.datasource.username=shop --spring.datasource.password=shop_local_dev \
  --spring.datasource.driver-class-name=com.mysql.cj.jdbc.Driver
```

任务要求见 `task-09877/TASK.md`。
