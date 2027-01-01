package verify

import (
	"context"
	"database/sql"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"time"
)

const perfRows = 20000
const perfLimit = 5 * time.Second
const perfRuns = 5

func buildPerfLegacyDB(schemaPath, dbPath string) error {
	schema, err := os.ReadFile(schemaPath)
	if err != nil {
		return err
	}
	if err := applySQLText(dbPath, string(schema)); err != nil {
		return err
	}
	db, err := openSQLite(dbPath)
	if err != nil {
		return err
	}
	defer db.Close()
	tx, err := db.Begin()
	if err != nil {
		return err
	}
	stmt, err := tx.Prepare(`INSERT INTO members (member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')`)
	if err != nil {
		_ = tx.Rollback()
		return err
	}
	statuses := []string{"active", "suspended", "closed"}
	plans := []string{"basic", "pro", "team"}
	billing := []string{"current", "delinquent", "cancelled"}
	for i := 1; i <= perfRows; i++ {
		var phone any
		if i%5 != 0 {
			phone = fmt.Sprintf("+8613800%06d", i)
		}
		if _, err := stmt.Exec(
			fmt.Sprintf("M-%06d", i),
			fmt.Sprintf("压测会员%d", i),
			fmt.Sprintf("perf-%06d@example.test", i),
			phone,
			statuses[i%3],
			plans[i%3],
			int64(i*137%100000),
			billing[i%3],
		); err != nil {
			stmt.Close()
			_ = tx.Rollback()
			return err
		}
	}
	stmt.Close()
	return tx.Commit()
}

// CheckMigrationPerf 检查迁移性能与大数据量正确性：
// 在 20,000 行旧库上跑 5 轮全新空库迁移，取中位数，必须 ≤ 5 秒；
// 每轮都校验：两表各 20,000 行、旧表已删、金额总和与 id 总和与旧库一致、integrity_check=ok。
func CheckMigrationPerf(ctx context.Context, root, candidateDir string) Result {
	const name = "CHECK 7 migration_perf"
	upPath := filepath.Join(candidateDir, "migrate_up.sql")
	if !isFile(upPath) {
		return fail(name, "缺少 %s/migrate_up.sql", relPath(root, candidateDir))
	}
	work, err := os.MkdirTemp("", "verify-c7-*")
	if err != nil {
		return fail(name, "mktemp: %v", err)
	}
	defer os.RemoveAll(work)
	schema, _ := FixturePaths(root)
	perfLegacy := filepath.Join(work, "perf_legacy.db")
	if err := buildPerfLegacyDB(schema, perfLegacy); err != nil {
		return fail(name, "构造 %d 行压测旧库失败: %v", perfRows, err)
	}
	legacyDB, err := sql.Open("sqlite", "file:"+perfLegacy+"?_pragma=busy_timeout(5000)&mode=ro")
	if err != nil {
		return fail(name, "打开压测旧库失败: %v", err)
	}
	var legacyBalance, legacyIDSum int64
	if err := legacyDB.QueryRow(`SELECT COALESCE(SUM(balance_cents),0), COALESCE(SUM(id),0) FROM members`).Scan(&legacyBalance, &legacyIDSum); err != nil {
		legacyDB.Close()
		return fail(name, "统计压测旧库失败: %v", err)
	}
	legacyDB.Close()

	durations := make([]time.Duration, 0, perfRuns)
	for run := 1; run <= perfRuns; run++ {
		runDB := filepath.Join(work, fmt.Sprintf("run_%d.db", run))
		if err := copyFile(perfLegacy, runDB); err != nil {
			return fail(name, "copy perf legacy db: %v", err)
		}
		start := time.Now()
		if err := applySQLFile(runDB, upPath); err != nil {
			return fail(name, "第 %d 轮执行 migrate_up.sql 失败: %v", run, err)
		}
		durations = append(durations, time.Since(start))

		db, err := openSQLite(runDB)
		if err != nil {
			return fail(name, "打开第 %d 轮迁移库失败: %v", run, err)
		}
		hasMembers, err := hasTable(db, "members")
		if err != nil {
			db.Close()
			return fail(name, "第 %d 轮检查 members 失败: %v", run, err)
		}
		pCount, err := queryInt(db, `SELECT COUNT(*) FROM member_profiles`)
		if err != nil {
			db.Close()
			return fail(name, "第 %d 轮统计 member_profiles 失败: %v", run, err)
		}
		aCount, err := queryInt(db, `SELECT COUNT(*) FROM billing_accounts`)
		if err != nil {
			db.Close()
			return fail(name, "第 %d 轮统计 billing_accounts 失败: %v", run, err)
		}
		aBalance, err := queryInt(db, `SELECT COALESCE(SUM(balance_cents),0) FROM billing_accounts`)
		if err != nil {
			db.Close()
			return fail(name, "第 %d 轮统计金额失败: %v", run, err)
		}
		pIDSum, err := queryInt(db, `SELECT COALESCE(SUM(id),0) FROM member_profiles`)
		if err != nil {
			db.Close()
			return fail(name, "第 %d 轮统计 id 失败: %v", run, err)
		}
		integrityErr := integrityCheck(db)
		db.Close()
		if hasMembers {
			return fail(name, "第 %d 轮迁移后旧表 members 仍存在", run)
		}
		if pCount != perfRows || aCount != perfRows {
			return fail(name, "第 %d 轮行数不对: member_profiles=%d billing_accounts=%d（期望 %d）", run, pCount, aCount, perfRows)
		}
		if aBalance != legacyBalance || pIDSum != legacyIDSum {
			return fail(name, "第 %d 轮数据校验和不对: balance=%d(期望 %d) id_sum=%d(期望 %d)", run, aBalance, legacyBalance, pIDSum, legacyIDSum)
		}
		if integrityErr != nil {
			return fail(name, "第 %d 轮 %v", run, integrityErr)
		}
	}

	sorted := append([]time.Duration(nil), durations...)
	sort.Slice(sorted, func(i, j int) bool { return sorted[i] < sorted[j] })
	median := sorted[len(sorted)/2]
	ms := func(d time.Duration) string { return fmt.Sprintf("%.1fms", float64(d.Microseconds())/1000) }
	detail := fmt.Sprintf("rows=%d runs=%d median=%s min=%s max=%s limit=%s 数据校验和一致",
		perfRows, perfRuns, ms(median), ms(sorted[0]), ms(sorted[len(sorted)-1]), perfLimit)
	if median > perfLimit {
		return fail(name, "迁移中位耗时超过阈值: %s", detail)
	}
	return pass(name, "%s", detail)
}
