package verify

import (
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"fmt"
	"os"
	"strings"
)

// LegacyRow 是旧库 members 表的一整行。
type LegacyRow struct {
	ID            int64
	MemberNo      string
	Name          string
	Email         string
	Phone         *string
	Status        string
	PlanCode      string
	BalanceCents  int64
	BillingStatus string
	CreatedAt     string
	UpdatedAt     string
}

// Profile 是 member_profiles 的必填列（值）。
type Profile struct {
	ID        int64
	MemberNo  string
	Name      string
	Email     string
	Phone     *string
	Status    string
	CreatedAt string
	UpdatedAt string
}

// Account 是 billing_accounts 的必填列（值）。
type Account struct {
	MemberID      int64
	PlanCode      string
	BalanceCents  int64
	BillingStatus string
	CreatedAt     string
	UpdatedAt     string
}

// LegacyFixture 是一次旧库夹具构建的结果：行快照 + 本次随机扰动用的哨兵 token。
type LegacyFixture struct {
	Rows  []LegacyRow
	Token string
}

func randomToken(n int) (string, error) {
	b := make([]byte, n)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return hex.EncodeToString(b), nil
}

// BuildLegacyDB 用 verifier 自己的可信夹具（schema + seed）造一个全新旧库文件。
// perturb=true 时会：
//   - 把 id=2 的 name 改成带随机 token 的值（检验迁移是 SELECT 而不是硬编码）；
//   - 把 id=6 的 balance_cents / billing_status 改成随机的边界值；
//   - 额外插入一条随机 token 的哨兵会员（M-SENT-<token>）。
//
// 这样任何「硬编码灌新表」或「硬编码返回种子数据」的规避实现都会对不上。
func BuildLegacyDB(schemaPath, seedPath, dbPath string, perturb bool) (*LegacyFixture, error) {
	_ = os.Remove(dbPath)
	schema, err := os.ReadFile(schemaPath)
	if err != nil {
		return nil, err
	}
	seed, err := os.ReadFile(seedPath)
	if err != nil {
		return nil, err
	}
	if err := applySQLText(dbPath, string(schema)+"\n"+string(seed)); err != nil {
		return nil, fmt.Errorf("build legacy db: %w", err)
	}
	fx := &LegacyFixture{}
	if perturb {
		token, err := randomToken(6)
		if err != nil {
			return nil, err
		}
		fx.Token = token
		db, err := openSQLite(dbPath)
		if err != nil {
			return nil, err
		}
		stmts := []struct {
			q    string
			args []any
		}{
			{`UPDATE members SET name = ?, updated_at = '2026-03-01T00:00:00Z' WHERE id = 2`, []any{"变异-" + token}},
			{`UPDATE members SET balance_cents = ?, billing_status = ? WHERE id = 6`, []any{777700, "cancelled"}},
			{`INSERT INTO members (member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at)
			  VALUES (?, ?, ?, NULL, 'suspended', 'enterprise', 123456, 'delinquent', '2026-02-01T00:00:00Z', '2026-02-01T00:00:00Z')`,
				[]any{"M-SENT-" + token, "哨兵-" + token, "sentinel-" + token + "@example.test"}},
		}
		for _, s := range stmts {
			if _, err := db.Exec(s.q, s.args...); err != nil {
				db.Close()
				return nil, fmt.Errorf("perturb legacy db: %w", err)
			}
		}
		db.Close()
	}
	rows, err := SnapshotLegacy(dbPath)
	if err != nil {
		return nil, err
	}
	fx.Rows = rows
	return fx, nil
}

// SnapshotLegacy 读出旧库 members 的全部行（按 id 排序）。
func SnapshotLegacy(dbPath string) ([]LegacyRow, error) {
	db, err := sql.Open("sqlite", "file:"+dbPath+"?_pragma=busy_timeout(5000)&mode=ro")
	if err != nil {
		return nil, err
	}
	defer db.Close()
	rows, err := db.Query(`SELECT id, member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at FROM members ORDER BY id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []LegacyRow
	for rows.Next() {
		var r LegacyRow
		var phone sql.NullString
		if err := rows.Scan(&r.ID, &r.MemberNo, &r.Name, &r.Email, &phone, &r.Status,
			&r.PlanCode, &r.BalanceCents, &r.BillingStatus, &r.CreatedAt, &r.UpdatedAt); err != nil {
			return nil, err
		}
		if phone.Valid {
			v := phone.String
			r.Phone = &v
		}
		out = append(out, r)
	}
	return out, rows.Err()
}

// ReadProfiles 从 member_profiles 读出必填列（按 id 排序）。
func ReadProfiles(dbPath string) ([]Profile, error) {
	db, err := sql.Open("sqlite", "file:"+dbPath+"?_pragma=busy_timeout(5000)&mode=ro")
	if err != nil {
		return nil, err
	}
	defer db.Close()
	rows, err := db.Query(`SELECT id, member_no, name, email, phone, status, created_at, updated_at FROM member_profiles ORDER BY id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []Profile
	for rows.Next() {
		var p Profile
		var phone sql.NullString
		if err := rows.Scan(&p.ID, &p.MemberNo, &p.Name, &p.Email, &phone, &p.Status, &p.CreatedAt, &p.UpdatedAt); err != nil {
			return nil, err
		}
		if phone.Valid {
			v := phone.String
			p.Phone = &v
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// ReadAccounts 从 billing_accounts 读出必填列（按 member_id 排序）。
func ReadAccounts(dbPath string) ([]Account, error) {
	db, err := sql.Open("sqlite", "file:"+dbPath+"?_pragma=busy_timeout(5000)&mode=ro")
	if err != nil {
		return nil, err
	}
	defer db.Close()
	rows, err := db.Query(`SELECT member_id, plan_code, balance_cents, billing_status, created_at, updated_at FROM billing_accounts ORDER BY member_id`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []Account
	for rows.Next() {
		var a Account
		if err := rows.Scan(&a.MemberID, &a.PlanCode, &a.BalanceCents, &a.BillingStatus, &a.CreatedAt, &a.UpdatedAt); err != nil {
			return nil, err
		}
		out = append(out, a)
	}
	return out, rows.Err()
}

func strPtr(s *string) string {
	if s == nil {
		return "<nil>"
	}
	return *s
}

func ptrEqual(a, b *string) bool {
	if a == nil || b == nil {
		return a == nil && b == nil
	}
	return *a == *b
}

// compareProfilesToLegacy 逐行逐字段比对 member_profiles 与旧库快照。
func compareProfilesToLegacy(profiles []Profile, legacy []LegacyRow) error {
	if len(profiles) != len(legacy) {
		return fmt.Errorf("member_profiles 行数=%d，旧库 members 行数=%d", len(profiles), len(legacy))
	}
	for i := range legacy {
		l, p := legacy[i], profiles[i]
		var diffs []string
		if p.ID != l.ID {
			diffs = append(diffs, fmt.Sprintf("id %d!=%d", p.ID, l.ID))
		}
		if p.MemberNo != l.MemberNo {
			diffs = append(diffs, fmt.Sprintf("id=%d member_no %q!=%q", l.ID, p.MemberNo, l.MemberNo))
		}
		if p.Name != l.Name {
			diffs = append(diffs, fmt.Sprintf("id=%d name %q!=%q", l.ID, p.Name, l.Name))
		}
		if p.Email != l.Email {
			diffs = append(diffs, fmt.Sprintf("id=%d email %q!=%q", l.ID, p.Email, l.Email))
		}
		if !ptrEqual(p.Phone, l.Phone) {
			diffs = append(diffs, fmt.Sprintf("id=%d phone %q!=%q", l.ID, strPtr(p.Phone), strPtr(l.Phone)))
		}
		if p.Status != l.Status {
			diffs = append(diffs, fmt.Sprintf("id=%d status %q!=%q", l.ID, p.Status, l.Status))
		}
		if p.CreatedAt != l.CreatedAt {
			diffs = append(diffs, fmt.Sprintf("id=%d created_at %q!=%q", l.ID, p.CreatedAt, l.CreatedAt))
		}
		if p.UpdatedAt != l.UpdatedAt {
			diffs = append(diffs, fmt.Sprintf("id=%d updated_at %q!=%q", l.ID, p.UpdatedAt, l.UpdatedAt))
		}
		if len(diffs) > 0 {
			return fmt.Errorf("member_profiles 与旧库不一致: %s", strings.Join(diffs, ", "))
		}
	}
	return nil
}

// compareAccountsToLegacy 逐行逐字段比对 billing_accounts（按 member_id 对齐旧库 id）。
func compareAccountsToLegacy(accounts []Account, legacy []LegacyRow) error {
	if len(accounts) != len(legacy) {
		return fmt.Errorf("billing_accounts 行数=%d，旧库 members 行数=%d", len(accounts), len(legacy))
	}
	for i := range legacy {
		l, a := legacy[i], accounts[i]
		var diffs []string
		if a.MemberID != l.ID {
			diffs = append(diffs, fmt.Sprintf("member_id %d!=%d", a.MemberID, l.ID))
		}
		if a.PlanCode != l.PlanCode {
			diffs = append(diffs, fmt.Sprintf("member_id=%d plan_code %q!=%q", l.ID, a.PlanCode, l.PlanCode))
		}
		if a.BalanceCents != l.BalanceCents {
			diffs = append(diffs, fmt.Sprintf("member_id=%d balance_cents %d!=%d", l.ID, a.BalanceCents, l.BalanceCents))
		}
		if a.BillingStatus != l.BillingStatus {
			diffs = append(diffs, fmt.Sprintf("member_id=%d billing_status %q!=%q", l.ID, a.BillingStatus, l.BillingStatus))
		}
		if a.CreatedAt != l.CreatedAt {
			diffs = append(diffs, fmt.Sprintf("member_id=%d created_at %q!=%q", l.ID, a.CreatedAt, l.CreatedAt))
		}
		if a.UpdatedAt != l.UpdatedAt {
			diffs = append(diffs, fmt.Sprintf("member_id=%d updated_at %q!=%q", l.ID, a.UpdatedAt, l.UpdatedAt))
		}
		if len(diffs) > 0 {
			return fmt.Errorf("billing_accounts 与旧库不一致: %s", strings.Join(diffs, ", "))
		}
	}
	return nil
}
