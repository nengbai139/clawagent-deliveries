package verify

import (
	"context"
	"fmt"
	"os/exec"
	"path/filepath"
	"strings"
)

func runGoTest(ctx context.Context, moduleDir string) error {
	cmd := exec.CommandContext(ctx, "go", "test", "-count=1", "./...")
	cmd.Dir = moduleDir
	raw, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("go test ./... (dir=%s) 失败: %v: %s", filepath.Base(moduleDir), err, tail(string(raw), 600))
	}
	return nil
}

// CheckReferencePasses 是「参考解必须全通过」的回归断言：
//   - reference/（cmd/migrate）、reference/member_svc、reference/billing_svc 三个模块的 go test ./... 全通过；
//   - 用候选评分器（CHECK 1/2/3/4/7/8）对 reference/ 打分，6/6 全 PASS。
func CheckReferencePasses(ctx context.Context, root, referenceDir string) Result {
	const name = "CHECK 6 reference_passes"
	if !isDir(referenceDir) {
		return fail(name, "reference 目录不存在: %s", relPath(root, referenceDir))
	}
	modules := []string{
		referenceDir,
		filepath.Join(referenceDir, "member_svc"),
		filepath.Join(referenceDir, "billing_svc"),
	}
	for _, m := range modules {
		if err := runGoTest(ctx, m); err != nil {
			return fail(name, "%v", err)
		}
	}

	results := GradeCandidate(ctx, root, referenceDir)
	var failed []string
	var passed []string
	for _, r := range results {
		if r.Pass {
			passed = append(passed, strings.SplitN(r.Name, " ", 3)[1])
		} else {
			failed = append(failed, fmt.Sprintf("%s: %s", r.Name, r.Detail))
		}
	}
	if len(failed) > 0 {
		return fail(name, "参考解未通过候选评分器: %s", strings.Join(failed, " | "))
	}
	return pass(name, "go test ./... 3/3 模块通过（reference、member_svc、billing_svc）；候选评分器 6/6 PASS（CHECK %s）", strings.Join(passed, ","))
}
