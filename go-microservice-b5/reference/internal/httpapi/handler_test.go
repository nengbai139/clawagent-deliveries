package httpapi

import (
	"bytes"
	"database/sql"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"sort"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"example.com/ordersvc/internal/store"
	"example.com/ordersvc/migrations"
)

type testEnv struct {
	server *httptest.Server
	db     *sql.DB
}

func newTestEnv(t *testing.T, seed bool) *testEnv {
	t.Helper()
	dbPath := filepath.Join(t.TempDir(), "orders.db")
	db, err := store.Open(dbPath, 5000, 8)
	if err != nil {
		t.Fatalf("open sqlite: %v", err)
	}
	t.Cleanup(func() { _ = db.Close() })

	up, err := migrations.FS.ReadFile("0001_init.up.sql")
	if err != nil {
		t.Fatalf("read up migration: %v", err)
	}
	if _, err := db.Exec(string(up)); err != nil {
		t.Fatalf("apply up migration: %v", err)
	}
	if seed {
		seedSQL, err := migrations.FS.ReadFile("seed.sql")
		if err != nil {
			t.Fatalf("read seed.sql: %v", err)
		}
		if _, err := db.Exec(string(seedSQL)); err != nil {
			t.Fatalf("apply seed.sql: %v", err)
		}
	}

	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	srv := httptest.NewServer(NewRouter(store.NewOrderRepo(db), logger))
	t.Cleanup(srv.Close)
	return &testEnv{server: srv, db: db}
}

func (e *testEnv) doJSON(t *testing.T, method, path string, body any) (int, []byte) {
	t.Helper()
	var rdr io.Reader
	if body != nil {
		raw, err := json.Marshal(body)
		if err != nil {
			t.Fatalf("marshal body: %v", err)
		}
		rdr = bytes.NewReader(raw)
	}
	req, err := http.NewRequest(method, e.server.URL+path, rdr)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	client := &http.Client{Timeout: 2 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("%s %s: %v", method, path, err)
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("read response: %v", err)
	}
	return resp.StatusCode, raw
}

func decodeOrder(t *testing.T, raw []byte) store.Order {
	t.Helper()
	var o store.Order
	if err := json.Unmarshal(raw, &o); err != nil {
		t.Fatalf("unmarshal order %s: %v", raw, err)
	}
	return o
}

func TestPostCreateAndGetOrder(t *testing.T) {
	env := newTestEnv(t, false)
	body := map[string]any{
		"order_no":      "ORD-HTTP-0001",
		"customer_name": "虚构客户甲",
		"amount_cents":  2599,
		"currency":      "CNY",
	}
	status, raw := env.doJSON(t, http.MethodPost, "/api/v1/orders", body)
	if status != http.StatusCreated {
		t.Fatalf("POST status = %d body = %s, want 201", status, raw)
	}
	created := decodeOrder(t, raw)
	if created.ID <= 0 || created.OrderNo != "ORD-HTTP-0001" || created.AmountCents != 2599 ||
		created.Currency != "CNY" || created.Status != store.StatusPending {
		t.Fatalf("unexpected created order: %+v", created)
	}
	if _, err := time.Parse(time.RFC3339, created.CreatedAt); err != nil {
		t.Fatalf("created_at %q is not RFC3339: %v", created.CreatedAt, err)
	}

	status, raw = env.doJSON(t, http.MethodGet, fmt.Sprintf("/api/v1/orders/%d", created.ID), nil)
	if status != http.StatusOK {
		t.Fatalf("GET status = %d body = %s, want 200", status, raw)
	}
	got := decodeOrder(t, raw)
	if got != created {
		t.Fatalf("GET order = %+v, want %+v", got, created)
	}

	status, raw = env.doJSON(t, http.MethodGet, "/api/v1/orders/999999", nil)
	if status != http.StatusNotFound {
		t.Fatalf("GET missing status = %d body = %s, want 404", status, raw)
	}
}

func TestCreateOrderDuplicateReturnsConflict(t *testing.T) {
	env := newTestEnv(t, false)
	body := map[string]any{
		"order_no":      "ORD-HTTP-DUP-0001",
		"customer_name": "虚构客户乙",
		"amount_cents":  100,
	}
	status, raw := env.doJSON(t, http.MethodPost, "/api/v1/orders", body)
	if status != http.StatusCreated {
		t.Fatalf("first POST status = %d body = %s, want 201", status, raw)
	}

	status, raw = env.doJSON(t, http.MethodPost, "/api/v1/orders", body)
	if status != http.StatusConflict {
		t.Fatalf("duplicate POST status = %d body = %s, want 409", status, raw)
	}
	var errBody errorBody
	if err := json.Unmarshal(raw, &errBody); err != nil {
		t.Fatalf("unmarshal error body: %v", err)
	}
	if errBody.Code != "duplicate_order_no" {
		t.Fatalf("error code = %q, want duplicate_order_no", errBody.Code)
	}

	var count int
	if err := env.db.QueryRow(`SELECT COUNT(*) FROM orders WHERE order_no = ?`, "ORD-HTTP-DUP-0001").Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 1 {
		t.Fatalf("rows for order_no = %d, want 1", count)
	}
}

func TestCreateOrderConcurrentUniqueOrderNo(t *testing.T) {
	env := newTestEnv(t, false)
	const workers = 20
	const orderNo = "ORD-HTTP-RACE-0001"

	var okCount, dupCount, otherCount atomic.Int64
	var wg sync.WaitGroup
	start := make(chan struct{})
	client := &http.Client{Timeout: 2 * time.Second}

	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			payload, _ := json.Marshal(map[string]any{
				"order_no":      orderNo,
				"customer_name": "虚构客户丙",
				"amount_cents":  500,
			})
			resp, err := client.Post(env.server.URL+"/api/v1/orders", "application/json", bytes.NewReader(payload))
			if err != nil {
				otherCount.Add(1)
				t.Errorf("request error: %v", err)
				return
			}
			defer resp.Body.Close()
			_, _ = io.Copy(io.Discard, resp.Body)
			switch resp.StatusCode {
			case http.StatusCreated:
				okCount.Add(1)
			case http.StatusConflict:
				dupCount.Add(1)
			default:
				otherCount.Add(1)
				t.Errorf("unexpected status %d", resp.StatusCode)
			}
		}()
	}
	close(start)
	wg.Wait()

	if okCount.Load() != 1 || dupCount.Load() != workers-1 || otherCount.Load() != 0 {
		t.Fatalf("ok=%d dup=%d other=%d, want ok=1 dup=%d other=0", okCount.Load(), dupCount.Load(), otherCount.Load(), workers-1)
	}

	var count int
	if err := env.db.QueryRow(`SELECT COUNT(*) FROM orders WHERE order_no = ?`, orderNo).Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 1 {
		t.Fatalf("rows for order_no = %d, want 1", count)
	}
}

func TestRegressionEmptyOrderNoRejected(t *testing.T) {
	env := newTestEnv(t, false)
	for _, orderNo := range []string{"", "   "} {
		body := map[string]any{
			"order_no":      orderNo,
			"customer_name": "虚构客户丁",
			"amount_cents":  100,
		}
		status, raw := env.doJSON(t, http.MethodPost, "/api/v1/orders", body)
		if status != http.StatusBadRequest {
			t.Fatalf("order_no=%q status = %d body = %s, want 400", orderNo, status, raw)
		}
		var errBody errorBody
		if err := json.Unmarshal(raw, &errBody); err != nil {
			t.Fatalf("unmarshal error body: %v", err)
		}
		if errBody.Code != "invalid_order_no" {
			t.Fatalf("order_no=%q code = %q, want invalid_order_no", orderNo, errBody.Code)
		}
	}
	var count int
	if err := env.db.QueryRow(`SELECT COUNT(*) FROM orders`).Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 0 {
		t.Fatalf("rows = %d, want 0", count)
	}
}

func TestRegressionNegativeAmountRejected(t *testing.T) {
	env := newTestEnv(t, false)
	for _, amount := range []int64{-1, -100000} {
		body := map[string]any{
			"order_no":      fmt.Sprintf("ORD-HTTP-NEG-%d", -amount),
			"customer_name": "虚构客户戊",
			"amount_cents":  amount,
		}
		status, raw := env.doJSON(t, http.MethodPost, "/api/v1/orders", body)
		if status != http.StatusBadRequest {
			t.Fatalf("amount=%d status = %d body = %s, want 400", amount, status, raw)
		}
		var errBody errorBody
		if err := json.Unmarshal(raw, &errBody); err != nil {
			t.Fatalf("unmarshal error body: %v", err)
		}
		if errBody.Code != "invalid_amount" {
			t.Fatalf("amount=%d code = %q, want invalid_amount", amount, errBody.Code)
		}
	}
	var count int
	if err := env.db.QueryRow(`SELECT COUNT(*) FROM orders`).Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 0 {
		t.Fatalf("rows = %d, want 0", count)
	}

	// 左闭右开边界：[0, +∞) 允许 0。
	status, raw := env.doJSON(t, http.MethodPost, "/api/v1/orders", map[string]any{
		"order_no":      "ORD-HTTP-ZERO-0001",
		"customer_name": "虚构客户戊",
		"amount_cents":  0,
	})
	if status != http.StatusCreated {
		t.Fatalf("amount=0 status = %d body = %s, want 201", status, raw)
	}
}

func TestErrorRateAndP95(t *testing.T) {
	env := newTestEnv(t, true)
	const total = 100
	const workers = 10

	type job struct {
		create bool
		idx    int
	}
	jobs := make(chan job, total)
	for i := 0; i < total; i++ {
		jobs <- job{create: i%2 == 0, idx: i}
	}
	close(jobs)

	latencies := make([]time.Duration, 0, total)
	var mu sync.Mutex
	var errCount atomic.Int64
	var wg sync.WaitGroup
	client := &http.Client{Timeout: 2 * time.Second}

	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := range jobs {
				var req *http.Request
				if j.create {
					payload, _ := json.Marshal(map[string]any{
						"order_no":      fmt.Sprintf("ORD-HTTP-PERF-%03d", j.idx),
						"customer_name": "虚构客户甲",
						"amount_cents":  100,
					})
					req, _ = http.NewRequest(http.MethodPost, env.server.URL+"/api/v1/orders", bytes.NewReader(payload))
					req.Header.Set("Content-Type", "application/json")
				} else {
					req, _ = http.NewRequest(http.MethodGet, env.server.URL+"/api/v1/orders/1", nil)
				}
				start := time.Now()
				resp, err := client.Do(req)
				elapsed := time.Since(start)
				if err != nil {
					errCount.Add(1)
					continue
				}
				_, _ = io.Copy(io.Discard, resp.Body)
				_ = resp.Body.Close()
				if resp.StatusCode < 200 || resp.StatusCode >= 300 {
					errCount.Add(1)
				}
				mu.Lock()
				latencies = append(latencies, elapsed)
				mu.Unlock()
			}
		}()
	}
	wg.Wait()

	if int(errCount.Load()) != 0 {
		t.Fatalf("error count = %d, want 0", errCount.Load())
	}
	if len(latencies) != total {
		t.Fatalf("latencies = %d, want %d", len(latencies), total)
	}
	sort.Slice(latencies, func(i, j int) bool { return latencies[i] < latencies[j] })
	p95 := latencies[int(float64(total)*0.95)-1]
	if p95 > time.Second {
		t.Fatalf("p95 = %v, want <= 1s", p95)
	}
}
