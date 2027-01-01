package verify

import (
	"context"
	"net/http"
	"os"
	"path/filepath"
	"time"
)

// CheckWorkspaceFails 确认「初始 workspace 跑 verifier 必须失败」，并且 4 处重构缺陷真实存在且可被检出：
//
//	缺陷 1（表未拆分）   ：旧库只有 members 单表；GET /api/v1/members/1 同时返回资料字段与账单字段；
//	缺陷 2（路由未拆分） ：没有 member_svc/billing_svc 目录，GET /api/v1/billing/accounts 返回 404；
//	缺陷 3/4（双写未隔离 + 无事务边界）：PUT 非法 billing_status → 500，但 status 已被改掉（部分提交）。
//
// 本检查 PASS 表示「初始工程确实不合格（应被 verifier 判失败）」。
func CheckWorkspaceFails(ctx context.Context, root, workspaceDir string) Result {
	const name = "CHECK 5 workspace_fails"
	if !isDir(workspaceDir) {
		return fail(name, "workspace 目录不存在: %s", relPath(root, workspaceDir))
	}
	work, err := os.MkdirTemp("", "verify-c5-*")
	if err != nil {
		return fail(name, "mktemp: %v", err)
	}
	defer os.RemoveAll(work)

	// 1) migrate_up 检查必须失败（workspace 没有任何迁移脚本）。
	upRes := CheckMigrateUp(ctx, root, workspaceDir)
	if upRes.Pass {
		return fail(name, "初始 workspace 竟然通过了 CHECK 1 migrate_up")
	}
	// 2) 拆分后的双服务必须不存在 / 编译不过。
	if _, err := BuildCandidate(ctx, workspaceDir, work); err == nil {
		return fail(name, "初始 workspace 竟然能编译出 member_svc/billing_svc")
	}
	for _, d := range []string{"member_svc", "billing_svc"} {
		if isDir(filepath.Join(workspaceDir, d)) {
			return fail(name, "初始 workspace 不应包含 %s/ 目录", d)
		}
	}

	// 3) 启动初始单体，动态验证 4 处缺陷。
	bin := filepath.Join(work, "membership_svc")
	if err := goBuild(ctx, workspaceDir, "./cmd/server", bin); err != nil {
		return fail(name, "初始 workspace 单体编译失败: %v", err)
	}
	wsDB := filepath.Join(work, "workspace.db")
	svc, err := startService(bin, "membership_svc", "MEMBERSHIP_ADDR", map[string]string{"MEMBERSHIP_DB": wsDB})
	if err != nil {
		return fail(name, "启动初始单体失败: %v", err)
	}
	defer svc.Stop()
	if _, err := svc.WaitHealthy(5 * time.Second); err != nil {
		return fail(name, "%v", err)
	}

	// 缺陷 1：单表混合字段。
	code, obj, err := fetchObject(ctx, svc.URL+"/api/v1/members/1")
	if err != nil || code != http.StatusOK {
		return fail(name, "初始单体 GET /api/v1/members/1: code=%d err=%v", code, err)
	}
	for _, k := range []string{"name", "email", "plan_code", "balance_cents", "billing_status"} {
		if _, ok := obj[k]; !ok {
			return fail(name, "缺陷1 未复现：旧接口响应缺少混合字段 %q", k)
		}
	}
	db, err := openSQLite(wsDB)
	if err != nil {
		return fail(name, "打开初始库失败: %v", err)
	}
	tables, err := listTables(db)
	if err != nil {
		db.Close()
		return fail(name, "读取初始库表清单失败: %v", err)
	}
	db.Close()
	if len(tables) != 1 || tables[0] != "members" {
		return fail(name, "缺陷1 未复现：初始库表应为单个 members，实际=%v", tables)
	}

	// 缺陷 2：没有 billing 路由。
	r, err := HTTPDo(ctx, http.MethodGet, svc.URL+"/api/v1/billing/accounts", nil)
	if err != nil {
		return fail(name, "GET /api/v1/billing/accounts: %v", err)
	}
	if r.Status != http.StatusNotFound {
		return fail(name, "缺陷2 未复现：初始单体 /api/v1/billing/accounts 返回 %d（期望 404）", r.Status)
	}

	// 缺陷 3/4：双写未隔离 + 无事务边界 ⇒ 部分提交。
	r, err = HTTPDo(ctx, http.MethodPut, svc.URL+"/api/v1/members/1/status", map[string]string{"status": "suspended", "billing_status": "bogus"})
	if err != nil {
		return fail(name, "PUT /api/v1/members/1/status: %v", err)
	}
	if r.Status < 400 {
		return fail(name, "缺陷3/4 未复现：非法 billing_status 的 PUT 返回 %d（期望报错）", r.Status)
	}
	_, after, err := fetchObject(ctx, svc.URL+"/api/v1/members/1")
	if err != nil {
		return fail(name, "PUT 后 GET /api/v1/members/1: %v", err)
	}
	st, _ := jsonString(after["status"])
	bs, _ := jsonString(after["billing_status"])
	if st != "suspended" || bs != "current" {
		return fail(name, "缺陷3/4 未复现：期望部分提交（status=suspended 已落库、billing_status=current 未变），实际 status=%q billing_status=%q", st, bs)
	}

	return pass(name, "初始 workspace 被 verifier 判失败（CHECK 1=%s）；4 处缺陷动态复现："+
		"单表 members 混放资料+账单字段；/api/v1/billing/accounts=404 且无 member_svc/billing_svc；"+
		"非法 billing_status 的 PUT=%d 但 status 已变成 suspended（无事务边界、部分提交）",
		"FAIL", r.Status)
}
