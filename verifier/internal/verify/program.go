package verify

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"time"
)

// ApplySQLFile 导出给验收测试：在 dbPath 上执行 sqlPath。
func ApplySQLFile(dbPath, sqlPath string) error { return applySQLFile(dbPath, sqlPath) }

// RunGoTest 导出给验收测试：在 moduleDir 里跑 go test -count=1 ./...。
func RunGoTest(ctx context.Context, moduleDir string) error { return runGoTest(ctx, moduleDir) }

// RunGoBuild 导出给验收测试：在 moduleDir 里跑 go build ./...（产物写到临时目录，不在源码目录留二进制）。
func RunGoBuild(ctx context.Context, moduleDir string) error {
	outDir, err := os.MkdirTemp("", "verify-build-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(outDir)
	cmd := exec.CommandContext(ctx, "go", "build", "-o", outDir+string(os.PathSeparator), "./...")
	cmd.Dir = moduleDir
	raw, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("go build ./... (dir=%s) 失败: %v: %s", filepath.Base(moduleDir), err, tail(string(raw), 600))
	}
	return nil
}

// StartWorkspaceMonolith 编译并启动初始 workspace 的单体服务（MEMBERSHIP_DB=dbPath，
// 空库时由服务自己用内嵌 schema+seed 初始化），返回已通过 /healthz 的进程。
func StartWorkspaceMonolith(ctx context.Context, workspaceDir, workDir, dbPath string) (*Service, error) {
	bin := filepath.Join(workDir, "membership_svc")
	if err := goBuild(ctx, workspaceDir, "./cmd/server", bin); err != nil {
		return nil, err
	}
	svc, err := startService(bin, "membership_svc", "MEMBERSHIP_ADDR", map[string]string{
		"MEMBERSHIP_DB": dbPath,
	})
	if err != nil {
		return nil, err
	}
	if _, err := svc.WaitHealthy(5 * time.Second); err != nil {
		_ = svc.Stop()
		return nil, err
	}
	return svc, nil
}
