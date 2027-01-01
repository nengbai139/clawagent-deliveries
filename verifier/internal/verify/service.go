package verify

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"time"
)

// Binaries 是候选工程两个服务编译出的可执行文件。
type Binaries struct {
	MemberBin  string
	BillingBin string
}

func tail(s string, n int) string {
	s = strings.TrimSpace(s)
	if len(s) <= n {
		return s
	}
	return "…" + s[len(s)-n:]
}

func goBuild(ctx context.Context, moduleDir, pkg, out string) error {
	if !isFile(filepath.Join(moduleDir, "go.mod")) {
		return fmt.Errorf("缺少 %s/go.mod", moduleDir)
	}
	cmd := exec.CommandContext(ctx, "go", "build", "-o", out, pkg)
	cmd.Dir = moduleDir
	raw, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("go build %s (dir=%s): %v: %s", pkg, filepath.Base(moduleDir), err, tail(string(raw), 600))
	}
	return nil
}

// BuildCandidate 按固定入口约定编译候选工程：
//
//	<candidate>/member_svc/cmd/server  -> member_svc
//	<candidate>/billing_svc/cmd/server -> billing_svc
func BuildCandidate(ctx context.Context, candidateDir, workDir string) (*Binaries, error) {
	binDir := filepath.Join(workDir, "bin")
	if err := os.MkdirAll(binDir, 0o755); err != nil {
		return nil, err
	}
	bins := &Binaries{
		MemberBin:  filepath.Join(binDir, "member_svc"),
		BillingBin: filepath.Join(binDir, "billing_svc"),
	}
	if err := goBuild(ctx, filepath.Join(candidateDir, "member_svc"), "./cmd/server", bins.MemberBin); err != nil {
		return nil, fmt.Errorf("编译 member_svc 失败: %w", err)
	}
	if err := goBuild(ctx, filepath.Join(candidateDir, "billing_svc"), "./cmd/server", bins.BillingBin); err != nil {
		return nil, fmt.Errorf("编译 billing_svc 失败: %w", err)
	}
	return bins, nil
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

// Service 是一个已启动的候选服务进程。
type Service struct {
	Name    string
	Addr    string
	URL     string
	cmd     *exec.Cmd
	out     *syncBuffer
	done    chan error
	stopped bool
}

func freePort() (int, error) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return 0, err
	}
	defer ln.Close()
	return ln.Addr().(*net.TCPAddr).Port, nil
}

func mergeEnv(base []string, overrides map[string]string) []string {
	out := make([]string, 0, len(base)+len(overrides))
	for _, kv := range base {
		if i := strings.IndexByte(kv, '='); i > 0 {
			if _, ok := overrides[kv[:i]]; ok {
				continue
			}
		}
		out = append(out, kv)
	}
	for k, v := range overrides {
		out = append(out, k+"="+v)
	}
	return out
}

func startService(bin, name, addrEnvKey string, env map[string]string) (*Service, error) {
	port, err := freePort()
	if err != nil {
		return nil, err
	}
	addr := fmt.Sprintf("127.0.0.1:%d", port)
	full := map[string]string{addrEnvKey: addr}
	for k, v := range env {
		full[k] = v
	}
	cmd := exec.Command(bin)
	cmd.Env = mergeEnv(os.Environ(), full)
	buf := &syncBuffer{}
	cmd.Stdout = buf
	cmd.Stderr = buf
	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("启动 %s 失败: %w", name, err)
	}
	svc := &Service{Name: name, Addr: addr, URL: "http://" + addr, cmd: cmd, out: buf, done: make(chan error, 1)}
	go func() { svc.done <- cmd.Wait() }()
	return svc, nil
}

// StartMember 启动 member_svc：MEMBER_SVC_ADDR 自动分配空闲端口，
// MEMBER_DB 指向只含 member_profiles 的库，BILLING_BASE_URL 指向 billing_svc。
func StartMember(bin, memberDB, billingURL string) (*Service, error) {
	if billingURL == "" {
		billingURL = "http://127.0.0.1:8082"
	}
	return startService(bin, "member_svc", "MEMBER_SVC_ADDR", map[string]string{
		"MEMBER_DB":        memberDB,
		"BILLING_BASE_URL": billingURL,
	})
}

// StartBilling 启动 billing_svc：BILLING_SVC_ADDR 自动分配空闲端口，BILLING_DB 指向只含 billing_accounts 的库。
func StartBilling(bin, billingDB string) (*Service, error) {
	return startService(bin, "billing_svc", "BILLING_SVC_ADDR", map[string]string{
		"BILLING_DB": billingDB,
	})
}

func (s *Service) Logs() string {
	return tail(s.out.String(), 600)
}

// WaitHealthy 轮询 /healthz，直到 200 或超时（或进程提前退出）。
func (s *Service) WaitHealthy(timeout time.Duration) (time.Duration, error) {
	start := time.Now()
	deadline := start.Add(timeout)
	client := &http.Client{Timeout: 500 * time.Millisecond}
	for {
		resp, err := client.Get(s.URL + "/healthz")
		if err == nil {
			io.Copy(io.Discard, resp.Body)
			resp.Body.Close()
			if resp.StatusCode == http.StatusOK {
				return time.Since(start), nil
			}
		}
		select {
		case werr := <-s.done:
			s.stopped = true
			return 0, fmt.Errorf("%s 启动后提前退出: %v; logs=%s", s.Name, werr, s.Logs())
		default:
		}
		if time.Now().After(deadline) {
			return 0, fmt.Errorf("%s 在 %v 内 /healthz 未就绪; logs=%s", s.Name, timeout, s.Logs())
		}
		time.Sleep(20 * time.Millisecond)
	}
}

// Stop 发送 SIGTERM 并在 3 秒内等待退出，否则 SIGKILL。可重复调用。
func (s *Service) Stop() error {
	if s == nil || s.cmd == nil || s.cmd.Process == nil || s.stopped {
		return nil
	}
	_ = s.cmd.Process.Signal(syscall.SIGTERM)
	select {
	case <-s.done:
		s.stopped = true
		return nil
	case <-time.After(3 * time.Second):
		_ = s.cmd.Process.Kill()
		select {
		case <-s.done:
		case <-time.After(2 * time.Second):
		}
		s.stopped = true
		return fmt.Errorf("%s 未在 3s 内响应 SIGTERM，已 SIGKILL", s.Name)
	}
}

// HTTPResult 是一次 HTTP 调用的结果。
type HTTPResult struct {
	Status int
	Body   []byte
}

var httpClient = &http.Client{Timeout: 6 * time.Second}

// HTTPDo 发 JSON 请求（payload 为 nil 时不带 body）。
func HTTPDo(ctx context.Context, method, url string, payload any) (HTTPResult, error) {
	var rdr io.Reader
	if payload != nil {
		raw, err := json.Marshal(payload)
		if err != nil {
			return HTTPResult{}, err
		}
		rdr = bytes.NewReader(raw)
	}
	req, err := http.NewRequestWithContext(ctx, method, url, rdr)
	if err != nil {
		return HTTPResult{}, err
	}
	if payload != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := httpClient.Do(req)
	if err != nil {
		return HTTPResult{}, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return HTTPResult{}, err
	}
	return HTTPResult{Status: resp.StatusCode, Body: body}, nil
}

func decodeObject(raw []byte) (map[string]any, error) {
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.UseNumber()
	var m map[string]any
	if err := dec.Decode(&m); err != nil {
		return nil, fmt.Errorf("响应不是 JSON 对象: %w; body=%s", err, tail(string(raw), 200))
	}
	return m, nil
}

func decodeList(raw []byte) (items []map[string]any, total int64, err error) {
	obj, err := decodeObject(raw)
	if err != nil {
		return nil, 0, err
	}
	tv, ok := obj["total"]
	if !ok {
		return nil, 0, fmt.Errorf("列表响应缺少 total 字段: %s", tail(string(raw), 200))
	}
	total, ok = jsonInt(tv)
	if !ok {
		return nil, 0, fmt.Errorf("列表响应 total 不是整数: %v", tv)
	}
	iv, ok := obj["items"]
	if !ok {
		return nil, 0, fmt.Errorf("列表响应缺少 items 字段: %s", tail(string(raw), 200))
	}
	arr, ok := iv.([]any)
	if !ok {
		return nil, 0, fmt.Errorf("列表响应 items 不是数组: %s", tail(string(raw), 200))
	}
	items = make([]map[string]any, 0, len(arr))
	for _, it := range arr {
		m, ok := it.(map[string]any)
		if !ok {
			return nil, 0, fmt.Errorf("items 元素不是对象: %v", it)
		}
		items = append(items, m)
	}
	return items, total, nil
}

func jsonInt(v any) (int64, bool) {
	switch n := v.(type) {
	case json.Number:
		i, err := n.Int64()
		return i, err == nil
	case float64:
		return int64(n), float64(int64(n)) == n
	case int64:
		return n, true
	case int:
		return int64(n), true
	}
	return 0, false
}

func jsonString(v any) (string, bool) {
	s, ok := v.(string)
	return s, ok
}

// jsonNullableString 解析可为 null 的字符串字段：返回 (值/指针, 字段是否存在, 类型是否合法)。
func jsonNullableString(v any) (*string, bool) {
	if v == nil {
		return nil, true
	}
	s, ok := v.(string)
	if !ok {
		return nil, false
	}
	return &s, true
}
