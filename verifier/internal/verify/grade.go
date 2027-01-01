package verify

import "context"

// GradeCandidate 对任意候选工程（reference / workspace / alt / cheat / 学生提交）执行
// 6 条「候选侧」检查：CHECK 1 migrate_up、CHECK 2 migrate_down、CHECK 3 transaction_atomicity、
// CHECK 4 routing、CHECK 7 migration_perf、CHECK 8 service_stability。
func GradeCandidate(ctx context.Context, root, candidateDir string) []Result {
	return []Result{
		CheckMigrateUp(ctx, root, candidateDir),
		CheckMigrateDown(ctx, root, candidateDir),
		CheckAtomicity(ctx, root, candidateDir),
		CheckRouting(ctx, root, candidateDir),
		CheckMigrationPerf(ctx, root, candidateDir),
		CheckServiceStability(ctx, root, candidateDir),
	}
}

// AllPass 判断一组结果是否全部通过。
func AllPass(results []Result) bool {
	for _, r := range results {
		if !r.Pass {
			return false
		}
	}
	return len(results) > 0
}

// FirstFailure 返回第一条失败结果的描述；全通过时返回空串。
func FirstFailure(results []Result) string {
	for _, r := range results {
		if !r.Pass {
			return r.String()
		}
	}
	return ""
}
