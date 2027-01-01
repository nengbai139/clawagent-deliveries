package verify

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"time"
)

var profileRequiredColumns = []string{"id", "member_no", "name", "email", "phone", "status", "created_at", "updated_at"}
var accountRequiredColumns = []string{"member_id", "plan_code", "balance_cents", "billing_status", "created_at", "updated_at"}

// CheckMigrateUp 检查 migrate_up.sql：
// 在全新空库（仅含可信夹具的旧 schema+seed，并叠加随机扰动）上执行后：
//   - member_profiles 与 billing_accounts 两表存在且必填列齐全；
//   - 旧表 members 不存在；
//   - 两表行数、字段值与旧库快照逐行一致（含随机哨兵行）；
//   - member_id 唯一、与 member_profiles 引用完整（JOIN 无孤儿）；
//   - PRAGMA integrity_check = ok。
func CheckMigrateUp(ctx context.Context, root, candidateDir string) Result {
	const name = "CHECK 1 migrate_up"
	upPath := filepath.Join(candidateDir, "migrate_up.sql")
	if !isFile(upPath) {
		return fail(name, "缺少 %s/migrate_up.sql", relPath(root, candidateDir))
	}
	work, err := os.MkdirTemp("", "verify-c1-*")
	if err != nil {
		return fail(name, "mktemp: %v", err)
	}
	defer os.RemoveAll(work)

	schema, seed := FixturePaths(root)
	legacyDB := filepath.Join(work, "legacy.db")
	fx, err := BuildLegacyDB(schema, seed, legacyDB, true)
	if err != nil {
		return fail(name, "%v", err)
	}
	migratedDB := filepath.Join(work, "migrated.db")
	if err := copyFile(legacyDB, migratedDB); err != nil {
		return fail(name, "copy legacy db: %v", err)
	}
	start := time.Now()
	if err := applySQLFile(migratedDB, upPath); err != nil {
		return fail(name, "执行 migrate_up.sql 失败: %v", err)
	}
	elapsed := time.Since(start)

	db, err := openSQLite(migratedDB)
	if err != nil {
		return fail(name, "打开迁移后库失败: %v", err)
	}
	defer db.Close()

	tables, err := listTables(db)
	if err != nil {
		return fail(name, "读取表清单失败: %v", err)
	}
	has := func(t string) bool {
		for _, x := range tables {
			if x == t {
				return true
			}
		}
		return false
	}
	if has("members") {
		return fail(name, "旧表 members 仍存在（tables=%v）", tables)
	}
	for _, t := range []string{"member_profiles", "billing_accounts"} {
		if !has(t) {
			return fail(name, "迁移后缺少表 %s（tables=%v）", t, tables)
		}
	}
	for _, t := range []string{"member_profiles", "billing_accounts"} {
		cols, err := tableColumns(db, t)
		if err != nil {
			return fail(name, "读取 %s 列失败: %v", t, err)
		}
		required := profileRequiredColumns
		if t == "billing_accounts" {
			required = accountRequiredColumns
		}
		for _, c := range required {
			if !cols[c] {
				return fail(name, "%s 缺少必填列 %s（现有列=%v）", t, c, sortedKeys(cols))
			}
		}
	}
	if err := integrityCheck(db); err != nil {
		return fail(name, "%v", err)
	}

	profiles, err := ReadProfiles(migratedDB)
	if err != nil {
		return fail(name, "读取 member_profiles 失败: %v", err)
	}
	if err := compareProfilesToLegacy(profiles, fx.Rows); err != nil {
		return fail(name, "%v", err)
	}
	accounts, err := ReadAccounts(migratedDB)
	if err != nil {
		return fail(name, "读取 billing_accounts 失败: %v", err)
	}
	if err := compareAccountsToLegacy(accounts, fx.Rows); err != nil {
		return fail(name, "%v", err)
	}

	distinctIDs, err := queryInt(db, `SELECT COUNT(DISTINCT member_id) FROM billing_accounts`)
	if err != nil {
		return fail(name, "统计 billing_accounts 失败: %v", err)
	}
	if distinctIDs != int64(len(accounts)) {
		return fail(name, "billing_accounts.member_id 存在重复（行数=%d 去重后=%d）", len(accounts), distinctIDs)
	}
	orphans, err := queryInt(db, `SELECT COUNT(*) FROM billing_accounts AS b LEFT JOIN member_profiles AS p ON p.id = b.member_id WHERE p.id IS NULL`)
	if err != nil {
		return fail(name, "引用完整性检查失败: %v", err)
	}
	if orphans != 0 {
		return fail(name, "billing_accounts 有 %d 行在 member_profiles 中找不到对应 member_id", orphans)
	}

	// 显式确认随机哨兵行确实被迁移过来（防硬编码灌数）。
	if fx.Token != "" {
		wantNo := "M-SENT-" + fx.Token
		found := false
		for _, p := range profiles {
			if p.MemberNo == wantNo {
				found = true
				if p.Name != "哨兵-"+fx.Token {
					return fail(name, "哨兵行 name 不对: got %q", p.Name)
				}
				break
			}
		}
		if !found {
			return fail(name, "迁移结果中找不到本次随机哨兵行 %s（疑似硬编码种子数据）", wantNo)
		}
	}

	return pass(name, "旧表 members 已删除；新表=%v；member_profiles=%d 行，billing_accounts=%d 行；"+
		"字段逐行一致（含随机哨兵 M-SENT-***）；引用完整；integrity_check=ok；耗时=%s",
		strings.Join(nonSQLiteTables(tables), ","), len(profiles), len(accounts), elapsed.Round(time.Microsecond))
}

func nonSQLiteTables(tables []string) []string {
	out := make([]string, 0, len(tables))
	for _, t := range tables {
		if t != "sqlite_sequence" {
			out = append(out, t)
		}
	}
	return out
}
