package verify

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"time"
)

// Runtime 是运行一个候选工程所需的全部工件（已编译二进制、旧库、迁移后库、拆分后的两个服务库）。
type Runtime struct {
	Root       string
	Candidate  string
	WorkDir    string
	Fixture    *LegacyFixture
	LegacyDB   string
	MigratedDB string
	MemberDB   string
	BillingDB  string
	Bins       *Binaries
}

func relPath(root, p string) string {
	return Rel(root, p)
}

// PrepareRuntime：
//
//  1. 编译候选的 member_svc / billing_svc；
//  2. 用 verifier 可信夹具造一份带随机扰动的旧库；
//  3. 在旧库副本上执行候选的 migrate_up.sql；
//  4. 把迁移后的库拆成只含 member_profiles 的 member.db 与只含 billing_accounts 的 billing.db。
func PrepareRuntime(ctx context.Context, root, candidateDir, workDir string) (*Runtime, error) {
	if !isDir(candidateDir) {
		return nil, fmt.Errorf("候选目录不存在: %s", relPath(root, candidateDir))
	}
	bins, err := BuildCandidate(ctx, candidateDir, workDir)
	if err != nil {
		return nil, err
	}
	schema, seed := FixturePaths(root)
	legacyDB := filepath.Join(workDir, "legacy.db")
	fx, err := BuildLegacyDB(schema, seed, legacyDB, true)
	if err != nil {
		return nil, err
	}
	upPath := filepath.Join(candidateDir, "migrate_up.sql")
	if !isFile(upPath) {
		return nil, fmt.Errorf("缺少 %s/migrate_up.sql", relPath(root, candidateDir))
	}
	migratedDB := filepath.Join(workDir, "migrated.db")
	if err := copyFile(legacyDB, migratedDB); err != nil {
		return nil, err
	}
	if err := applySQLFile(migratedDB, upPath); err != nil {
		return nil, fmt.Errorf("执行 migrate_up.sql 失败: %w", err)
	}
	memberDB := filepath.Join(workDir, "member.db")
	billingDB := filepath.Join(workDir, "billing.db")
	if err := splitMigrated(migratedDB, memberDB, billingDB); err != nil {
		return nil, err
	}
	return &Runtime{
		Root:       root,
		Candidate:  candidateDir,
		WorkDir:    workDir,
		Fixture:    fx,
		LegacyDB:   legacyDB,
		MigratedDB: migratedDB,
		MemberDB:   memberDB,
		BillingDB:  billingDB,
		Bins:       bins,
	}, nil
}

// copyPair 复制一份全新的 member.db / billing.db 到独立场景目录。
func (rt *Runtime) copyPair(tag string) (memberDB, billingDB string, err error) {
	dir := filepath.Join(rt.WorkDir, tag)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return "", "", err
	}
	memberDB = filepath.Join(dir, "member.db")
	billingDB = filepath.Join(dir, "billing.db")
	if err := copyFile(rt.MemberDB, memberDB); err != nil {
		return "", "", err
	}
	if err := copyFile(rt.BillingDB, billingDB); err != nil {
		return "", "", err
	}
	return memberDB, billingDB, nil
}

// stack 是一对已启动并健康检查通过的服务进程。
type stack struct {
	Member  *Service
	Billing *Service
}

func (s *stack) stop() []string {
	var warns []string
	if s == nil {
		return warns
	}
	if s.Member != nil {
		if err := s.Member.Stop(); err != nil {
			warns = append(warns, err.Error())
		}
	}
	if s.Billing != nil {
		if err := s.Billing.Stop(); err != nil {
			warns = append(warns, err.Error())
		}
	}
	return warns
}

// startStack 启动一对服务。billingDB 为空时不启动 billing_svc，billingURL 必须显式给出；
// 否则 billingURL 留空表示用新启动的 billing_svc 地址。
func startStack(bins *Binaries, memberDB, billingDB, billingURL string) (*stack, error) {
	st := &stack{}
	if billingDB != "" {
		b, err := StartBilling(bins.BillingBin, billingDB)
		if err != nil {
			return nil, err
		}
		st.Billing = b
		if _, err := b.WaitHealthy(5 * time.Second); err != nil {
			st.stop()
			return nil, err
		}
		if billingURL == "" {
			billingURL = b.URL
		}
	}
	if billingURL == "" {
		st.stop()
		return nil, fmt.Errorf("billingURL 不能为空")
	}
	m, err := StartMember(bins.MemberBin, memberDB, billingURL)
	if err != nil {
		st.stop()
		return nil, err
	}
	st.Member = m
	if _, err := m.WaitHealthy(5 * time.Second); err != nil {
		st.stop()
		return nil, err
	}
	return st, nil
}
