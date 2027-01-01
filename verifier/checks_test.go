// Package verifier 是订单 18911 的 verifier 测试套件。
//
// 本文件是 8 条 CHECK（verify.sh 逐条调用）：
//
//	CHECK 1 migrate_up           CHECK 5 workspace_fails
//	CHECK 2 migrate_down         CHECK 6 reference_passes
//	CHECK 3 transaction_atomicity CHECK 7 migration_perf
//	CHECK 4 routing              CHECK 8 service_stability
package verifier

import (
	"context"
	"path/filepath"
	"testing"
	"time"

	"verifier/internal/verify"
)

func repoRoot(t *testing.T) string {
	t.Helper()
	root, err := verify.RepoRoot()
	if err != nil {
		t.Fatalf("locate repo root: %v", err)
	}
	return root
}

func checkCtx(t *testing.T) context.Context {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
	t.Cleanup(cancel)
	return ctx
}

func mustPass(t *testing.T, res verify.Result) {
	t.Helper()
	if !res.Pass {
		t.Fatalf("%s", res.String())
	}
	t.Log(res.String())
}

func refDir(root string) string  { return filepath.Join(root, "reference") }
func workDir(root string) string { return filepath.Join(root, "workspace") }

// CHECK 1：migrate_up.sql 在全新空库（旧 schema+种子+随机扰动）上生成两张新表、删除旧表、数据逐行一致。
func TestCheck1_MigrateUp(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckMigrateUp(checkCtx(t), root, refDir(root)))
}

// CHECK 2：migrate_down.sql 回滚后旧表与数据完整还原，且 up→down→up 可重复。
func TestCheck2_MigrateDown(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckMigrateDown(checkCtx(t), root, refDir(root)))
}

// CHECK 3：双写事务边界 —— 成功双写两库一致，任一步失败两库均无部分提交。
func TestCheck3_TransactionAtomicity(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckAtomicity(checkCtx(t), root, refDir(root)))
}

// CHECK 4：路由拆分契约 —— member_svc / billing_svc 字段隔离、过滤、404、未迁移 404、随机哨兵行可见。
func TestCheck4_Routing(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckRouting(checkCtx(t), root, refDir(root)))
}

// CHECK 5：初始 workspace 必须被 verifier 判失败，且 4 处重构缺陷动态可复现。
func TestCheck5_WorkspaceFails(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckWorkspaceFails(checkCtx(t), root, workDir(root)))
}

// CHECK 6：参考解必须全通过（3 个 Go 模块 go test ./... + 候选评分器 6/6 PASS）。
func TestCheck6_ReferencePasses(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckReferencePasses(checkCtx(t), root, refDir(root)))
}

// CHECK 7：20,000 行旧库 × 5 轮全新空库迁移，中位耗时 ≤ 5 秒且数据校验和一致。
func TestCheck7_MigrationPerf(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckMigrationPerf(checkCtx(t), root, refDir(root)))
}

// CHECK 8：连续 3 轮启动稳定（/healthz ≤ 5s，干净退出）+ 100 请求首轮 5xx ≤ 5%、重试后零失败。
func TestCheck8_ServiceStability(t *testing.T) {
	root := repoRoot(t)
	mustPass(t, verify.CheckServiceStability(checkCtx(t), root, refDir(root)))
}
