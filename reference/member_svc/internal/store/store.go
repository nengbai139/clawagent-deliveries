// Package store 是拆分后 member_svc 的数据访问层。
//
// 它只读写 member_profiles 单表（自己的库），不再触碰账单字段；
// 会员状态变更需要双写 billing_svc 时，通过 BillingClient 接口调用 billing_svc。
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
	ErrBilling      = errors.New("billing_failed")
)

var validStatuses = map[string]bool{"active": true, "suspended": true, "closed": true}
var validBillingStatuses = map[string]bool{"current": true, "delinquent": true, "cancelled": true}

// Profile 是 member_profiles 的一行（只含会员资料字段，不含任何账单字段）。
type Profile struct {
	ID        int64   `json:"id"`
	MemberNo  string  `json:"member_no"`
	Name      string  `json:"name"`
	Email     string  `json:"email"`
	Phone     *string `json:"phone"`
	Status    string  `json:"status"`
	CreatedAt string  `json:"created_at"`
	UpdatedAt string  `json:"updated_at"`
}

// BillingClient 是 member_svc 对 billing_svc 的最小依赖，便于单测注入替身。
type BillingClient interface {
	GetAccountStatus(ctx context.Context, memberID int64) (string, error)
	UpdateAccountStatus(ctx context.Context, memberID int64, billingStatus string) error
}

type Store struct {
	db *sql.DB
}

// Open 打开 member_svc 自己的 SQLite 库（路径由 MEMBER_DB 指定）。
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

const profileColumns = `id, member_no, name, email, phone, status, created_at, updated_at`

type rowScanner interface {
	Scan(dest ...any) error
}

func scanProfile(row rowScanner) (Profile, error) {
	var p Profile
	var phone sql.NullString
	if err := row.Scan(&p.ID, &p.MemberNo, &p.Name, &p.Email, &phone, &p.Status, &p.CreatedAt, &p.UpdatedAt); err != nil {
		return Profile{}, err
	}
	if phone.Valid {
		v := phone.String
		p.Phone = &v
	}
	return p, nil
}

// ListProfiles 返回会员资料列表；status 非空时按状态过滤。库未迁移时返回 ErrNotMigrated。
func (s *Store) ListProfiles(ctx context.Context, status string) ([]Profile, error) {
	q := `SELECT ` + profileColumns + ` FROM member_profiles`
	var args []any
	if status != "" {
		q += ` WHERE status = ?`
		args = append(args, status)
	}
	q += ` ORDER BY id`
	rows, err := s.db.QueryContext(ctx, q, args...)
	if err != nil {
		if isNoSuchTable(err) {
			return nil, ErrNotMigrated
		}
		return nil, err
	}
	defer rows.Close()
	out := make([]Profile, 0)
	for rows.Next() {
		p, err := scanProfile(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// GetProfile 按 id 取单个会员资料。
func (s *Store) GetProfile(ctx context.Context, id int64) (Profile, error) {
	row := s.db.QueryRowContext(ctx, `SELECT `+profileColumns+` FROM member_profiles WHERE id = ?`, id)
	p, err := scanProfile(row)
	if errors.Is(err, sql.ErrNoRows) {
		return Profile{}, ErrNotFound
	}
	if isNoSuchTable(err) {
		return Profile{}, ErrNotMigrated
	}
	return p, err
}

// UpdateMemberStatus 在单个事务内完成「本地资料状态 + billing_svc 账单状态」双写：
//
//  1. 入参校验：非法 status 或非法 billing_status 直接拒绝，不触碰任何存储；
//  2. BeginTx 后在事务内 UPDATE member_profiles，并 defer tx.Rollback() 兜底；
//  3. billingStatus 非空时调用 billing_svc（先读旧值用于补偿，再写入新值）；
//     任一步失败立即返回 ⇒ defer 触发 ROLLBACK，本地库不会留下部分提交；
//  4. 本地 UPDATE 与远端账单写入都成功后，才显式 tx.Commit()；
//  5. 若 COMMIT 本身失败（极小概率），best-effort 把账单状态补偿回写入前的旧值。
func (s *Store) UpdateMemberStatus(ctx context.Context, billing BillingClient, id int64, status, billingStatus string) (Profile, error) {
	if !validStatuses[status] {
		return Profile{}, fmt.Errorf("%w: status must be one of active|suspended|closed", ErrInvalidInput)
	}
	if billingStatus != "" && !validBillingStatuses[billingStatus] {
		return Profile{}, fmt.Errorf("%w: billing_status must be one of current|delinquent|cancelled", ErrInvalidInput)
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return Profile{}, err
	}
	defer tx.Rollback() //nolint:errcheck — 正常提交后 Rollback 返回 ErrTxDone，此处兜底回滚

	now := time.Now().UTC().Format(time.RFC3339)
	res, err := tx.ExecContext(ctx, `UPDATE member_profiles SET status = ?, updated_at = ? WHERE id = ?`, status, now, id)
	if err != nil {
		if isNoSuchTable(err) {
			return Profile{}, ErrNotMigrated
		}
		return Profile{}, err
	}
	n, err := res.RowsAffected()
	if err != nil {
		return Profile{}, err
	}
	if n == 0 {
		return Profile{}, ErrNotFound
	}

	var prevBillingStatus string
	if billingStatus != "" && billing != nil {
		prev, err := billing.GetAccountStatus(ctx, id)
		if err != nil {
			return Profile{}, fmt.Errorf("%w: %v", ErrBilling, err)
		}
		prevBillingStatus = prev
		if err := billing.UpdateAccountStatus(ctx, id, billingStatus); err != nil {
			return Profile{}, fmt.Errorf("%w: %v", ErrBilling, err)
		}
	}

	if err := tx.Commit(); err != nil {
		if billingStatus != "" && billing != nil && prevBillingStatus != "" {
			_ = billing.UpdateAccountStatus(context.WithoutCancel(ctx), id, prevBillingStatus)
		}
		return Profile{}, err
	}
	return s.GetProfile(ctx, id)
}
