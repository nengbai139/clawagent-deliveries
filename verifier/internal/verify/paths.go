package verify

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
)

// RepoRoot 从当前工作目录向上找到交付仓库根目录（含 workspace/、reference/、verifier/）。
func RepoRoot() (string, error) {
	dir, err := os.Getwd()
	if err != nil {
		return "", err
	}
	for {
		if isFile(filepath.Join(dir, "workspace", "README.md")) &&
			isFile(filepath.Join(dir, "reference", "migrate_up.sql")) &&
			isFile(filepath.Join(dir, "verifier", "checks_test.go")) {
			return dir, nil
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			return "", errors.New("repo root not found (expected workspace/, reference/, verifier/ in an ancestor)")
		}
		dir = parent
	}
}

func isFile(path string) bool {
	st, err := os.Stat(path)
	return err == nil && !st.IsDir()
}

func isDir(path string) bool {
	st, err := os.Stat(path)
	return err == nil && st.IsDir()
}

// FixturePaths 返回 verifier 自己维护的可信旧库夹具路径（不读取候选目录里的夹具，
// 防止候选改夹具来规避测试）。
func FixturePaths(root string) (schema, seed string) {
	return filepath.Join(root, "verifier", "fixtures", "legacy_schema.sql"),
		filepath.Join(root, "verifier", "fixtures", "legacy_seed.sql")
}

// Rel 把仓库内绝对路径转成相对路径，输出里不出现构建机绝对路径。
func Rel(root, path string) string {
	r, err := filepath.Rel(root, path)
	if err != nil {
		return path
	}
	if strings.HasPrefix(r, "..") {
		return path
	}
	return filepath.ToSlash(r)
}
