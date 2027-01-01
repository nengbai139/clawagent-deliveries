// Package store 是重构前单体 membership_svc 的数据访问层。
//
// 这里刻意保留了 4 处待重构点（详见 workspace/README.md）：
//
//	REFACTOR-1 表未拆分：members 单表混合了会员资料（name/email/phone/status）
//	           与账单字段（plan_code/balance_cents/billing_status）。
//	REFACTOR-2 路由未拆分：见 internal/router/router.go，只有单体 /api/v1/members，
//	           没有独立的 member_svc / billing_svc 与 /api/v1/billing 路由。
//	REFACTOR-3 双写未隔离：UpdateMemberStatus 对资料字段与账单字段各发一条 UPDATE，
//	           第二条失败时第一条已经落库（部分提交）。
//	REFACTOR-4 无事务边界：UPDATE members SET status 没有 BeginTx / defer Rollback / Commit。
package store

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"strings"
	"time"

	_ "modernc.org/sqlite"
)

var (
	ErrNotFound     = errors.New("not_found")
	ErrInvalidInput = errors.New("invalid_input")
)

// Member 是旧表 members 的整行投影（资料字段与账单字段混在一起）。
type Member struct {
	ID            int64   `json:"id"`
	MemberNo      string  `json:"member_no"`
	Name          string  `json:"name"`
	Email         string  `json:"email"`
	Phone         *string `json:"phone"`
	Status        string  `json:"status"`
	PlanCode      string  `json:"plan_code"`
	BalanceCents  int64   `json:"balance_cents"`
	BillingStatus string  `json:"billing_status"`
	CreatedAt     string  `json:"created_at"`
	UpdatedAt     string  `json:"updated_at"`
}

type Store struct {
	db *sql.DB
}

// Open 打开（必要时创建）SQLite 文件。
func Open(path string) (*Store, error) {
	dsn := "file:" + path + "?_pragma=busy_timeout(5000)"
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	return &Store{db: db}, nil
}

func (s *Store) Close() error { return s.db.Close() }

func (s *Store) DB() *sql.DB { return s.db }

// InitIfEmpty 在库中还没有 members 表时执行 schemaSQL + seedSQL，便于本地一键启动。
func (s *Store) InitIfEmpty(ctx context.Context, schemaSQL, seedSQL string) error {
	var n int
	if err := s.db.QueryRowContext(ctx, `SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'members'`).Scan(&n); err != nil {
		return err
	}
	if n > 0 {
		return nil
	}
	if _, err := s.db.ExecContext(ctx, schemaSQL); err != nil {
		return fmt.Errorf("apply schema: %w", err)
	}
	if strings.TrimSpace(seedSQL) != "" {
		if _, err := s.db.ExecContext(ctx, seedSQL); err != nil {
			return fmt.Errorf("apply seed: %w", err)
		}
	}
	return nil
}

const memberColumns = `id, member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at`

type rowScanner interface {
	Scan(dest ...any) error
}

func scanMember(row rowScanner) (Member, error) {
	var m Member
	var phone sql.NullString
	if err := row.Scan(&m.ID, &m.MemberNo, &m.Name, &m.Email, &phone, &m.Status,
		&m.PlanCode, &m.BalanceCents, &m.BillingStatus, &m.CreatedAt, &m.UpdatedAt); err != nil {
		return Member{}, err
	}
	if phone.Valid {
		p := phone.String
		m.Phone = &p
	}
	return m, nil
}

// List 返回会员列表；status 非空时按会员状态过滤。
func (s *Store) List(ctx context.Context, status string) ([]Member, error) {
	q := `SELECT ` + memberColumns + ` FROM members`
	var args []any
	if status != "" {
		q += ` WHERE status = ?`
		args = append(args, status)
	}
	q += ` ORDER BY id`
	rows, err := s.db.QueryContext(ctx, q, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := make([]Member, 0)
	for rows.Next() {
		m, err := scanMember(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, m)
	}
	return out, rows.Err()
}

// Get 按 id 取单个会员。
func (s *Store) Get(ctx context.Context, id int64) (Member, error) {
	row := s.db.QueryRowContext(ctx, `SELECT `+memberColumns+` FROM members WHERE id = ?`, id)
	m, err := scanMember(row)
	if errors.Is(err, sql.ErrNoRows) {
		return Member{}, ErrNotFound
	}
	return m, err
}

// UpdateMemberStatus 更新会员状态；billingStatus 非空时同步更新账单状态。
//
// REFACTOR-3 / REFACTOR-4：下面两条 UPDATE 各自独立执行、没有任何事务包裹
// （没有 BeginTx / defer Rollback / Commit）。当第二条 UPDATE 因
// billing_status 的 CHECK 约束失败时，第一条已经自动提交 ⇒ 留下部分提交。
func (s *Store) UpdateMemberStatus(ctx context.Context, id int64, status, billingStatus string) (Member, error) {
	if status == "" && billingStatus == "" {
		return Member{}, ErrInvalidInput
	}
	now := time.Now().UTC().Format(time.RFC3339)
	if status != "" {
		res, err := s.db.ExecContext(ctx, `UPDATE members SET status = ?, updated_at = ? WHERE id = ?`, status, now, id)
		if err != nil {
			return Member{}, err
		}
		if n, err := res.RowsAffected(); err != nil {
			return Member{}, err
		} else if n == 0 {
			return Member{}, ErrNotFound
		}
	}
	if billingStatus != "" {
		if _, err := s.db.ExecContext(ctx, `UPDATE members SET billing_status = ?, updated_at = ? WHERE id = ?`, billingStatus, now, id); err != nil {
			return Member{}, err
		}
	}
	return s.Get(ctx, id)
}
