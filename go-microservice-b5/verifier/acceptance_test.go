package main

import (
	"context"
	"encoding/json"
	"io"
	"io/fs"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func moduleRoot(t *testing.T) string {
	t.Helper()
	wd, err := os.Getwd()
	if err != nil {
		t.Fatalf("getwd: %v", err)
	}
	root := filepath.Dir(wd)
	if _, err := os.Stat(filepath.Join(root, "workspace")); err != nil {
		t.Fatalf("module root not found at %s: %v", root, err)
	}
	return root
}

func runVerifyScript(t *testing.T, root, target string) (string, error) {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Minute)
	defer cancel()
	cmd := exec.CommandContext(ctx, "bash", "verify.sh", target)
	cmd.Dir = filepath.Join(root, "verifier")
	out, err := cmd.CombinedOutput()
	return string(out), err
}

func TestArtifactsComplete(t *testing.T) {
	root := moduleRoot(t)

	required := []string{
		"README.md",
		"SOURCES.md",
		"LICENSE.md",
		"migrations/0001_init.up.sql",
		"migrations/0001_init.down.sql",
		"workspace/go.mod",
		"workspace/go.sum",
		"workspace/cmd/server/main.go",
		"workspace/cmd/migrate/main.go",
		"workspace/cmd/inventory/main.go",
		"workspace/internal/inventory/store.go",
		"workspace/internal/inventory/handler.go",
		"workspace/internal/inventoryclient/client.go",
		"workspace/internal/store/order_repo.go",
		"workspace/internal/mock/mock_store.go",
		"workspace/internal/testdata/seed_orders.json",
		"workspace/migrations/0001_init.up.sql",
		"workspace/migrations/0001_init.down.sql",
		"workspace/migrations/seed.sql",
		"reference/go.mod",
		"reference/go.sum",
		"reference/cmd/server/main.go",
		"reference/cmd/migrate/main.go",
		"reference/cmd/inventory/main.go",
		"reference/internal/inventory/store.go",
		"reference/internal/inventory/handler.go",
		"reference/internal/inventoryclient/client.go",
		"reference/internal/store/order_repo.go",
		"reference/internal/httpapi/handler.go",
		"reference/internal/httpapi/handler_test.go",
		"reference/internal/store/order_repo_test.go",
		"reference/internal/mock/mock_store.go",
		"reference/internal/testdata/seed_orders.json",
		"reference/migrations/0001_init.up.sql",
		"reference/migrations/0001_init.down.sql",
		"reference/migrations/seed.sql",
		"verifier/verify.sh",
		"verifier/main.go",
		"verifier/verify.go",
	}
	for _, rel := range required {
		if _, err := os.Stat(filepath.Join(root, rel)); err != nil {
			t.Errorf("required artifact missing: %s (%v)", rel, err)
		}
	}

	readme, err := os.ReadFile(filepath.Join(root, "README.md"))
	if err != nil {
		t.Fatalf("read README.md: %v", err)
	}
	for _, token := range []string{
		"POST /api/v1/orders",
		"GET /api/v1/orders/{id}",
		"internal/store/order_repo.go",
		"0001_init.up.sql",
		"初始 workspace",
		"参考解",
		"verifier",
		"inventory_svc",
		"INVENTORY_BASE_URL",
	} {
		if !strings.Contains(string(readme), token) {
			t.Errorf("README.md does not mention %q", token)
		}
	}

	for _, dir := range []string{"workspace", "reference"} {
		mod, err := os.ReadFile(filepath.Join(root, dir, "go.mod"))
		if err != nil {
			t.Fatalf("read %s/go.mod: %v", dir, err)
		}
		modText := string(mod)
		if !strings.Contains(modText, "go 1.22") {
			t.Errorf("%s/go.mod does not pin go 1.22", dir)
		}
		if !strings.Contains(modText, "modernc.org/sqlite v1.29.10") {
			t.Errorf("%s/go.mod does not pin modernc.org/sqlite v1.29.10", dir)
		}
	}

	info, err := os.Stat(filepath.Join(root, "verifier", "verify.sh"))
	if err != nil {
		t.Fatalf("stat verify.sh: %v", err)
	}
	if info.Mode()&0o111 == 0 {
		t.Errorf("verifier/verify.sh is not executable (mode %v)", info.Mode())
	}

	orderDoc := filepath.Join(filepath.Dir(root), "docs", "orders", "18732.md")
	if _, err := os.Stat(orderDoc); err != nil {
		t.Errorf("order delivery doc missing: %s (%v)", orderDoc, err)
	}
}

func TestEnvironmentStartsIndependently(t *testing.T) {
	root := moduleRoot(t)
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()

	// 初始 workspace 也必须能独立编译并启动（功能不完整但服务可起）。
	wsWork := t.TempDir()
	wsHarness, err := buildTarget(ctx, filepath.Join(root, "workspace"), wsWork)
	if err != nil {
		t.Fatalf("build workspace: %v", err)
	}
	wsDB := filepath.Join(wsWork, "workspace.db")
	if _, err := wsHarness.runMigrate(ctx, wsDB, "up"); err != nil {
		t.Fatalf("workspace migrate up: %v", err)
	}
	wsSrv, err := wsHarness.startServer(ctx, wsDB, "")
	if err != nil {
		t.Fatalf("workspace server start: %v", err)
	}
	status, _, _, err := doJSON(ctx, &http.Client{Timeout: requestTimeout}, http.MethodGet, wsSrv.baseURL+"/healthz", nil)
	wsSrv.stop()
	if err != nil || status != http.StatusOK {
		t.Fatalf("workspace /healthz: status=%d err=%v", status, err)
	}

	// 参考解连续 3 次在全新库 + 新端口上启动，结果一致。
	refWork := t.TempDir()
	refHarness, err := buildTarget(ctx, filepath.Join(root, "reference"), refWork)
	if err != nil {
		t.Fatalf("build reference: %v", err)
	}
	client := &http.Client{Timeout: requestTimeout}

	var first orderResponse
	for run := 1; run <= 3; run++ {
		dbPath := filepath.Join(refWork, "run"+string(rune('0'+run))+".db")
		if _, err := refHarness.runMigrate(ctx, dbPath, "up"); err != nil {
			t.Fatalf("run %d migrate up: %v", run, err)
		}
		if _, err := refHarness.runMigrate(ctx, dbPath, "seed"); err != nil {
			t.Fatalf("run %d migrate seed: %v", run, err)
		}
		srv, err := refHarness.startServer(ctx, dbPath, "")
		if err != nil {
			t.Fatalf("run %d start server: %v", run, err)
		}

		status, raw, _, err := doJSON(ctx, client, http.MethodGet, srv.baseURL+"/api/v1/orders/1", nil)
		if err != nil || status != http.StatusOK {
			srv.stop()
			t.Fatalf("run %d GET seeded order: status=%d err=%v body=%s", run, status, err, raw)
		}
		var seeded orderResponse
		if err := json.Unmarshal(raw, &seeded); err != nil {
			srv.stop()
			t.Fatalf("run %d decode seeded order: %v", run, err)
		}
		if seeded.ID != 1 || seeded.OrderNo != "ORD-SEED-0001" || seeded.CustomerName != "虚构客户甲" {
			srv.stop()
			t.Fatalf("run %d unexpected seeded order: %+v", run, seeded)
		}

		status, raw, _, err = doJSON(ctx, client, http.MethodPost, srv.baseURL+"/api/v1/orders", map[string]any{
			"order_no":      "ORD-ENV-0001",
			"customer_name": "验收虚构客户",
			"amount_cents":  1234,
			"currency":      "CNY",
		})
		srv.stop()
		if err != nil || status != http.StatusCreated {
			t.Fatalf("run %d POST: status=%d err=%v body=%s", run, status, err, raw)
		}
		var created orderResponse
		if err := json.Unmarshal(raw, &created); err != nil {
			t.Fatalf("run %d decode created: %v", run, err)
		}
		if created.ID != 6 || created.OrderNo != "ORD-ENV-0001" || created.CustomerName != "验收虚构客户" ||
			created.AmountCents != 1234 || created.Currency != "CNY" || created.Status != "pending" {
			t.Fatalf("run %d unexpected created order: %+v", run, created)
		}
		// created_at 是实时时间戳，3 次运行必然不同；只比较除时间戳外的字段。
		created.CreatedAt = ""
		if run == 1 {
			first = created
		} else if created != first {
			t.Fatalf("run %d created order differs from run 1: %+v vs %+v", run, created, first)
		}
	}
}

func TestVerifierReferencePassesAllChecks(t *testing.T) {
	root := moduleRoot(t)
	out, err := runVerifyScript(t, root, "reference")
	if err != nil {
		t.Fatalf("verify.sh reference failed: %v\n%s", err, out)
	}
	if !strings.Contains(out, "8 passed, 0 failed") {
		t.Fatalf("verify.sh reference output missing '8 passed, 0 failed'\n%s", out)
	}
	for _, name := range checkNames {
		if !strings.Contains(out, "PASS "+name+" ") {
			t.Errorf("verify.sh reference output missing PASS %s\n%s", name, out)
		}
	}
	if !strings.Contains(out, "median error_rate=0.0000") || !strings.Contains(out, "p95=") {
		t.Errorf("verify.sh reference output missing perf metrics\n%s", out)
	}
	if strings.Contains(out, "FAIL ") {
		t.Errorf("verify.sh reference output contains FAIL\n%s", out)
	}
}

func TestVerifierRejectsIncompleteWorkspace(t *testing.T) {
	root := moduleRoot(t)
	out, err := runVerifyScript(t, root, "workspace")
	if err == nil {
		t.Fatalf("verify.sh workspace unexpectedly passed\n%s", out)
	}
	if !strings.Contains(out, "0 passed, 8 failed") {
		t.Fatalf("verify.sh workspace output missing '0 passed, 8 failed'\n%s", out)
	}
	for _, name := range checkNames {
		if !strings.Contains(out, "FAIL "+name+" ") {
			t.Errorf("verify.sh workspace output missing FAIL %s\n%s", name, out)
		}
	}
	if !strings.Contains(out, "UNIQUE constraint") {
		t.Errorf("workspace failure should report missing UNIQUE constraint\n%s", out)
	}
	if !strings.Contains(out, "left user tables behind") {
		t.Errorf("workspace failure should report no-op down migration\n%s", out)
	}
}

const alternativeOrderRepo = `package store

import (
	"context"
	"time"
)

// Alternative correct implementation: a single atomic INSERT relying on the
// database UNIQUE constraint instead of an explicit SELECT-then-INSERT transaction.
func (r *OrderRepo) CreateOrder(ctx context.Context, in CreateOrderInput) (Order, error) {
	in = in.Normalize()
	if err := in.Validate(); err != nil {
		return Order{}, err
	}
	now := time.Now().UTC().Format(time.RFC3339)
	res, err := r.db.ExecContext(
		ctx,
		"INSERT INTO orders (order_no, customer_name, amount_cents, currency, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
		in.OrderNo, in.CustomerName, in.AmountCents, in.Currency, StatusPending, now,
	)
	if err != nil {
		if IsUniqueViolation(err) {
			return Order{}, ErrDuplicateOrderNo
		}
		return Order{}, err
	}
	id, err := res.LastInsertId()
	if err != nil {
		return Order{}, err
	}
	return Order{
		ID:           id,
		OrderNo:      in.OrderNo,
		CustomerName: in.CustomerName,
		AmountCents:  in.AmountCents,
		Currency:     in.Currency,
		Status:       StatusPending,
		CreatedAt:    now,
	}, nil
}
`

func copyTree(t *testing.T, src, dst string) {
	t.Helper()
	err := filepath.WalkDir(src, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		rel, err := filepath.Rel(src, path)
		if err != nil {
			return err
		}
		target := filepath.Join(dst, rel)
		if d.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		info, err := d.Info()
		if err != nil {
			return err
		}
		in, err := os.Open(path)
		if err != nil {
			return err
		}
		defer in.Close()
		out, err := os.OpenFile(target, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, info.Mode())
		if err != nil {
			return err
		}
		defer out.Close()
		_, err = io.Copy(out, in)
		return err
	})
	if err != nil {
		t.Fatalf("copy %s -> %s: %v", src, dst, err)
	}
}

func TestAlternativeCorrectImplementationPasses(t *testing.T) {
	root := moduleRoot(t)
	altDir := filepath.Join(t.TempDir(), "alt-reference")
	copyTree(t, filepath.Join(root, "reference"), altDir)

	repoFile := filepath.Join(altDir, "internal", "store", "order_repo.go")
	if err := os.WriteFile(repoFile, []byte(alternativeOrderRepo), 0o644); err != nil {
		t.Fatalf("write alternative implementation: %v", err)
	}

	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Minute)
	defer cancel()

	// 参考解自带的 go test 也应接受另一种正确实现。
	testCmd := exec.CommandContext(ctx, "go", "test", "./...")
	testCmd.Dir = altDir
	testOut, err := testCmd.CombinedOutput()
	if err != nil {
		t.Fatalf("go test on alternative implementation failed: %v\n%s", err, testOut)
	}

	out, err := runVerifyScript(t, root, altDir)
	if err != nil {
		t.Fatalf("verify.sh on alternative implementation failed: %v\n%s", err, out)
	}
	if !strings.Contains(out, "8 passed, 0 failed") {
		t.Fatalf("alternative implementation not accepted: missing '8 passed, 0 failed'\n%s", out)
	}
}

func TestSourcesAndLicenseComplete(t *testing.T) {
	root := moduleRoot(t)

	sources, err := os.ReadFile(filepath.Join(root, "SOURCES.md"))
	if err != nil {
		t.Fatalf("read SOURCES.md: %v", err)
	}
	license, err := os.ReadFile(filepath.Join(root, "LICENSE.md"))
	if err != nil {
		t.Fatalf("read LICENSE.md: %v", err)
	}
	sourcesText := string(sources)
	licenseText := string(license)

	if !strings.Contains(sourcesText, "Go 标准库") || !strings.Contains(sourcesText, "MIT") {
		t.Errorf("SOURCES.md must state Go standard library and MIT license origin")
	}
	for _, phrase := range []string{"MIT License", "AI training", "modify", "fictional"} {
		if !strings.Contains(licenseText, phrase) {
			t.Errorf("LICENSE.md missing phrase %q", phrase)
		}
	}

	err = filepath.WalkDir(root, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if d.IsDir() {
			return nil
		}
		rel, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		rel = filepath.ToSlash(rel)
		if !strings.Contains(sourcesText, rel) {
			t.Errorf("SOURCES.md does not list source file: %s", rel)
		}
		return nil
	})
	if err != nil {
		t.Fatalf("walk module root: %v", err)
	}

	for _, rel := range []string{"migrations/seed.sql", "reference/migrations/seed.sql", "reference/internal/testdata/seed_orders.json"} {
		raw, err := os.ReadFile(filepath.Join(root, rel))
		if err != nil {
			t.Fatalf("read %s: %v", rel, err)
		}
		if !strings.Contains(string(raw), "虚构") {
			t.Errorf("%s does not contain fictional-data markers", rel)
		}
	}
}
