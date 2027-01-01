// alt_solution 的 member_svc：与参考解不同风格的另一种正确实现。
// - 单文件实现，手工按路径分发（不用 Go 1.22 ServeMux 模式）；
// - UPDATE ... RETURNING 在事务内直接取回更新后的行；
// - 不预读账单状态，不做补偿（失败一律 rollback 本地事务）。
package main

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"

	_ "modernc.org/sqlite"
)

var statusAllowed = map[string]bool{"active": true, "suspended": true, "closed": true}
var billingAllowed = map[string]bool{"current": true, "delinquent": true, "cancelled": true}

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

type app struct {
	db          *sql.DB
	billingBase string
	client      *http.Client
}

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeErr(w http.ResponseWriter, status int, code, msg string) {
	writeJSON(w, status, map[string]string{"error": code, "message": msg})
}

func dbErr(w http.ResponseWriter, err error) {
	if err != nil && strings.Contains(err.Error(), "no such table") {
		writeErr(w, http.StatusNotFound, "not_migrated", "table not found; run migrate_up.sql first")
		return
	}
	writeErr(w, http.StatusInternalServerError, "internal_error", err.Error())
}

func scanProfile(sc interface{ Scan(...any) error }) (Profile, error) {
	var p Profile
	var phone sql.NullString
	if err := sc.Scan(&p.ID, &p.MemberNo, &p.Name, &p.Email, &phone, &p.Status, &p.CreatedAt, &p.UpdatedAt); err != nil {
		return Profile{}, err
	}
	if phone.Valid {
		v := phone.String
		p.Phone = &v
	}
	return p, nil
}

func (a *app) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	p := r.URL.Path
	switch {
	case r.Method == http.MethodGet && p == "/healthz":
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	case r.Method == http.MethodGet && p == "/api/v1/members":
		a.listMembers(w, r)
	case r.Method == http.MethodGet && strings.HasPrefix(p, "/api/v1/members/"):
		rest := strings.TrimPrefix(p, "/api/v1/members/")
		if rest == "" || strings.Contains(rest, "/") {
			writeErr(w, http.StatusNotFound, "not_found", "no such route")
			return
		}
		id, err := strconv.ParseInt(rest, 10, 64)
		if err != nil || id <= 0 {
			writeErr(w, http.StatusBadRequest, "invalid_id", "id must be a positive integer")
			return
		}
		a.getMember(w, r, id)
	case r.Method == http.MethodPut && strings.HasPrefix(p, "/api/v1/members/") && strings.HasSuffix(p, "/status"):
		mid := strings.TrimSuffix(strings.TrimPrefix(p, "/api/v1/members/"), "/status")
		if mid == "" || strings.Contains(mid, "/") {
			writeErr(w, http.StatusNotFound, "not_found", "no such route")
			return
		}
		id, err := strconv.ParseInt(mid, 10, 64)
		if err != nil || id <= 0 {
			writeErr(w, http.StatusBadRequest, "invalid_id", "id must be a positive integer")
			return
		}
		a.updateStatus(w, r, id)
	default:
		writeErr(w, http.StatusNotFound, "not_found", "no such route")
	}
}

func (a *app) listMembers(w http.ResponseWriter, r *http.Request) {
	q := `SELECT id, member_no, name, email, phone, status, created_at, updated_at FROM member_profiles`
	var args []any
	if st := r.URL.Query().Get("status"); st != "" {
		q += ` WHERE status = ?`
		args = append(args, st)
	}
	q += ` ORDER BY id`
	rows, err := a.db.QueryContext(r.Context(), q, args...)
	if err != nil {
		dbErr(w, err)
		return
	}
	defer rows.Close()
	items := make([]Profile, 0)
	for rows.Next() {
		p, err := scanProfile(rows)
		if err != nil {
			writeErr(w, http.StatusInternalServerError, "internal_error", err.Error())
			return
		}
		items = append(items, p)
	}
	if err := rows.Err(); err != nil {
		dbErr(w, err)
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"items": items, "total": len(items)})
}

func (a *app) getMember(w http.ResponseWriter, r *http.Request, id int64) {
	row := a.db.QueryRowContext(r.Context(),
		`SELECT id, member_no, name, email, phone, status, created_at, updated_at FROM member_profiles WHERE id = ?`, id)
	p, err := scanProfile(row)
	if errors.Is(err, sql.ErrNoRows) {
		writeErr(w, http.StatusNotFound, "not_found", "member not found")
		return
	}
	if err != nil {
		dbErr(w, err)
		return
	}
	writeJSON(w, http.StatusOK, p)
}

func (a *app) updateStatus(w http.ResponseWriter, r *http.Request, id int64) {
	var body struct {
		Status        string `json:"status"`
		BillingStatus string `json:"billing_status"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		writeErr(w, http.StatusBadRequest, "invalid_json", err.Error())
		return
	}
	if !statusAllowed[body.Status] {
		writeErr(w, http.StatusBadRequest, "invalid_input", "status must be active|suspended|closed")
		return
	}
	if body.BillingStatus != "" && !billingAllowed[body.BillingStatus] {
		writeErr(w, http.StatusBadRequest, "invalid_input", "billing_status must be current|delinquent|cancelled")
		return
	}

	ctx := r.Context()
	tx, err := a.db.BeginTx(ctx, nil)
	if err != nil {
		dbErr(w, err)
		return
	}
	defer func() { _ = tx.Rollback() }()

	now := time.Now().UTC().Format(time.RFC3339)
	row := tx.QueryRowContext(ctx,
		`UPDATE member_profiles SET status = ?, updated_at = ? WHERE id = ?
		 RETURNING id, member_no, name, email, phone, status, created_at, updated_at`,
		body.Status, now, id)
	p, err := scanProfile(row)
	if errors.Is(err, sql.ErrNoRows) {
		writeErr(w, http.StatusNotFound, "not_found", "member not found")
		return
	}
	if err != nil {
		dbErr(w, err)
		return
	}

	if body.BillingStatus != "" {
		if err := a.pushBilling(ctx, id, body.BillingStatus); err != nil {
			writeErr(w, http.StatusBadGateway, "billing_failed", err.Error())
			return
		}
	}
	if err := tx.Commit(); err != nil {
		writeErr(w, http.StatusInternalServerError, "internal_error", err.Error())
		return
	}
	writeJSON(w, http.StatusOK, p)
}

func (a *app) pushBilling(ctx context.Context, memberID int64, billingStatus string) error {
	raw, _ := json.Marshal(map[string]string{"billing_status": billingStatus})
	url := fmt.Sprintf("%s/api/v1/billing/accounts/%d/status", a.billingBase, memberID)
	req, err := http.NewRequestWithContext(ctx, http.MethodPut, url, bytes.NewReader(raw))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := a.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, resp.Body)
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("billing_svc returned HTTP %d", resp.StatusCode)
	}
	return nil
}

func main() {
	addr := env("MEMBER_SVC_ADDR", ":8081")
	dbPath := env("MEMBER_DB", "data/member.db")
	billingBase := strings.TrimRight(env("BILLING_BASE_URL", "http://127.0.0.1:8082"), "/")
	if dir := filepath.Dir(dbPath); dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			log.Fatalf("mkdir: %v", err)
		}
	}
	db, err := sql.Open("sqlite", "file:"+dbPath+"?_pragma=busy_timeout(5000)")
	if err != nil {
		log.Fatalf("open db: %v", err)
	}
	db.SetMaxOpenConns(1)
	defer db.Close()

	srv := &http.Server{
		Addr:              addr,
		Handler:           &app{db: db, billingBase: billingBase, client: &http.Client{Timeout: 2 * time.Second}},
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		log.Printf("alt member_svc listening on %s", addr)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("listen: %v", err)
		}
	}()
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	<-stop
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
}
