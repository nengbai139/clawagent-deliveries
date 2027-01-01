package verify

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

func compareLegacySnapshots(got, want []LegacyRow) error {
	if len(got) != len(want) {
		return fmt.Errorf("回迁后 members 行数=%d，期望=%d", len(got), len(want))
	}
	for i := range want {
		w, g := want[i], got[i]
		var diffs []string
		if g.ID != w.ID {
			diffs = append(diffs, fmt.Sprintf("id %d!=%d", g.ID, w.ID))
		}
		if g.MemberNo != w.MemberNo {
			diffs = append(diffs, fmt.Sprintf("id=%d member_no %q!=%q", w.ID, g.MemberNo, w.MemberNo))
		}
		if g.Name != w.Name {
			diffs = append(diffs, fmt.Sprintf("id=%d name %q!=%q", w.ID, g.Name, w.Name))
		}
		if g.Email != w.Email {
			diffs = append(diffs, fmt.Sprintf("id=%d email %q!=%q", w.ID, g.Email, w.Email))
		}
		if !ptrEqual(g.Phone, w.Phone) {
			diffs = append(diffs, fmt.Sprintf("id=%d phone %q!=%q", w.ID, strPtr(g.Phone), strPtr(w.Phone)))
		}
		if g.Status != w.Status {
			diffs = append(diffs, fmt.Sprintf("id=%d status %q!=%q", w.ID, g.Status, w.Status))
		}
		if g.PlanCode != w.PlanCode {
			diffs = append(diffs, fmt.Sprintf("id=%d plan_code %q!=%q", w.ID, g.PlanCode, w.PlanCode))
		}
		if g.BalanceCents != w.BalanceCents {
			diffs = append(diffs, fmt.Sprintf("id=%d balance_cents %d!=%d", w.ID, g.BalanceCents, w.BalanceCents))
		}
		if g.BillingStatus != w.BillingStatus {
			diffs = append(diffs, fmt.Sprintf("id=%d billing_status %q!=%q", w.ID, g.BillingStatus, w.BillingStatus))
		}
		if g.CreatedAt != w.CreatedAt {
			diffs = append(diffs, fmt.Sprintf("id=%d created_at %q!=%q", w.ID, g.CreatedAt, w.CreatedAt))
		}
		if g.UpdatedAt != w.UpdatedAt {
			diffs = append(diffs, fmt.Sprintf("id=%d updated_at %q!=%q", w.ID, g.UpdatedAt, w.UpdatedAt))
		}
		if len(diffs) > 0 {
			return fmt.Errorf("回迁后 members 与迁移前不一致: %s", strings.Join(diffs, ", "))
		}
	}
	return nil
}

// CheckMigrateDown 检查 migrate_down.sql：
// 在已执行 migrate_up.sql 的库上执行后：
//   - 两张新表消失，旧表 members 回来；
//   - 回迁后的行与迁移前旧库快照逐字段一致（含 id、时间戳与随机扰动/哨兵行）；
//   - 再执行一次 migrate_up.sql 仍能成功且结果一致（up→down→up 可重复）。
func CheckMigrateDown(ctx context.Context, root, candidateDir string) Result {
	const name = "CHECK 2 migrate_down"
	upPath := filepath.Join(candidateDir, "migrate_up.sql")
	downPath := filepath.Join(candidateDir, "migrate_down.sql")
	if !isFile(downPath) {
		return fail(name, "缺少 %s/migrate_down.sql", relPath(root, candidateDir))
	}
	if !isFile(upPath) {
		return fail(name, "缺少 %s/migrate_up.sql", relPath(root, candidateDir))
	}
	work, err := os.MkdirTemp("", "verify-c2-*")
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
	dbPath := filepath.Join(work, "migrated.db")
	if err := copyFile(legacyDB, dbPath); err != nil {
		return fail(name, "copy legacy db: %v", err)
	}
	if err := applySQLFile(dbPath, upPath); err != nil {
		return fail(name, "先执行 migrate_up.sql 失败: %v", err)
	}
	if err := applySQLFile(dbPath, downPath); err != nil {
		return fail(name, "执行 migrate_down.sql 失败: %v", err)
	}

	db, err := openSQLite(dbPath)
	if err != nil {
		return fail(name, "打开回滚后库失败: %v", err)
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
	if !has("members") {
		return fail(name, "回滚后旧表 members 不存在（tables=%v）", tables)
	}
	for _, t := range []string{"member_profiles", "billing_accounts"} {
		if has(t) {
			return fail(name, "回滚后新表 %s 仍存在（tables=%v）", t, tables)
		}
	}
	if err := integrityCheck(db); err != nil {
		return fail(name, "%v", err)
	}

	got, err := SnapshotLegacy(dbPath)
	if err != nil {
		return fail(name, "读取回滚后 members 失败: %v", err)
	}
	if err := compareLegacySnapshots(got, fx.Rows); err != nil {
		return fail(name, "%v", err)
	}

	// up → down → up 再来一轮，确认可重复迁移。
	if err := applySQLFile(dbPath, upPath); err != nil {
		return fail(name, "回滚后再次执行 migrate_up.sql 失败: %v", err)
	}
	profiles, err := ReadProfiles(dbPath)
	if err != nil {
		return fail(name, "再次 up 后读取 member_profiles 失败: %v", err)
	}
	if err := compareProfilesToLegacy(profiles, fx.Rows); err != nil {
		return fail(name, "再次 up 后 %v", err)
	}
	accounts, err := ReadAccounts(dbPath)
	if err != nil {
		return fail(name, "再次 up 后读取 billing_accounts 失败: %v", err)
	}
	if err := compareAccountsToLegacy(accounts, fx.Rows); err != nil {
		return fail(name, "再次 up 后 %v", err)
	}
	hasMembers, err := hasTable(db, "members")
	if err != nil {
		return fail(name, "检查 members 表失败: %v", err)
	}
	if hasMembers {
		return fail(name, "再次 up 后旧表 members 仍存在")
	}

	return pass(name, "回滚后 members=%d 行且与迁移前逐字段一致；member_profiles/billing_accounts 已删除；"+
		"up→down→up 可重复；integrity_check=ok", len(got))
}
