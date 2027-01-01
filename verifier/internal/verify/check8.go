package verify

import (
	"context"
	"fmt"
	"net/http"
	"os"
	"sync"
	"sync/atomic"
	"time"
)

const startupCycles = 3
const loadRequests = 100
const loadWorkers = 4

type requestOp struct {
	base    string // "member" | "billing"
	method  string
	path    string
	payload map[string]string
}

func buildLoadOps() []requestOp {
	ops := make([]requestOp, 0, loadRequests)
	for i := 0; i < loadRequests; i++ {
		id := 1 + (i % 12)
		switch i % 5 {
		case 0, 1:
			ops = append(ops, requestOp{base: "member", method: http.MethodGet, path: "/api/v1/members"})
		case 2:
			ops = append(ops, requestOp{base: "member", method: http.MethodGet, path: fmt.Sprintf("/api/v1/members/%d", id)})
		case 3:
			ops = append(ops, requestOp{base: "billing", method: http.MethodGet, path: fmt.Sprintf("/api/v1/billing/accounts/%d", id)})
		case 4:
			payload := map[string]string{"status": "suspended", "billing_status": "delinquent"}
			if (i/5)%2 == 1 {
				payload = map[string]string{"status": "active", "billing_status": "current"}
			}
			ops = append(ops, requestOp{base: "member", method: http.MethodPut, path: fmt.Sprintf("/api/v1/members/%d/status", id), payload: payload})
		}
	}
	return ops
}

// CheckServiceStability 检查服务启动稳定性与请求错误率：
//   - 连续 3 轮「全新库 + 全新端口」启动 billing_svc + member_svc，每轮都必须在 5 秒内 /healthz=200，并干净退出；
//   - 随后 4 并发 × 100 个混合请求（列表/单条/账单/PUT 状态），首轮 5xx 响应占比 ≤ 5%，
//     5xx 最多重试 3 次后不允许仍有失败（非 2xx）。
func CheckServiceStability(ctx context.Context, root, candidateDir string) Result {
	const name = "CHECK 8 service_stability"
	work, err := os.MkdirTemp("", "verify-c8-*")
	if err != nil {
		return fail(name, "mktemp: %v", err)
	}
	defer os.RemoveAll(work)
	rt, err := PrepareRuntime(ctx, root, candidateDir, work)
	if err != nil {
		return fail(name, "%v", err)
	}

	var startups []time.Duration
	for cycle := 1; cycle <= startupCycles; cycle++ {
		mdb, bdb, err := rt.copyPair(fmt.Sprintf("stability-%d", cycle))
		if err != nil {
			return fail(name, "第 %d 轮准备库失败: %v", cycle, err)
		}
		start := time.Now()
		st, err := startStack(rt.Bins, mdb, bdb, "")
		elapsed := time.Since(start)
		if err != nil {
			return fail(name, "第 %d/%d 轮启动失败: %v", cycle, startupCycles, err)
		}
		if elapsed > 5*time.Second {
			st.stop()
			return fail(name, "第 %d/%d 轮启动耗时 %s > 5s", cycle, startupCycles, elapsed)
		}
		startups = append(startups, elapsed)
		if warns := st.stop(); len(warns) > 0 {
			return fail(name, "第 %d/%d 轮停止异常: %v", cycle, startupCycles, warns)
		}
	}

	// 负载：4 并发 × 100 个混合请求。
	mdb, bdb, err := rt.copyPair("stability-load")
	if err != nil {
		return fail(name, "准备负载测试库失败: %v", err)
	}
	st, err := startStack(rt.Bins, mdb, bdb, "")
	if err != nil {
		return fail(name, "启动负载测试服务失败: %v", err)
	}
	defer st.stop()

	ops := buildLoadOps()
	jobs := make(chan int, len(ops))
	for i := range ops {
		jobs <- i
	}
	close(jobs)

	var first5xx atomic.Int64
	var finalFailures atomic.Int64
	var mu sync.Mutex
	var samples []string
	recordFailure := func(format string, args ...any) {
		finalFailures.Add(1)
		mu.Lock()
		if len(samples) < 5 {
			samples = append(samples, fmt.Sprintf(format, args...))
		}
		mu.Unlock()
	}
	var wg sync.WaitGroup
	for w := 0; w < loadWorkers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for idx := range jobs {
				op := ops[idx]
				baseURL := st.Member.URL
				if op.base == "billing" {
					baseURL = st.Billing.URL
				}
				firstAttempt := true
				retries := 0
				for {
					res, err := HTTPDo(ctx, op.method, baseURL+op.path, op.payload)
					if err != nil {
						if firstAttempt {
							firstAttempt = false
						}
						if retries >= 3 {
							recordFailure("%s %s: %v", op.method, op.path, err)
							break
						}
						retries++
						time.Sleep(10 * time.Millisecond)
						continue
					}
					if firstAttempt && res.Status >= 500 {
						first5xx.Add(1)
					}
					firstAttempt = false
					if res.Status >= 200 && res.Status < 300 {
						break
					}
					if res.Status >= 500 && retries < 3 {
						retries++
						time.Sleep(10 * time.Millisecond)
						continue
					}
					recordFailure("%s %s -> HTTP %d body=%s", op.method, op.path, res.Status, tail(string(res.Body), 100))
					break
				}
			}
		}()
	}
	wg.Wait()

	f5 := first5xx.Load()
	ff := finalFailures.Load()
	ratioPct := float64(f5) * 100 / float64(loadRequests)
	ms := func(d time.Duration) string { return fmt.Sprintf("%.1fms", float64(d.Microseconds())/1000) }
	startupStr := ""
	for i, d := range startups {
		if i > 0 {
			startupStr += ","
		}
		startupStr += ms(d)
	}
	detail := fmt.Sprintf("startup_cycles=%d/%d ok startup_ms=[%s] limit=5000ms; requests=%d workers=%d first_attempt_5xx=%d ratio=%.1f%% retry_final_failures=%d",
		len(startups), startupCycles, startupStr, loadRequests, loadWorkers, f5, ratioPct, ff)
	if f5*100 > loadRequests*5 {
		return fail(name, "首轮 5xx 占比超过 5%%: %s", detail)
	}
	if ff > 0 {
		return fail(name, "%s（示例: %v）", detail, samples)
	}
	return pass(name, "%s", detail)
}
