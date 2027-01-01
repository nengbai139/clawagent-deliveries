// alt_solution 的 billing_svc：另一种正确实现（单文件、手工路径分发、UPDATE ... RETURNING）。
package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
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

var billingAllowed = map[string]bool{"current": true, "delinquent": true, "cancelled": true}

type Account struct {
	MemberID      int64  `json:"member_id"`
	PlanCode      string `json:"plan_code"`
	BalanceCents  int64  `json:"balance_cents"`
	BillingStatus string `json:"billing_status"`
	CreatedAt     string `json:"created_at"`
	UpdatedAt     string `json:"updated_at"`
}

type app struct {
	db *sql.DB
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

func scanAccount(sc interface{ Scan(...any) error }) (Account, error) {
	var a Account
	err := sc.Scan(&a.MemberID, &a.PlanCode, &a.BalanceCents, &a.BillingStatus, &a.CreatedAt, &a.UpdatedAt)
	return a, err
}

func (a *app) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	p := r.URL.Path
	switch {
	case r.Method == http.MethodGet && p == "/healthz":
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	case r.Method == http.MethodGet && p == "/api/v1/billing/accounts":
		a.listAccounts(w, r)
	case r.Method == http.MethodGet && strings.HasPrefix(p, "/api/v1/billing/accounts/"):
		rest := strings.TrimPrefix(p, "/api/v1/billing/accounts/")
		if rest == "" || strings.Contains(rest, "/") {
			writeErr(w, http.StatusNotFound, "not_found", "no such route")
			return
		}
		id, err := strconv.ParseInt(rest, 10, 64)
		if err != nil || id <= 0 {
			writeErr(w, http.StatusBadRequest, "invalid_id", "member_id must be a positive integer")
			return
		}
		a.getAccount(w, r, id)
	case r.Method == http.MethodPut && strings.HasPrefix(p, "/api/v1/billing/accounts/") && strings.HasSuffix(p, "/status"):
		mid := strings.TrimSuffix(strings.TrimPrefix(p, "/api/v1/billing/accounts/"), "/status")
		if mid == "" || strings.Contains(mid, "/") {
			writeErr(w, http.StatusNotFound, "not_found", "no such route")
			return
		}
		id, err := strconv.ParseInt(mid, 10, 64)
		if err != nil || id <= 0 {
			writeErr(w, http.StatusBadRequest, "invalid_id", "member_id must be a positive integer")
			return
		}
		a.updateStatus(w, r, id)
	default:
		writeErr(w, http.StatusNotFound, "not_found", "no such route")
	}
}

func (a *app) listAccounts(w http.ResponseWriter, r *http.Request) {
	q := `SELECT member_id, plan_code, balance_cents, billing_status, created_at, updated_at FROM billing_accounts`
	var args []any
	if st := r.URL.Query().Get("billing_status"); st != "" {
		q += ` WHERE billing_status = ?`
		args = append(args, st)
	}
	q += ` ORDER BY member_id`
	rows, err := a.db.QueryContext(r.Context(), q, args...)
	if err != nil {
		dbErr(w, err)
		return
	}
	defer rows.Close()
	items := make([]Account, 0)
	for rows.Next() {
		acc, err := scanAccount(rows)
		if err != nil {
			writeErr(w, http.StatusInternalServerError, "internal_error", err.Error())
			return
		}
		items = append(items, acc)
	}
	if err := rows.Err(); err != nil {
		dbErr(w, err)
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"items": items, "total": len(items)})
}

func (a *app) getAccount(w http.ResponseWriter, r *http.Request, id int64) {
	row := a.db.QueryRowContext(r.Context(),
		`SELECT member_id, plan_code, balance_cents, billing_status, created_at, updated_at FROM billing_accounts WHERE member_id = ?`, id)
	acc, err := scanAccount(row)
	if errors.Is(err, sql.ErrNoRows) {
		writeErr(w, http.StatusNotFound, "not_found", "billing account not found")
		return
	}
	if err != nil {
		dbErr(w, err)
		return
	}
	writeJSON(w, http.StatusOK, acc)
}

func (a *app) updateStatus(w http.ResponseWriter, r *http.Request, id int64) {
	var body struct {
		BillingStatus string `json:"billing_status"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
		writeErr(w, http.StatusBadRequest, "invalid_json", err.Error())
		return
	}
	if !billingAllowed[body.BillingStatus] {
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
		`UPDATE billing_accounts SET billing_status = ?, updated_at = ? WHERE member_id = ?
		 RETURNING member_id, plan_code, balance_cents, billing_status, created_at, updated_at`,
		body.BillingStatus, now, id)
	acc, err := scanAccount(row)
	if errors.Is(err, sql.ErrNoRows) {
		writeErr(w, http.StatusNotFound, "not_found", "billing account not found")
		return
	}
	if err != nil {
		dbErr(w, err)
		return
	}
	if err := tx.Commit(); err != nil {
		writeErr(w, http.StatusInternalServerError, "internal_error", err.Error())
		return
	}
	writeJSON(w, http.StatusOK, acc)
}

func main() {
	addr := env("BILLING_SVC_ADDR", ":8082")
	dbPath := env("BILLING_DB", "data/billing.db")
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
	srv := &http.Server{Addr: addr, Handler: &app{db: db}, ReadHeaderTimeout: 5 * time.Second}
	go func() {
		log.Printf("alt billing_svc listening on %s", addr)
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
