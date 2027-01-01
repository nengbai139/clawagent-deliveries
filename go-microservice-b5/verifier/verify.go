package main

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	_ "modernc.org/sqlite"
)

const (
	requestTimeout     = 2 * time.Second
	p95Threshold       = 1000 * time.Millisecond
	perfRounds         = 5
	perfRequests       = 100
	perfWorkers        = 10
	concurrencyRounds  = 5
	concurrencyWorkers = 20
	seedRowCount       = 5
)

type checkResult struct {
	Name     string
	Passed   bool
	Detail   string
	Duration time.Duration
}

type harness struct {
	targetDir    string
	workDir      string
	serverBin    string
	migrateBin   string
	inventoryBin string
}

type orderResponse struct {
	ID           int64  `json:"id"`
	OrderNo      string `json:"order_no"`
	CustomerName string `json:"customer_name"`
	AmountCents  int64  `json:"amount_cents"`
	Currency     string `json:"currency"`
	Status       string `json:"status"`
	CreatedAt    string `json:"created_at"`
}

type errorResponse struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

type syncBuffer struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (b *syncBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.Write(p)
}

func (b *syncBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.String()
}

func withEnv(base []string, kv ...string) []string {
	drop := make(map[string]bool)
	for i := 0; i+1 < len(kv); i += 2 {
		drop[kv[i]] = true
	}
	out := make([]string, 0, len(base)+len(kv))
	for _, entry := range base {
		key := entry
		if idx := strings.IndexByte(entry, '='); idx >= 0 {
			key = entry[:idx]
		}
		if !drop[key] {
			out = append(out, entry)
		}
	}
	for i := 0; i+1 < len(kv); i += 2 {
		out = append(out, kv[i]+"="+kv[i+1])
	}
	return out
}

func buildTarget(ctx context.Context, targetDir, workDir string) (*harness, error) {
	serverBin := filepath.Join(workDir, "orders-server")
	migrateBin := filepath.Join(workDir, "orders-migrate")
	inventoryBin := filepath.Join(workDir, "inventory-server")
	env := withEnv(os.Environ(), "CGO_ENABLED", "0")

	for _, item := range []struct{ out, pkg string }{
		{serverBin, "./cmd/server"},
		{migrateBin, "./cmd/migrate"},
		{inventoryBin, "./cmd/inventory"},
	} {
		cmd := exec.CommandContext(ctx, "go", "build", "-o", item.out, item.pkg)
		cmd.Dir = targetDir
		cmd.Env = env
		var stderr bytes.Buffer
		cmd.Stderr = &stderr
		if err := cmd.Run(); err != nil {
			return nil, fmt.Errorf("go build %s failed: %v: %s", item.pkg, err, strings.TrimSpace(stderr.String()))
		}
	}

	return &harness{
		targetDir:    targetDir,
		workDir:      workDir,
		serverBin:    serverBin,
		migrateBin:   migrateBin,
		inventoryBin: inventoryBin,
	}, nil
}

func (h *harness) newDBPath(name string) string {
	return filepath.Join(h.workDir, name+".db")
}

func (h *harness) runMigrate(ctx context.Context, dbPath, action string) (string, error) {
	cmd := exec.CommandContext(ctx, h.migrateBin, action)
	cmd.Dir = h.targetDir
	cmd.Env = withEnv(os.Environ(), "ORDERS_DB_PATH", dbPath)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return string(out), fmt.Errorf("migrate %s failed: %v (output: %s)", action, err, strings.TrimSpace(string(out)))
	}
	return string(out), nil
}

type runningServer struct {
	cmd     *exec.Cmd
	baseURL string
	logs    *syncBuffer
	done    chan struct{}
	once    sync.Once
	stopInv func()
}

func freePort() (int, error) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return 0, err
	}
	defer ln.Close()
	return ln.Addr().(*net.TCPAddr).Port, nil
}

// startInventory 启动库存服务，返回它的 baseURL 与停止函数。
func (h *harness) startInventory(ctx context.Context, stock map[string]int) (string, func(), error) {
	port, err := freePort()
	if err != nil {
		return "", nil, fmt.Errorf("allocate inventory port: %v", err)
	}
	addr := fmt.Sprintf("127.0.0.1:%d", port)

	stockPairs := make([]string, 0, len(stock))
	for k, v := range stock {
		stockPairs = append(stockPairs, fmt.Sprintf("%s=%d", k, v))
	}

	cmd := exec.Command(h.inventoryBin)
	cmd.Dir = h.targetDir
	logs := &syncBuffer{}
	cmd.Stdout = logs
	cmd.Stderr = logs
	cmd.Env = withEnv(os.Environ(), "INVENTORY_ADDR", addr, "INVENTORY_SKU_STOCK", strings.Join(stockPairs, ","))
	if err := cmd.Start(); err != nil {
		return "", nil, fmt.Errorf("start inventory: %v", err)
	}
	done := make(chan struct{})
	go func() {
		_ = cmd.Wait()
		close(done)
	}()
	stop := func() {
		_ = cmd.Process.Signal(syscall.SIGTERM)
		select {
		case <-done:
		case <-time.After(3 * time.Second):
			_ = cmd.Process.Kill()
			<-done
		}
	}

	baseURL := "http://" + addr
	client := &http.Client{Timeout: 500 * time.Millisecond}
	deadline := time.Now().Add(5 * time.Second)
	for {
		if time.Now().After(deadline) {
			stop()
			return "", nil, fmt.Errorf("inventory on %s did not become healthy: %s", addr, strings.TrimSpace(logs.String()))
		}
		select {
		case <-ctx.Done():
			stop()
			return "", nil, ctx.Err()
		default:
		}
		req, _ := http.NewRequestWithContext(ctx, http.MethodGet, baseURL+"/healthz", nil)
		resp, err := client.Do(req)
		if err == nil {
			_, _ = io.Copy(io.Discard, resp.Body)
			_ = resp.Body.Close()
			if resp.StatusCode == http.StatusOK {
				return baseURL, stop, nil
			}
		}
		time.Sleep(40 * time.Millisecond)
	}
}

// startServer 启动订单服务。若提供了 inventoryBaseURL，则订单服务会通过
// INVENTORY_BASE_URL 调用库存服务（微服务间通信）；若为空，则自动启动一个
// 充足库存的 inventory 服务并连接（保证普通检查不会因库存耗尽失败）。
func (h *harness) startServer(ctx context.Context, dbPath string, inventoryBaseURL string) (*runningServer, error) {
	var stopInv func()
	if inventoryBaseURL == "" {
		invURL, stop, err := h.startInventory(ctx, map[string]int{"SKU-DEFAULT": 100000})
		if err != nil {
			return nil, fmt.Errorf("start inventory: %v", err)
		}
		inventoryBaseURL = invURL
		stopInv = stop
	}

	port, err := freePort()
	if err != nil {
		if stopInv != nil {
			stopInv()
		}
		return nil, fmt.Errorf("allocate port: %v", err)
	}
	addr := fmt.Sprintf("127.0.0.1:%d", port)

	cmd := exec.Command(h.serverBin)
	cmd.Dir = h.targetDir
	logs := &syncBuffer{}
	cmd.Stdout = logs
	cmd.Stderr = logs
	cmdEnv := withEnv(os.Environ(), "ORDERS_ADDR", addr, "ORDERS_DB_PATH", dbPath)
	if inventoryBaseURL != "" {
		cmdEnv = withEnv(cmdEnv, "INVENTORY_BASE_URL", inventoryBaseURL)
	}
	cmd.Env = cmdEnv
	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("start server: %v", err)
	}
	done := make(chan struct{})
	go func() {
		_ = cmd.Wait()
		close(done)
	}()
	srv := &runningServer{cmd: cmd, baseURL: "http://" + addr, logs: logs, done: done, stopInv: stopInv}

	client := &http.Client{Timeout: 500 * time.Millisecond}
	deadline := time.Now().Add(5 * time.Second)
	for {
		if time.Now().After(deadline) {
			srv.stop()
			return nil, fmt.Errorf("server on %s did not become healthy: %s", addr, strings.TrimSpace(logs.String()))
		}
		select {
		case <-ctx.Done():
			srv.stop()
			return nil, ctx.Err()
		default:
		}
		req, _ := http.NewRequestWithContext(ctx, http.MethodGet, srv.baseURL+"/healthz", nil)
		resp, err := client.Do(req)
		if err == nil {
			_, _ = io.Copy(io.Discard, resp.Body)
			_ = resp.Body.Close()
			if resp.StatusCode == http.StatusOK {
				return srv, nil
			}
		}
		time.Sleep(40 * time.Millisecond)
	}
}

func (s *runningServer) stop() {
	s.once.Do(func() {
		if s.cmd.Process != nil {
			_ = s.cmd.Process.Signal(syscall.SIGTERM)
		}
		select {
		case <-s.done:
		case <-time.After(3 * time.Second):
			if s.cmd.Process != nil {
				_ = s.cmd.Process.Kill()
			}
			<-s.done
		}
		if s.stopInv != nil {
			s.stopInv()
		}
	})
}

func openInspector(dbPath string) (*sql.DB, error) {
	db, err := sql.Open("sqlite", "file:"+dbPath+"?_pragma=busy_timeout(5000)")
	if err != nil {
		return nil, err
	}
	if err := db.Ping(); err != nil {
		_ = db.Close()
		return nil, err
	}
	return db, nil
}

func tableExists(db *sql.DB, table string) (bool, error) {
	var count int
	err := db.QueryRow(
		`SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?`, table,
	).Scan(&count)
	return count > 0, err
}

func uniqueIndexColumns(db *sql.DB, indexName string) ([]string, error) {
	escaped := strings.ReplaceAll(indexName, "'", "''")
	rows, err := db.Query(fmt.Sprintf(`PRAGMA index_info('%s')`, escaped))
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var cols []string
	for rows.Next() {
		var seqno, cid int
		var name sql.NullString
		if err := rows.Scan(&seqno, &cid, &name); err != nil {
			return nil, err
		}
		if name.Valid {
			cols = append(cols, name.String)
		}
	}
	return cols, rows.Err()
}

func schemaContractProblems(db *sql.DB) ([]string, error) {
	var problems []string
	exists, err := tableExists(db, "orders")
	if err != nil {
		return nil, err
	}
	if !exists {
		return []string{"table orders is missing"}, nil
	}

	rows, err := db.Query(`PRAGMA table_info('orders')`)
	if err != nil {
		return nil, err
	}
	haveCols := make(map[string]bool)
	for rows.Next() {
		var cid, notnull, pk int
		var name, ctype string
		var dflt sql.NullString
		if err := rows.Scan(&cid, &name, &ctype, &notnull, &dflt, &pk); err != nil {
			_ = rows.Close()
			return nil, err
		}
		haveCols[name] = true
	}
	if err := rows.Err(); err != nil {
		_ = rows.Close()
		return nil, err
	}
	_ = rows.Close()
	for _, col := range []string{"id", "order_no", "customer_name", "amount_cents", "currency", "status", "created_at"} {
		if !haveCols[col] {
			problems = append(problems, fmt.Sprintf("column orders.%s is missing", col))
		}
	}

	idxRows, err := db.Query(`PRAGMA index_list('orders')`)
	if err != nil {
		return nil, err
	}
	type indexInfo struct {
		name   string
		unique bool
	}
	var indices []indexInfo
	for idxRows.Next() {
		var seq, unique, partial int
		var name, origin string
		if err := idxRows.Scan(&seq, &name, &unique, &origin, &partial); err != nil {
			_ = idxRows.Close()
			return nil, err
		}
		if unique == 1 {
			indices = append(indices, indexInfo{name: name, unique: true})
		}
	}
	if err := idxRows.Err(); err != nil {
		_ = idxRows.Close()
		return nil, err
	}
	_ = idxRows.Close()

	uniqueOrderNo := false
	for _, idx := range indices {
		cols, err := uniqueIndexColumns(db, idx.name)
		if err != nil {
			return nil, err
		}
		if len(cols) == 1 && cols[0] == "order_no" {
			uniqueOrderNo = true
			break
		}
	}
	if !uniqueOrderNo {
		problems = append(problems, "orders.order_no has no UNIQUE constraint (expected a unique index on order_no)")
	}
	return problems, nil
}

func (h *harness) prepareSchema(ctx context.Context, dbPath string) error {
	if _, err := h.runMigrate(ctx, dbPath, "up"); err != nil {
		return err
	}
	db, err := openInspector(dbPath)
	if err != nil {
		return fmt.Errorf("open database for schema inspection: %v", err)
	}
	defer db.Close()
	problems, err := schemaContractProblems(db)
	if err != nil {
		return fmt.Errorf("inspect schema: %v", err)
	}
	if len(problems) > 0 {
		return fmt.Errorf("schema contract not satisfied: %s", strings.Join(problems, "; "))
	}
	return nil
}

func doJSON(ctx context.Context, client *http.Client, method, url string, body any) (int, []byte, time.Duration, error) {
	var rdr io.Reader
	if body != nil {
		raw, err := json.Marshal(body)
		if err != nil {
			return 0, nil, 0, err
		}
		rdr = bytes.NewReader(raw)
	}
	req, err := http.NewRequestWithContext(ctx, method, url, rdr)
	if err != nil {
		return 0, nil, 0, err
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	start := time.Now()
	resp, err := client.Do(req)
	elapsed := time.Since(start)
	if err != nil {
		return 0, nil, elapsed, err
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		return resp.StatusCode, nil, elapsed, err
	}
	return resp.StatusCode, raw, elapsed, nil
}

func decodeErrorCode(raw []byte) string {
	var eb errorResponse
	if err := json.Unmarshal(raw, &eb); err != nil {
		return ""
	}
	return eb.Code
}

func passResult(detail string) checkResult { return checkResult{Passed: true, Detail: detail} }
func failResult(format string, args ...any) checkResult {
	return checkResult{Passed: false, Detail: fmt.Sprintf(format, args...)}
}

func (h *harness) checkMigrationUp(ctx context.Context) checkResult {
	dbPath := h.newDBPath("migration_up")
	if _, err := h.runMigrate(ctx, dbPath, "up"); err != nil {
		return failResult("%v", err)
	}
	db, err := openInspector(dbPath)
	if err != nil {
		return failResult("open database after up: %v", err)
	}
	problems, err := schemaContractProblems(db)
	if err != nil {
		_ = db.Close()
		return failResult("inspect schema after up: %v", err)
	}
	if len(problems) > 0 {
		_ = db.Close()
		return failResult("empty DB + migrate up: %s", strings.Join(problems, "; "))
	}
	var sqliteVersion string
	if err := db.QueryRow(`SELECT sqlite_version()`).Scan(&sqliteVersion); err != nil {
		_ = db.Close()
		return failResult("query sqlite_version: %v", err)
	}
	_ = db.Close()

	if _, err := h.runMigrate(ctx, dbPath, "seed"); err != nil {
		return failResult("seed after up: %v", err)
	}
	db, err = openInspector(dbPath)
	if err != nil {
		return failResult("open database after seed: %v", err)
	}
	defer db.Close()
	var rows, distinct int
	if err := db.QueryRow(`SELECT COUNT(*), COUNT(DISTINCT order_no) FROM orders`).Scan(&rows, &distinct); err != nil {
		return failResult("count seeded rows: %v", err)
	}
	if rows != seedRowCount || distinct != seedRowCount {
		return failResult("seed rows=%d distinct order_no=%d, want %d/%d", rows, distinct, seedRowCount, seedRowCount)
	}
	return passResult(fmt.Sprintf(
		"empty DB -> up ok; orders table with required columns and UNIQUE(order_no); seed loaded %d distinct fictional rows; sqlite_version=%s",
		rows, sqliteVersion,
	))
}

func (h *harness) checkMigrationDown(ctx context.Context) checkResult {
	dbPath := h.newDBPath("migration_down")
	if _, err := h.runMigrate(ctx, dbPath, "up"); err != nil {
		return failResult("migrate up failed: %v", err)
	}
	db, err := openInspector(dbPath)
	if err != nil {
		return failResult("open database after up: %v", err)
	}
	exists, err := tableExists(db, "orders")
	_ = db.Close()
	if err != nil {
		return failResult("check orders after up: %v", err)
	}
	if !exists {
		return failResult("migrate up did not create table orders")
	}

	if _, err := h.runMigrate(ctx, dbPath, "down"); err != nil {
		return failResult("migrate down failed: %v", err)
	}
	db, err = openInspector(dbPath)
	if err != nil {
		return failResult("open database after down: %v", err)
	}
	defer db.Close()
	rows, err := db.Query(`SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name`)
	if err != nil {
		return failResult("list tables after down: %v", err)
	}
	var remaining []string
	for rows.Next() {
		var name string
		if err := rows.Scan(&name); err != nil {
			_ = rows.Close()
			return failResult("scan table name: %v", err)
		}
		remaining = append(remaining, name)
	}
	if err := rows.Err(); err != nil {
		_ = rows.Close()
		return failResult("iterate tables after down: %v", err)
	}
	_ = rows.Close()
	if len(remaining) > 0 {
		return failResult("migrate down left user tables behind: %s", strings.Join(remaining, ", "))
	}
	return passResult("up -> orders table created; down -> 0 user tables remain")
}

func (h *harness) checkCorrectnessCreateGet(ctx context.Context) checkResult {
	dbPath := h.newDBPath("correctness")
	if err := h.prepareSchema(ctx, dbPath); err != nil {
		return failResult("%v", err)
	}
	srv, err := h.startServer(ctx, dbPath, "")
	if err != nil {
		return failResult("%v", err)
	}
	defer srv.stop()
	client := &http.Client{Timeout: requestTimeout}

	payload := map[string]any{
		"order_no":      "ORD-VERIFY-0001",
		"customer_name": "验收虚构客户甲",
		"amount_cents":  2599,
		"currency":      "CNY",
	}
	status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", payload)
	if err != nil {
		return failResult("POST /api/v1/orders request error: %v", err)
	}
	if status != http.StatusCreated {
		return failResult("POST /api/v1/orders status=%d body=%s, want 201", status, strings.TrimSpace(string(raw)))
	}
	var created orderResponse
	if err := json.Unmarshal(raw, &created); err != nil {
		return failResult("POST response is not valid JSON: %v", err)
	}
	if created.ID <= 0 || created.OrderNo != "ORD-VERIFY-0001" || created.CustomerName != "验收虚构客户甲" ||
		created.AmountCents != 2599 || created.Currency != "CNY" || created.Status != "pending" {
		return failResult("POST response fields mismatch: %+v", created)
	}
	if _, err := time.Parse(time.RFC3339, created.CreatedAt); err != nil {
		return failResult("POST created_at=%q is not RFC3339: %v", created.CreatedAt, err)
	}

	db, err := openInspector(dbPath)
	if err != nil {
		return failResult("open database for state check: %v", err)
	}
	var dbID, dbAmount int64
	var dbOrderNo, dbCustomer, dbCurrency, dbStatus, dbCreated string
	err = db.QueryRow(
		`SELECT id, order_no, customer_name, amount_cents, currency, status, created_at FROM orders WHERE order_no = ?`,
		"ORD-VERIFY-0001",
	).Scan(&dbID, &dbOrderNo, &dbCustomer, &dbAmount, &dbCurrency, &dbStatus, &dbCreated)
	if err != nil {
		_ = db.Close()
		return failResult("created row missing in database: %v", err)
	}
	if dbID != created.ID || dbOrderNo != created.OrderNo || dbCustomer != created.CustomerName ||
		dbAmount != created.AmountCents || dbCurrency != created.Currency || dbStatus != created.Status ||
		dbCreated != created.CreatedAt {
		_ = db.Close()
		return failResult("database row does not match POST response")
	}

	status, raw, _, err = doJSON(ctx, client, http.MethodGet, fmt.Sprintf("%s/api/v1/orders/%d", srv.baseURL, created.ID), nil)
	if err != nil {
		_ = db.Close()
		return failResult("GET /api/v1/orders/{id} request error: %v", err)
	}
	if status != http.StatusOK {
		_ = db.Close()
		return failResult("GET /api/v1/orders/%d status=%d body=%s, want 200", created.ID, status, strings.TrimSpace(string(raw)))
	}
	var fetched orderResponse
	if err := json.Unmarshal(raw, &fetched); err != nil {
		_ = db.Close()
		return failResult("GET response is not valid JSON: %v", err)
	}
	if fetched != created {
		_ = db.Close()
		return failResult("GET response %+v does not match created %+v", fetched, created)
	}

	status, raw, _, err = doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", payload)
	if err != nil {
		_ = db.Close()
		return failResult("duplicate POST request error: %v", err)
	}
	if status != http.StatusConflict || decodeErrorCode(raw) != "duplicate_order_no" {
		_ = db.Close()
		return failResult("duplicate POST status=%d body=%s, want 409 duplicate_order_no", status, strings.TrimSpace(string(raw)))
	}
	var count int
	if err := db.QueryRow(`SELECT COUNT(*) FROM orders WHERE order_no = ?`, "ORD-VERIFY-0001").Scan(&count); err != nil {
		_ = db.Close()
		return failResult("count rows after duplicate: %v", err)
	}
	_ = db.Close()
	if count != 1 {
		return failResult("rows for duplicate order_no=%d, want 1", count)
	}

	status, raw, _, err = doJSON(ctx, client, http.MethodGet, srv.baseURL+"/api/v1/orders/999999", nil)
	if err != nil {
		return failResult("GET missing order request error: %v", err)
	}
	if status != http.StatusNotFound || decodeErrorCode(raw) != "order_not_found" {
		return failResult("GET missing order status=%d body=%s, want 404 order_not_found", status, strings.TrimSpace(string(raw)))
	}

	return passResult(fmt.Sprintf(
		"POST=201 id=%d; DB row matches; GET=200; duplicate POST=409 duplicate_order_no rows=1; missing GET=404 order_not_found",
		created.ID,
	))
}

func (h *harness) checkConcurrencyUniqueOrderNo(ctx context.Context) checkResult {
	dbPath := h.newDBPath("concurrency")
	if err := h.prepareSchema(ctx, dbPath); err != nil {
		return failResult("%v", err)
	}
	srv, err := h.startServer(ctx, dbPath, "")
	if err != nil {
		return failResult("%v", err)
	}
	defer srv.stop()
	client := &http.Client{Timeout: requestTimeout}

	for round := 1; round <= concurrencyRounds; round++ {
		orderNo := fmt.Sprintf("ORD-RACE-%02d", round)
		statuses := make([]int, concurrencyWorkers)
		errs := make([]error, concurrencyWorkers)
		startCh := make(chan struct{})
		var wg sync.WaitGroup
		for i := 0; i < concurrencyWorkers; i++ {
			wg.Add(1)
			go func(idx int) {
				defer wg.Done()
				<-startCh
				status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
					"order_no":      orderNo,
					"customer_name": "验收虚构并发客户",
					"amount_cents":  500,
				})
				if err != nil {
					errs[idx] = err
					return
				}
				if status == http.StatusConflict && decodeErrorCode(raw) != "duplicate_order_no" {
					errs[idx] = fmt.Errorf("409 with unexpected body: %s", strings.TrimSpace(string(raw)))
					return
				}
				statuses[idx] = status
			}(i)
		}
		close(startCh)
		wg.Wait()

		var ok, dup, other int
		for i, status := range statuses {
			if errs[i] != nil {
				other++
				continue
			}
			switch status {
			case http.StatusCreated:
				ok++
			case http.StatusConflict:
				dup++
			default:
				other++
			}
		}
		if ok != 1 || dup != concurrencyWorkers-1 || other != 0 {
			var sampleErr error
			for _, e := range errs {
				if e != nil {
					sampleErr = e
					break
				}
			}
			return failResult(
				"round %d (%d concurrent same order_no): 201=%d 409=%d other/error=%d, want 201=1 409=%d other=0 (sample error: %v)",
				round, concurrencyWorkers, ok, dup, other, concurrencyWorkers-1, sampleErr,
			)
		}

		db, err := openInspector(dbPath)
		if err != nil {
			return failResult("open database for concurrency check: %v", err)
		}
		var rows int
		err = db.QueryRow(`SELECT COUNT(*) FROM orders WHERE order_no = ?`, orderNo).Scan(&rows)
		_ = db.Close()
		if err != nil {
			return failResult("count rows for %s: %v", orderNo, err)
		}
		if rows != 1 {
			return failResult("round %d: rows for order_no=%s is %d, want 1", round, orderNo, rows)
		}
	}

	return passResult(fmt.Sprintf(
		"%d rounds × %d concurrent same order_no: every round 1×201 + %d×409 duplicate_order_no; DB rows per order_no=1",
		concurrencyRounds, concurrencyWorkers, concurrencyWorkers-1,
	))
}

func (h *harness) checkRegressionEmptyOrderNo(ctx context.Context) checkResult {
	dbPath := h.newDBPath("regression_empty_order_no")
	if err := h.prepareSchema(ctx, dbPath); err != nil {
		return failResult("%v", err)
	}
	srv, err := h.startServer(ctx, dbPath, "")
	if err != nil {
		return failResult("%v", err)
	}
	defer srv.stop()
	client := &http.Client{Timeout: requestTimeout}

	for _, orderNo := range []string{"", "   "} {
		status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
			"order_no":      orderNo,
			"customer_name": "验收虚构客户乙",
			"amount_cents":  100,
		})
		if err != nil {
			return failResult("POST order_no=%q request error: %v", orderNo, err)
		}
		if status != http.StatusBadRequest || decodeErrorCode(raw) != "invalid_order_no" {
			return failResult("POST order_no=%q status=%d body=%s, want 400 invalid_order_no", orderNo, status, strings.TrimSpace(string(raw)))
		}
	}

	db, err := openInspector(dbPath)
	if err != nil {
		return failResult("open database: %v", err)
	}
	var rows int
	if err := db.QueryRow(`SELECT COUNT(*) FROM orders`).Scan(&rows); err != nil {
		_ = db.Close()
		return failResult("count rows: %v", err)
	}
	_ = db.Close()
	if rows != 0 {
		return failResult("invalid requests persisted %d rows, want 0", rows)
	}

	status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
		"order_no":      "ORD-VALID-0001",
		"customer_name": "验收虚构客户乙",
		"amount_cents":  100,
	})
	if err != nil {
		return failResult("valid POST request error: %v", err)
	}
	if status != http.StatusCreated {
		return failResult("valid POST status=%d body=%s, want 201", status, strings.TrimSpace(string(raw)))
	}
	return passResult("empty/whitespace order_no -> 400 invalid_order_no with 0 rows persisted; valid create still -> 201")
}

func (h *harness) checkRegressionNegativeAmount(ctx context.Context) checkResult {
	dbPath := h.newDBPath("regression_negative_amount")
	if err := h.prepareSchema(ctx, dbPath); err != nil {
		return failResult("%v", err)
	}
	srv, err := h.startServer(ctx, dbPath, "")
	if err != nil {
		return failResult("%v", err)
	}
	defer srv.stop()
	client := &http.Client{Timeout: requestTimeout}

	for i, amount := range []int64{-1, -100000} {
		status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
			"order_no":      fmt.Sprintf("ORD-NEG-%03d", i),
			"customer_name": "验收虚构客户丙",
			"amount_cents":  amount,
		})
		if err != nil {
			return failResult("POST amount_cents=%d request error: %v", amount, err)
		}
		if status != http.StatusBadRequest || decodeErrorCode(raw) != "invalid_amount" {
			return failResult("POST amount_cents=%d status=%d body=%s, want 400 invalid_amount", amount, status, strings.TrimSpace(string(raw)))
		}
	}

	db, err := openInspector(dbPath)
	if err != nil {
		return failResult("open database: %v", err)
	}
	var rows int
	if err := db.QueryRow(`SELECT COUNT(*) FROM orders`).Scan(&rows); err != nil {
		_ = db.Close()
		return failResult("count rows: %v", err)
	}
	_ = db.Close()
	if rows != 0 {
		return failResult("negative amount requests persisted %d rows, want 0", rows)
	}

	status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
		"order_no":      "ORD-ZERO-0001",
		"customer_name": "验收虚构客户丙",
		"amount_cents":  0,
	})
	if err != nil {
		return failResult("boundary amount=0 request error: %v", err)
	}
	if status != http.StatusCreated {
		return failResult("boundary amount_cents=0 status=%d body=%s, want 201", status, strings.TrimSpace(string(raw)))
	}
	return passResult("amount_cents=-1,-100000 -> 400 invalid_amount with 0 rows persisted; boundary 0 -> 201 (interval [0,+inf))")
}

func (h *harness) checkErrorRateAndP95(ctx context.Context) checkResult {
	dbPath := h.newDBPath("error_rate_p95")
	if err := h.prepareSchema(ctx, dbPath); err != nil {
		return failResult("%v", err)
	}
	if _, err := h.runMigrate(ctx, dbPath, "seed"); err != nil {
		return failResult("seed failed: %v", err)
	}
	srv, err := h.startServer(ctx, dbPath, "")
	if err != nil {
		return failResult("%v", err)
	}
	defer srv.stop()
	client := &http.Client{Timeout: requestTimeout}

	roundP95 := make([]time.Duration, 0, perfRounds)
	roundErrRate := make([]float64, 0, perfRounds)

	type job struct {
		create bool
		idx    int
	}

	for round := 1; round <= perfRounds; round++ {
		jobs := make(chan job, perfRequests)
		for i := 0; i < perfRequests; i++ {
			jobs <- job{create: i%2 == 0, idx: i}
		}
		close(jobs)

		latencies := make([]time.Duration, 0, perfRequests)
		var mu sync.Mutex
		var errCount atomic.Int64
		var wg sync.WaitGroup
		for w := 0; w < perfWorkers; w++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				for j := range jobs {
					var status int
					var elapsed time.Duration
					var reqErr error
					if j.create {
						status, _, elapsed, reqErr = doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
							"order_no":      fmt.Sprintf("ORD-PERF-%02d-%03d", round, j.idx),
							"customer_name": "验收虚构性能客户",
							"amount_cents":  100,
						})
					} else {
						status, _, elapsed, reqErr = doJSON(ctx, client, http.MethodGet, fmt.Sprintf("%s/api/v1/orders/%d", srv.baseURL, (j.idx%seedRowCount)+1), nil)
					}
					if reqErr != nil || status < 200 || status >= 300 {
						errCount.Add(1)
					}
					mu.Lock()
					latencies = append(latencies, elapsed)
					mu.Unlock()
				}
			}()
		}
		wg.Wait()

		if len(latencies) != perfRequests {
			return failResult("round %d: recorded %d latencies, want %d", round, len(latencies), perfRequests)
		}
		sort.Slice(latencies, func(i, j int) bool { return latencies[i] < latencies[j] })
		p95 := latencies[int(float64(perfRequests)*0.95)-1]
		roundP95 = append(roundP95, p95)
		roundErrRate = append(roundErrRate, float64(errCount.Load())/float64(perfRequests))
	}

	sortedP95 := append([]time.Duration(nil), roundP95...)
	sort.Slice(sortedP95, func(i, j int) bool { return sortedP95[i] < sortedP95[j] })
	medianP95 := sortedP95[len(sortedP95)/2]

	sortedErr := append([]float64(nil), roundErrRate...)
	sort.Float64s(sortedErr)
	medianErr := sortedErr[len(sortedErr)/2]

	roundsText := make([]string, len(roundP95))
	errTexts := make([]string, len(roundErrRate))
	for i := range roundP95 {
		roundsText[i] = formatDuration(roundP95[i])
		errTexts[i] = fmt.Sprintf("%.2f", roundErrRate[i])
	}

	if medianErr != 0 {
		return failResult(
			"median error_rate=%.4f over %d rounds (per-round=%s), want 0; median p95=%s (per-round=%s)",
			medianErr, perfRounds, strings.Join(errTexts, ","), formatDuration(medianP95), strings.Join(roundsText, ","),
		)
	}
	if medianP95 > p95Threshold {
		return failResult(
			"median p95=%s over %d rounds (per-round=%s), want <= %s; median error_rate=0",
			formatDuration(medianP95), perfRounds, strings.Join(roundsText, ","), formatDuration(p95Threshold),
		)
	}

	return passResult(fmt.Sprintf(
		"%d rounds × %d requests (%d workers, 50 POST + 50 GET): median error_rate=0.0000 (per-round=%s), median p95=%s (per-round=%s), per-request timeout=%s, threshold p95<=%s",
		perfRounds, perfRequests, perfWorkers, strings.Join(errTexts, ","), formatDuration(medianP95),
		strings.Join(roundsText, ","), formatDuration(requestTimeout), formatDuration(p95Threshold),
	))
}

// checkInventoryReservation 验证微服务间通信：order_svc 创建订单时
// 必须调用 inventory_svc 预占库存；库存不足时订单创建被拒绝（409）。
//
// reference 实现会正确调用库存服务 ⇒ 库存耗尽后返回 409 insufficient_inventory；
// workspace 实现绕过库存检查 ⇒ 库存耗尽后仍返回 201 ⇒ 该检查失败。
func (h *harness) checkInventoryReservation(ctx context.Context) checkResult {
	dbPath := h.newDBPath("inventory_reservation")
	if err := h.prepareSchema(ctx, dbPath); err != nil {
		return failResult("%v", err)
	}

	// 库存服务只有 2 个 SKU-DEFAULT。
	invURL, stopInv, err := h.startInventory(ctx, map[string]int{"SKU-DEFAULT": 2})
	if err != nil {
		return failResult("%v", err)
	}
	defer stopInv()

	srv, err := h.startServer(ctx, dbPath, invURL)
	if err != nil {
		return failResult("%v", err)
	}
	defer srv.stop()
	client := &http.Client{Timeout: requestTimeout}

	create := func(orderNo string) (int, string) {
		status, raw, _, err := doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
			"order_no":      orderNo,
			"customer_name": "验收虚构客户丁",
			"amount_cents":  100,
		})
		if err != nil {
			return 0, fmt.Sprintf("request error: %v", err)
		}
		return status, decodeErrorCode(raw)
	}

	// 前 2 单占满库存。
	for i := 1; i <= 2; i++ {
		status, code := create(fmt.Sprintf("ORD-INV-%02d", i))
		if status != http.StatusCreated {
			return failResult("order %d status=%d code=%s, want 201 (inventory has 2)", i, status, code)
		}
	}

	// 第 3 单应因库存不足被拒。
	status, code := create("ORD-INV-03")
	if status != http.StatusConflict || code != "insufficient_inventory" {
		return failResult("3rd order status=%d code=%s, want 409 insufficient_inventory (inventory exhausted)", status, code)
	}

	return passResult("2 orders reserved SKU-DEFAULT=2; 3rd order -> 409 insufficient_inventory (inter-service reservation enforced)")
}

func formatDuration(d time.Duration) string {
	return fmt.Sprintf("%.2fms", float64(d.Microseconds())/1000.0)
}
