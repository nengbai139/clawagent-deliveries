package verify

import (
	"fmt"
	"strings"
)

// Result 是一条 verifier 检查的结果。
type Result struct {
	Name   string
	Pass   bool
	Detail string
}

func (r Result) String() string {
	state := "PASS"
	if !r.Pass {
		state = "FAIL"
	}
	return fmt.Sprintf("%s: %s — %s", r.Name, state, r.Detail)
}

// Detailf 把多条断言信息拼成一行（分号分隔），便于打印。
func Detailf(format string, args ...any) string {
	return strings.TrimSpace(fmt.Sprintf(format, args...))
}

func pass(name, format string, args ...any) Result {
	return Result{Name: name, Pass: true, Detail: Detailf(format, args...)}
}

func fail(name, format string, args ...any) Result {
	return Result{Name: name, Pass: false, Detail: Detailf(format, args...)}
}
