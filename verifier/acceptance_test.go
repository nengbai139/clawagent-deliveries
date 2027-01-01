package verifier

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"sort"
	"strings"
	"testing"

	"verifier/internal/verify"
)

// TestStandard1_DeliverablesComplete 对应验收标准 1：
// 一道完整的「Go 微服务·重构迁移」题 —— 任务说明、初始 workspace、参考解、verifier 四类工件齐全且可编译/自测通过。
func TestStandard1_DeliverablesComplete(t *testing.T) {
	root := repoRoot(t)
	ctx := checkCtx(t)
	required := []string{
		// 任务说明（题目正文在 workspace/README.md；交付说明在 docs/orders/18911.md）
		"workspace/README.md",
		"docs/orders/18911.md",
		// 初始 workspace（单体 membership_svc）
		"workspace/go.mod", "workspace/go.sum",
		"workspace/cmd/server/main.go",
		"workspace/internal/store/store.go", "workspace/internal/store/store_test.go",
		"workspace/internal/router/router.go", "workspace/internal/router/router_test.go",
		"workspace/fixtures/schema.sql", "workspace/fixtures/seed.sql", "workspace/fixtures/fixtures.go",
		// 参考解（拆分后的 member_svc + billing_svc + 迁移脚本 + 本地工具）
		"reference/README.md",
		"reference/migrate_up.sql", "reference/migrate_down.sql",
		"reference/go.mod", "reference/go.sum", "reference/cmd/migrate/main.go",
		"reference/member_svc/go.mod", "reference/member_svc/go.sum",
		"reference/member_svc/cmd/server/main.go",
		"reference/member_svc/internal/store/store.go", "reference/member_svc/internal/store/store_test.go",
		"reference/member_svc/internal/router/router.go", "reference/member_svc/internal/router/router_test.go",
		"reference/member_svc/internal/billingclient/client.go",
		"reference/billing_svc/go.mod", "reference/billing_svc/go.sum",
		"reference/billing_svc/cmd/server/main.go",
		"reference/billing_svc/internal/store/store.go", "reference/billing_svc/internal/store/store_test.go",
		"reference/billing_svc/internal/router/router.go", "reference/billing_svc/internal/router/router_test.go",
		"reference/scripts/dev_up.sh", "reference/scripts/dev_down.sh",
		// verifier
		"verifier/verify.sh", "verifier/go.mod", "verifier/go.sum", "verifier/README.md",
		"verifier/checks_test.go", "verifier/acceptance_test.go",
		"verifier/fixtures/legacy_schema.sql", "verifier/fixtures/legacy_seed.sql",
		// 来源与授权
		"SOURCES.md", "LICENSE.md",
	}
	var missing []string
	for _, rel := range required {
		if _, err := os.Stat(filepath.Join(root, filepath.FromSlash(rel))); err != nil {
			missing = append(missing, rel)
		}
	}
	if len(missing) > 0 {
		t.Fatalf("缺少交付工件: %v", missing)
	}

	// 任务说明必须覆盖：背景/4 处重构目标/交付物目录约定/接口契约/环境变量/验收标准。
	taskRaw, err := os.ReadFile(filepath.Join(root, "workspace", "README.md"))
	if err != nil {
		t.Fatalf("read workspace/README.md: %v", err)
	}
	task := string(taskRaw)
	for _, kw := range []string{
		"重构目标", "member_profiles", "billing_accounts",
		"migrate_up.sql", "migrate_down.sql",
		"/api/v1/members", "/api/v1/billing/accounts",
		"MEMBER_SVC_ADDR", "BILLING_SVC_ADDR", "BILLING_BASE_URL", "MEMBER_DB", "BILLING_DB",
		"事务", "验收标准", "not_migrated",
	} {
		if !strings.Contains(task, kw) {
			t.Errorf("任务说明 workspace/README.md 缺少关键词 %q", kw)
		}
	}

	// workspace 的旧库夹具必须与 verifier 自己维护的可信夹具逐字节一致。
	for _, pair := range [][2]string{
		{"workspace/fixtures/schema.sql", "verifier/fixtures/legacy_schema.sql"},
		{"workspace/fixtures/seed.sql", "verifier/fixtures/legacy_seed.sql"},
	} {
		a, err := os.ReadFile(filepath.Join(root, filepath.FromSlash(pair[0])))
		if err != nil {
			t.Fatalf("read %s: %v", pair[0], err)
		}
		b, err := os.ReadFile(filepath.Join(root, filepath.FromSlash(pair[1])))
		if err != nil {
			t.Fatalf("read %s: %v", pair[1], err)
		}
		if string(a) != string(b) {
			t.Fatalf("%s 与 %s 不一致（旧库夹具必须以 verifier 的可信副本为准）", pair[0], pair[1])
		}
	}

	// 初始 workspace 能编译且自带基线测试通过。
	if err := verify.RunGoBuild(ctx, filepath.Join(root, "workspace")); err != nil {
		t.Fatalf("workspace go build: %v", err)
	}
	if err := verify.RunGoTest(ctx, filepath.Join(root, "workspace")); err != nil {
		t.Fatalf("workspace go test: %v", err)
	}
	// 参考解三个 Go 模块都能编译且单元测试通过。
	for _, mod := range []string{"reference", "reference/member_svc", "reference/billing_svc"} {
		if err := verify.RunGoBuild(ctx, filepath.Join(root, filepath.FromSlash(mod))); err != nil {
			t.Fatalf("%s go build: %v", mod, err)
		}
		if err := verify.RunGoTest(ctx, filepath.Join(root, filepath.FromSlash(mod))); err != nil {
			t.Fatalf("%s go test: %v", mod, err)
		}
	}
	t.Logf("四类工件齐全（%d 个必交文件）；workspace 与 reference×3 模块 go build/go test 全部通过", len(required))
}

// TestStandard2_EnvironmentStartsAndReproduces 对应验收标准 2：
// 环境能独立启动并稳定复现 —— 无外部服务/SQLite CLI 依赖；初始单体可一键起；
// 参考解双服务连续 3 轮启动稳定；相同输入两次迁移结果逐字段一致。
func TestStandard2_EnvironmentStartsAndReproduces(t *testing.T) {
	root := repoRoot(t)
	ctx := checkCtx(t)
	work, err := os.MkdirTemp("", "verify-std2-*")
	if err != nil {
		t.Fatalf("mktemp: %v", err)
	}
	defer os.RemoveAll(work)

	// (1) 初始 workspace 单体：两次全新空库启动，响应完全一致（可稳定复现）。
	var bodies [2]string
	for i := 0; i < 2; i++ {
		dbPath := filepath.Join(work, fmt.Sprintf("ws_run_%d.db", i))
		svc, err := verify.StartWorkspaceMonolith(ctx, filepath.Join(root, "workspace"), work, dbPath)
		if err != nil {
			t.Fatalf("第 %d 次启动初始 workspace 单体失败: %v", i+1, err)
		}
		res, err := verify.HTTPDo(ctx, http.MethodGet, svc.URL+"/api/v1/members", nil)
		stopErr := svc.Stop()
		if err != nil || res.Status != http.StatusOK {
			t.Fatalf("第 %d 次 GET /api/v1/members: status=%d err=%v", i+1, res.Status, err)
		}
		if stopErr != nil {
			t.Fatalf("第 %d 次停止失败: %v", i+1, stopErr)
		}
		bodies[i] = string(res.Body)
	}
	if bodies[0] != bodies[1] {
		t.Fatalf("两次全新启动的单体响应不一致（不可稳定复现）")
	}
	var list struct {
		Total int `json:"total"`
	}
	if err := json.Unmarshal([]byte(bodies[0]), &list); err != nil || list.Total != 12 {
		t.Fatalf("初始单体应返回 12 条种子数据: total=%d err=%v", list.Total, err)
	}

	// (2) 参考解双服务 3 轮启动稳定 + 100 请求 5xx 占比 ≤ 5%（复用 CHECK 8）。
	if res := verify.CheckServiceStability(ctx, root, filepath.Join(root, "reference")); !res.Pass {
		t.Fatalf("%s", res.String())
	}

	// (3) 迁移可复现：两个独立的全新空库（同一旧 schema+seed）各自执行 reference/migrate_up.sql，
	// 结果逐字段一致。
	schema, seed := verify.FixturePaths(root)
	snaps := make([][]verify.Profile, 2)
	accts := make([][]verify.Account, 2)
	for i := 0; i < 2; i++ {
		legacy := filepath.Join(work, fmt.Sprintf("legacy_%d.db", i))
		if _, err := verify.BuildLegacyDB(schema, seed, legacy, false); err != nil {
			t.Fatalf("build legacy db %d: %v", i, err)
		}
		migrated := filepath.Join(work, fmt.Sprintf("migrated_%d.db", i))
		raw, err := os.ReadFile(legacy)
		if err != nil {
			t.Fatalf("read legacy: %v", err)
		}
		if err := os.WriteFile(migrated, raw, 0o644); err != nil {
			t.Fatalf("write migrated: %v", err)
		}
		if err := verify.ApplySQLFile(migrated, filepath.Join(root, "reference", "migrate_up.sql")); err != nil {
			t.Fatalf("apply migrate_up %d: %v", i, err)
		}
		if snaps[i], err = verify.ReadProfiles(migrated); err != nil {
			t.Fatalf("read profiles %d: %v", i, err)
		}
		if accts[i], err = verify.ReadAccounts(migrated); err != nil {
			t.Fatalf("read accounts %d: %v", i, err)
		}
	}
	if !reflect.DeepEqual(snaps[0], snaps[1]) || !reflect.DeepEqual(accts[0], accts[1]) {
		t.Fatalf("同一旧库两次迁移结果不一致（不可复现）")
	}
	t.Logf("初始单体两次全新启动响应一致（12 条）；参考解双服务 3 轮启动稳定；两次独立迁移结果逐字段一致（%d profiles / %d accounts）；无外部服务依赖", len(snaps[0]), len(accts[0]))
}

// TestStandard3_VerifierCoversFunctionalRegressionAndPerf 对应验收标准 3：
// verifier 独立设计，覆盖功能（迁移/路由/双写事务）、回归（初始必失败/参考必通过/数据等价）、
// 正确性（逐字段比对 + 校验和）与性能/交互（迁移耗时、启动稳定性、错误率）。
func TestStandard3_VerifierCoversFunctionalRegressionAndPerf(t *testing.T) {
	root := repoRoot(t)
	ctx := checkCtx(t)

	// verify.sh 必须逐条引用 8 个 CHECK 测试函数。
	scriptRaw, err := os.ReadFile(filepath.Join(root, "verifier", "verify.sh"))
	if err != nil {
		t.Fatalf("read verifier/verify.sh: %v", err)
	}
	script := string(scriptRaw)
	checkNames := []string{
		"TestCheck1_MigrateUp", "TestCheck2_MigrateDown", "TestCheck3_TransactionAtomicity", "TestCheck4_Routing",
		"TestCheck5_WorkspaceFails", "TestCheck6_ReferencePasses", "TestCheck7_MigrationPerf", "TestCheck8_ServiceStability",
	}
	for _, n := range checkNames {
		if !strings.Contains(script, n) {
			t.Errorf("verifier/verify.sh 未引用 %s", n)
		}
	}
	// checks_test.go 必须真的定义了这 8 个函数。
	checksRaw, err := os.ReadFile(filepath.Join(root, "verifier", "checks_test.go"))
	if err != nil {
		t.Fatalf("read checks_test.go: %v", err)
	}
	for _, n := range checkNames {
		if !regexp.MustCompile(`func\s+` + n + `\s*\(`).Match(checksRaw) {
			t.Errorf("verifier/checks_test.go 未定义 func %s", n)
		}
	}

	// 独立复核：功能（迁移）、正确性/事务（原子性）、回归（路由数据等价）、性能（迁移耗时）。
	ref := filepath.Join(root, "reference")
	full := []verify.Result{
		verify.CheckMigrateUp(ctx, root, ref),
		verify.CheckAtomicity(ctx, root, ref),
		verify.CheckRouting(ctx, root, ref),
		verify.CheckMigrationPerf(ctx, root, ref),
	}
	for _, r := range full {
		if !r.Pass {
			t.Fatalf("%s", r.String())
		}
		t.Log(r.String())
	}
	t.Log("verify.sh 引用 8/8 个 CHECK；功能/回归/事务/性能 4 条独立复核全部 PASS")
}

func copyTree(t *testing.T, src, dst string, skip func(rel string) bool) []string {
	t.Helper()
	var copied []string
	err := filepath.Walk(src, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		rel, err := filepath.Rel(src, path)
		if err != nil {
			return err
		}
		if rel == "." {
			return nil
		}
		if skip != nil && skip(filepath.ToSlash(rel)) {
			if info.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		target := filepath.Join(dst, rel)
		if info.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		raw, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
			return err
		}
		if err := os.WriteFile(target, raw, info.Mode().Perm()); err != nil {
			return err
		}
		copied = append(copied, filepath.ToSlash(rel))
		return nil
	})
	if err != nil {
		t.Fatalf("copy tree %s -> %s: %v", src, dst, err)
	}
	return copied
}

// TestStandard4_IncompleteAndCheatFailCorrectAlternativePass 对应验收标准 4：
//   - 不完整实现（初始 workspace、以及删掉 DROP TABLE members 的参考解变体）被 verifier 判 FAIL；
//   - 规避测试的实现（testdata/cheat_solution：硬编码种子灌表 + 硬编码响应）被 verifier 判 FAIL；
//   - 不同但正确的实现（testdata/alt_solution：不同 DDL/不同列顺序/不同代码结构）6/6 全 PASS。
func TestStandard4_IncompleteAndCheatFailCorrectAlternativePass(t *testing.T) {
	root := repoRoot(t)
	ctx := checkCtx(t)
	refDir := filepath.Join(root, "reference")

	// (1) 不完整实现：初始 workspace 整包失败。
	wsRes := verify.GradeCandidate(ctx, root, filepath.Join(root, "workspace"))
	if verify.AllPass(wsRes) {
		t.Fatalf("初始 workspace 竟然通过了候选评分器")
	}
	wsFails := 0
	for _, r := range wsRes {
		if !r.Pass {
			wsFails++
		}
	}

	// (2) 不完整实现：参考解副本删掉「DROP TABLE members」，CHECK 1 必须失败。
	work, err := os.MkdirTemp("", "verify-std4-*")
	if err != nil {
		t.Fatalf("mktemp: %v", err)
	}
	defer os.RemoveAll(work)
	partialDir := filepath.Join(work, "partial_reference")
	copyTree(t, refDir, partialDir, func(rel string) bool {
		return rel == "data" || rel == "bin" || strings.HasSuffix(rel, ".db")
	})
	upPath := filepath.Join(partialDir, "migrate_up.sql")
	upRaw, err := os.ReadFile(upPath)
	if err != nil {
		t.Fatalf("read migrate_up.sql: %v", err)
	}
	mutated := strings.Replace(string(upRaw), "DROP TABLE members;", "-- (mutant: forgot to drop legacy table)", 1)
	if mutated == string(upRaw) {
		t.Fatalf("未能构造不完整变体：reference/migrate_up.sql 中找不到 DROP TABLE members;")
	}
	if err := os.WriteFile(upPath, []byte(mutated), 0o644); err != nil {
		t.Fatalf("write mutant migrate_up.sql: %v", err)
	}
	if res := verify.CheckMigrateUp(ctx, root, partialDir); res.Pass {
		t.Fatalf("不完整变体（未 DROP TABLE members）竟然通过 CHECK 1")
	}

	// (3) 规避测试：cheat_solution 硬编码种子数据，CHECK 1 与 CHECK 4 都必须失败。
	cheatDir := filepath.Join(root, "verifier", "testdata", "cheat_solution")
	cheatRes := verify.GradeCandidate(ctx, root, cheatDir)
	if verify.AllPass(cheatRes) {
		t.Fatalf("cheat_solution 竟然通过候选评分器: %v", cheatRes)
	}
	if r := verify.CheckMigrateUp(ctx, root, cheatDir); r.Pass {
		t.Fatalf("cheat_solution（硬编码灌表）竟然通过 CHECK 1")
	}
	if r := verify.CheckRouting(ctx, root, cheatDir); r.Pass {
		t.Fatalf("cheat_solution（硬编码响应）竟然通过 CHECK 4")
	}
	cheatFails := 0
	for _, r := range cheatRes {
		if !r.Pass {
			cheatFails++
		}
	}

	// (4) 不同正确实现：alt_solution 必须 6/6 全 PASS。
	altDir := filepath.Join(root, "verifier", "testdata", "alt_solution")
	altUp, err := os.ReadFile(filepath.Join(altDir, "migrate_up.sql"))
	if err != nil {
		t.Fatalf("read alt migrate_up.sql: %v", err)
	}
	refUp, err := os.ReadFile(filepath.Join(refDir, "migrate_up.sql"))
	if err != nil {
		t.Fatalf("read reference migrate_up.sql: %v", err)
	}
	if string(altUp) == string(refUp) {
		t.Fatalf("alt_solution 与 reference 的 migrate_up.sql 完全相同，不能证明「不同正确实现均通过」")
	}
	altRes := verify.GradeCandidate(ctx, root, altDir)
	if !verify.AllPass(altRes) {
		t.Fatalf("不同正确实现 alt_solution 未全通过: %s", verify.FirstFailure(altRes))
	}

	t.Logf("workspace: %d/6 检查 FAIL；缺 DROP TABLE 变体: CHECK 1 FAIL；cheat_solution: %d/6 检查 FAIL（CHECK 1/4 均 FAIL）；alt_solution（不同 DDL）: 6/6 PASS",
		wsFails, cheatFails)
}

// TestStandard5_SourcesAndLicense 对应验收标准 5：
// SOURCES.md 逐文件列出来源且覆盖全部交付文件；LICENSE.md 为 MIT 并明确允许 AI 训练与改写加工；
// 交付物中不含真实凭证/私钥类内容。
func TestStandard5_SourcesAndLicense(t *testing.T) {
	root := repoRoot(t)
	sourcesRaw, err := os.ReadFile(filepath.Join(root, "SOURCES.md"))
	if err != nil {
		t.Fatalf("read SOURCES.md: %v", err)
	}
	licenseRaw, err := os.ReadFile(filepath.Join(root, "LICENSE.md"))
	if err != nil {
		t.Fatalf("read LICENSE.md: %v", err)
	}
	sources := string(sourcesRaw)
	license := string(licenseRaw)

	// LICENSE.md 内容
	for _, kw := range []string{"MIT License", "Copyright", "Permission is hereby granted", "AI", "训练", "改写", "评测"} {
		if !strings.Contains(license, kw) {
			t.Errorf("LICENSE.md 缺少关键词 %q", kw)
		}
	}
	// SOURCES.md 内容
	for _, kw := range []string{"虚构", "MIT", "modernc.org/sqlite", "无真实生产数据", "自写"} {
		if !strings.Contains(sources, kw) {
			t.Errorf("SOURCES.md 缺少关键词 %q", kw)
		}
	}

	// 解析 SOURCES.md 里所有反引号包起来的路径/通配符。
	ticks := regexp.MustCompile("`([^`]+)`").FindAllStringSubmatch(sources, -1)
	var patterns []string
	for _, m := range ticks {
		p := strings.TrimSpace(m[1])
		if p == "" || strings.ContainsAny(p, " \t") {
			continue
		}
		patterns = append(patterns, p)
	}
	matches := func(rel string) bool {
		for _, p := range patterns {
			if p == rel {
				return true
			}
			if strings.ContainsAny(p, "*?[") {
				if ok, _ := filepath.Match(p, rel); ok {
					return true
				}
			}
		}
		return false
	}

	// 遍历全部交付文件，确认都能在 SOURCES.md 里找到来源行。
	deliverableDirs := []string{"workspace", "reference", "verifier"}
	var unlisted []string
	var scanned []string
	scanFile := func(rel, abs string) error {
		raw, err := os.ReadFile(abs)
		if err != nil {
			return err
		}
		scanned = append(scanned, rel)
		if !matches(rel) {
			unlisted = append(unlisted, rel)
		}
		// 真实凭证/私钥类模式（防止把真凭证打进交付物）。
		secretPatterns := []*regexp.Regexp{
			regexp.MustCompile(`AKIA[0-9A-Z]{16}`),
			regexp.MustCompile(`-----BEGIN [A-Z ]*PRIVATE KEY-----`),
			regexp.MustCompile(`sk-[A-Za-z0-9]{20,}`),
		}
		for _, re := range secretPatterns {
			if loc := re.FindIndex(raw); loc != nil {
				return fmt.Errorf("%s 命中疑似真实凭证模式（offset %d）", rel, loc[0])
			}
		}
		return nil
	}
	for _, dir := range deliverableDirs {
		base := filepath.Join(root, dir)
		err := filepath.Walk(base, func(path string, info os.FileInfo, err error) error {
			if err != nil {
				return err
			}
			rel, _ := filepath.Rel(root, path)
			rel = filepath.ToSlash(rel)
			if info.IsDir() {
				base := filepath.Base(path)
				if base == "data" || base == "bin" || base == ".git" {
					return filepath.SkipDir
				}
				return nil
			}
			if strings.HasSuffix(rel, ".db") || strings.HasSuffix(rel, ".db-wal") || strings.HasSuffix(rel, ".db-shm") ||
				strings.HasSuffix(rel, ".log") || strings.HasSuffix(rel, ".pid") {
				return nil
			}
			if err := scanFile(rel, path); err != nil {
				return err
			}
			return nil
		})
		if err != nil {
			t.Fatalf("%v", err)
		}
	}
	for _, rel := range []string{"SOURCES.md", "LICENSE.md", "docs/orders/18911.md"} {
		if err := scanFile(rel, filepath.Join(root, filepath.FromSlash(rel))); err != nil {
			t.Fatalf("%v", err)
		}
	}
	sort.Strings(unlisted)
	if len(unlisted) > 0 {
		t.Fatalf("以下交付文件未在 SOURCES.md 中标注来源: %v", unlisted)
	}
	t.Logf("SOURCES.md 覆盖全部 %d 个交付文件（含通配符行）；LICENSE.md 为 MIT 且允许 AI 训练/评测/改写加工；未命中凭证模式", len(scanned))
}
