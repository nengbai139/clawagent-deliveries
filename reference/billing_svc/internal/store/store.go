// Package store 是拆分后 billing_svc 的数据访问层。
//
// 它只读写 billing_accounts 单表（自己的库），不触碰 member_profiles。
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
	ErrNotMigrated  = errors.New("not_migrated")
	ErrInvalidInput = errors.New("invalid_input")
)

var validBillingStatuses = map[string]bool{"current": true, "delinquent": true, "cancelled": true}

// Account 是 billing_accounts 的一行（只含账单字段，不含会员资料字段）。
type Account struct {
	MemberID      int64  `json:"member_id"`
	PlanCode      string `json:"plan_code"`
	BalanceCents  int64  `json:"balance_cents"`
	BillingStatus string `json:"billing_status"`
	CreatedAt     string `json:"created_at"`
	UpdatedAt     string `json:"updated_at"`
}

type Store struct {
	db *sql.DB
}

// Open 打开 billing_svc 自己的 SQLite 库（路径由 BILLING_DB 指定）。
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

// DB 暴露底层连接，仅供测试使用。
func (s *Store) DB() *sql.DB { return s.db }

func isNoSuchTable(err error) bool {
	return err != nil && strings.Contains(err.Error(), "no such table")
}

const accountColumns = `member_id, plan_code, balance_cents, billing_status, created_at, updated_at`

type rowScanner interface {
	Scan(dest ...any) error
}

func scanAccount(row rowScanner) (Account, error) {
	var a Account
	if err := row.Scan(&a.MemberID, &a.PlanCode, &a.BalanceCents, &a.BillingStatus, &a.CreatedAt, &a.UpdatedAt); err != nil {
		return Account{}, err
	}
	return a, nil
}

// ListAccounts 返回账单账户列表；billingStatus 非空时按账单状态过滤。
func (s *Store) ListAccounts(ctx context.Context, billingStatus string) ([]Account, error) {
	q := `SELECT ` + accountColumns + ` FROM billing_accounts`
	var args []any
	if billingStatus != "" {
		q += ` WHERE billing_status = ?`
		args = append(args, billingStatus)
	}
	q += ` ORDER BY member_id`
	rows, err := s.db.QueryContext(ctx, q, args...)
	if err != nil {
		if isNoSuchTable(err) {
			return nil, ErrNotMigrated
		}
		return nil, err
	}
	defer rows.Close()
	out := make([]Account, 0)
	for rows.Next() {
		a, err := scanAccount(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, a)
	}
	return out, rows.Err()
}

// GetAccount 按 member_id 取单个账单账户。
func (s *Store) GetAccount(ctx context.Context, memberID int64) (Account, error) {
	row := s.db.QueryRowContext(ctx, `SELECT `+accountColumns+` FROM billing_accounts WHERE member_id = ?`, memberID)
	a, err := scanAccount(row)
	if errors.Is(err, sql.ErrNoRows) {
		return Account{}, ErrNotFound
	}
	if isNoSuchTable(err) {
		return Account{}, ErrNotMigrated
	}
	return a, err
}

// UpdateAccountStatus 在显式事务内更新账单状态：
// BeginTx → UPDATE → 事务内读回 → 显式 Commit；defer tx.Rollback() 保证
// 任一步失败都不会留下部分提交。非法值在写库前直接拒绝。
func (s *Store) UpdateAccountStatus(ctx context.Context, memberID int64, billingStatus string) (Account, error) {
	if !validBillingStatuses[billingStatus] {
		return Account{}, fmt.Errorf("%w: billing_status must be one of current|delinquent|cancelled", ErrInvalidInput)
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return Account{}, err
	}
	defer tx.Rollback() //nolint:errcheck — 兜底回滚

	now := time.Now().UTC().Format(time.RFC3339)
	res, err := tx.ExecContext(ctx, `UPDATE billing_accounts SET billing_status = ?, updated_at = ? WHERE member_id = ?`, billingStatus, now, memberID)
	if err != nil {
		if isNoSuchTable(err) {
			return Account{}, ErrNotMigrated
		}
		return Account{}, err
	}
	n, err := res.RowsAffected()
	if err != nil {
		return Account{}, err
	}
	if n == 0 {
		return Account{}, ErrNotFound
	}
	acc, err := scanAccount(tx.QueryRowContext(ctx, `SELECT `+accountColumns+` FROM billing_accounts WHERE member_id = ?`, memberID))
	if err != nil {
		return Account{}, err
	}
	if err := tx.Commit(); err != nil {
		return Account{}, err
	}
	return acc, nil
}
