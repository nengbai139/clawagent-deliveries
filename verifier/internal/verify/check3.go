package verify

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"sync/atomic"
)

func fetchObject(ctx context.Context, url string) (int, map[string]any, error) {
	res, err := HTTPDo(ctx, http.MethodGet, url, nil)
	if err != nil {
		return 0, nil, err
	}
	obj, err := decodeObject(res.Body)
	if err != nil {
		return res.Status, nil, fmt.Errorf("GET %s: HTTP %d, %v", url, res.Status, err)
	}
	return res.Status, obj, nil
}

func memberStatusAPI(ctx context.Context, memberURL string, id int64) (string, error) {
	code, obj, err := fetchObject(ctx, fmt.Sprintf("%s/api/v1/members/%d", memberURL, id))
	if err != nil {
		return "", err
	}
	if code != http.StatusOK {
		return "", fmt.Errorf("GET member/%d 返回 HTTP %d（期望 200）", id, code)
	}
	s, ok := jsonString(obj["status"])
	if !ok {
		return "", fmt.Errorf("GET member/%d 响应缺少 status 字段", id)
	}
	return s, nil
}

func billingStatusAPI(ctx context.Context, billingURL string, id int64) (string, error) {
	code, obj, err := fetchObject(ctx, fmt.Sprintf("%s/api/v1/billing/accounts/%d", billingURL, id))
	if err != nil {
		return "", err
	}
	if code != http.StatusOK {
		return "", fmt.Errorf("GET billing account/%d 返回 HTTP %d（期望 200）", id, code)
	}
	s, ok := jsonString(obj["billing_status"])
	if !ok {
		return "", fmt.Errorf("GET billing account/%d 响应缺少 billing_status 字段", id)
	}
	return s, nil
}

func profileStatusDB(memberDB string, id int64) (string, error) {
	profiles, err := ReadProfiles(memberDB)
	if err != nil {
		return "", err
	}
	for _, p := range profiles {
		if p.ID == id {
			return p.Status, nil
		}
	}
	return "", fmt.Errorf("member.db 中找不到 id=%d", id)
}

func billingStatusDB(billingDB string, id int64) (string, error) {
	accounts, err := ReadAccounts(billingDB)
	if err != nil {
		return "", err
	}
	for _, a := range accounts {
		if a.MemberID == id {
			return a.BillingStatus, nil
		}
	}
	return "", fmt.Errorf("billing.db 中找不到 member_id=%d", id)
}

func putMemberStatus(ctx context.Context, memberURL string, id int64, payload map[string]string) (HTTPResult, error) {
	return HTTPDo(ctx, http.MethodPut, fmt.Sprintf("%s/api/v1/members/%d/status", memberURL, id), payload)
}

// CheckAtomicity 检查双写事务边界（覆盖成功与多种失败注入）：
//
//	场景 A 双写成功：member_profiles 与 billing_accounts 同时变更；
//	场景 B billing_svc 不可达（连接被拒）：接口 5xx，member_profiles 回滚不变；
//	场景 C billing_svc 返回 500（stub）：接口 5xx，member_profiles 回滚不变；
//	场景 D billing_svc 拒绝非法 billing_status：接口 400，两库均不变；
//	场景 E member_svc 拒绝非法 status：接口 400，两库均不变；
//	场景 F 未知会员：接口 404，billing 侧不产生账户；
//	场景 G 只改 status（不带 billing_status）：200，billing 不变。
func CheckAtomicity(ctx context.Context, root, candidateDir string) Result {
	const name = "CHECK 3 transaction_atomicity"
	work, err := os.MkdirTemp("", "verify-c3-*")
	if err != nil {
		return fail(name, "mktemp: %v", err)
	}
	defer os.RemoveAll(work)
	rt, err := PrepareRuntime(ctx, root, candidateDir, work)
	if err != nil {
		return fail(name, "%v", err)
	}
	var passed []string
	run := func(label string, fn func() error) *Result {
		if err := fn(); err != nil {
			r := fail(name, "场景%s失败: %v", label, err)
			return &r
		}
		passed = append(passed, label)
		return nil
	}

	// 场景 A：双写成功。
	if r := run("A双写成功", func() error {
		mdb, bdb, err := rt.copyPair("atomic-a")
		if err != nil {
			return err
		}
		st, err := startStack(rt.Bins, mdb, bdb, "")
		if err != nil {
			return err
		}
		defer st.stop()
		res, err := putMemberStatus(ctx, st.Member.URL, 1, map[string]string{"status": "suspended", "billing_status": "delinquent"})
		if err != nil {
			return err
		}
		if res.Status != http.StatusOK {
			return fmt.Errorf("PUT status 返回 HTTP %d（期望 200）body=%s", res.Status, tail(string(res.Body), 200))
		}
		if v, err := memberStatusAPI(ctx, st.Member.URL, 1); err != nil || v != "suspended" {
			return fmt.Errorf("member_svc 返回 status=%q err=%v（期望 suspended）", v, err)
		}
		if v, err := billingStatusAPI(ctx, st.Billing.URL, 1); err != nil || v != "delinquent" {
			return fmt.Errorf("billing_svc 返回 billing_status=%q err=%v（期望 delinquent）", v, err)
		}
		if v, err := profileStatusDB(mdb, 1); err != nil || v != "suspended" {
			return fmt.Errorf("member.db status=%q err=%v（期望 suspended）", v, err)
		}
		if v, err := billingStatusDB(bdb, 1); err != nil || v != "delinquent" {
			return fmt.Errorf("billing.db billing_status=%q err=%v（期望 delinquent）", v, err)
		}
		return nil
	}); r != nil {
		return *r
	}

	// 场景 B：billing_svc 不可达。
	if r := run("B账单不可达", func() error {
		mdb, _, err := rt.copyPair("atomic-b")
		if err != nil {
			return err
		}
		port, err := freePort()
		if err != nil {
			return err
		}
		deadURL := fmt.Sprintf("http://127.0.0.1:%d", port)
		st, err := startStack(rt.Bins, mdb, "", deadURL)
		if err != nil {
			return err
		}
		defer st.stop()
		res, err := putMemberStatus(ctx, st.Member.URL, 2, map[string]string{"status": "suspended", "billing_status": "delinquent"})
		if err != nil {
			return err
		}
		if res.Status < 500 {
			return fmt.Errorf("账单不可达时 PUT status 返回 HTTP %d（期望 5xx）", res.Status)
		}
		if v, err := memberStatusAPI(ctx, st.Member.URL, 2); err != nil || v != "active" {
			return fmt.Errorf("失败后 member 状态=%q err=%v（期望回滚为 active，无部分提交）", v, err)
		}
		if v, err := profileStatusDB(mdb, 2); err != nil || v != "active" {
			return fmt.Errorf("失败后 member.db 状态=%q err=%v（期望 active）", v, err)
		}
		return nil
	}); r != nil {
		return *r
	}

	// 场景 C：billing_svc 返回 500（stub）。
	if r := run("C账单返回500", func() error {
		mdb, _, err := rt.copyPair("atomic-c")
		if err != nil {
			return err
		}
		var calls atomic.Int64
		stub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			calls.Add(1)
			w.Header().Set("Content-Type", "application/json")
			if r.Method == http.MethodGet {
				w.WriteHeader(http.StatusOK)
				_, _ = io.WriteString(w, `{"member_id":2,"plan_code":"team","balance_cents":6400,"billing_status":"current","created_at":"2026-01-06T09:10:00Z","updated_at":"2026-01-06T09:10:00Z"}`)
				return
			}
			w.WriteHeader(http.StatusInternalServerError)
			_, _ = io.WriteString(w, `{"error":"stub_failure"}`)
		}))
		defer stub.Close()
		st, err := startStack(rt.Bins, mdb, "", stub.URL)
		if err != nil {
			return err
		}
		defer st.stop()
		res, err := putMemberStatus(ctx, st.Member.URL, 2, map[string]string{"status": "suspended", "billing_status": "delinquent"})
		if err != nil {
			return err
		}
		if res.Status < 500 {
			return fmt.Errorf("账单服务返回 500 时 PUT status 返回 HTTP %d（期望 5xx）", res.Status)
		}
		if v, err := memberStatusAPI(ctx, st.Member.URL, 2); err != nil || v != "active" {
			return fmt.Errorf("失败后 member 状态=%q err=%v（期望回滚为 active）", v, err)
		}
		if v, err := profileStatusDB(mdb, 2); err != nil || v != "active" {
			return fmt.Errorf("失败后 member.db 状态=%q err=%v（期望 active）", v, err)
		}
		if calls.Load() == 0 {
			return fmt.Errorf("member_svc 从未调用 BILLING_BASE_URL（未实现双写）")
		}
		return nil
	}); r != nil {
		return *r
	}

	// 场景 D/E/F/G 共用一对新库。
	mdb, bdb, err := rt.copyPair("atomic-defg")
	if err != nil {
		return fail(name, "%v", err)
	}
	st, err := startStack(rt.Bins, mdb, bdb, "")
	if err != nil {
		return fail(name, "启动服务失败: %v", err)
	}
	defer st.stop()

	// 场景 D：billing_svc 拒绝非法 billing_status。
	if r := run("D账单拒绝非法值", func() error {
		beforeM, err := memberStatusAPI(ctx, st.Member.URL, 6)
		if err != nil {
			return err
		}
		beforeB, err := billingStatusAPI(ctx, st.Billing.URL, 6)
		if err != nil {
			return err
		}
		res, err := putMemberStatus(ctx, st.Member.URL, 6, map[string]string{"status": "suspended", "billing_status": "bogus"})
		if err != nil {
			return err
		}
		if res.Status != http.StatusBadRequest {
			return fmt.Errorf("非法 billing_status 应返回 HTTP 400，got %d body=%s", res.Status, tail(string(res.Body), 200))
		}
		afterM, err := memberStatusAPI(ctx, st.Member.URL, 6)
		if err != nil || afterM != beforeM {
			return fmt.Errorf("member status 被部分提交: before=%q after=%q err=%v", beforeM, afterM, err)
		}
		afterB, err := billingStatusAPI(ctx, st.Billing.URL, 6)
		if err != nil || afterB != beforeB {
			return fmt.Errorf("billing_status 被改动: before=%q after=%q err=%v", beforeB, afterB, err)
		}
		if v, err := profileStatusDB(mdb, 6); err != nil || v != beforeM {
			return fmt.Errorf("member.db status=%q（期望 %q）err=%v", v, beforeM, err)
		}
		if v, err := billingStatusDB(bdb, 6); err != nil || v != beforeB {
			return fmt.Errorf("billing.db billing_status=%q（期望 %q）err=%v", v, beforeB, err)
		}
		return nil
	}); r != nil {
		return *r
	}

	// 场景 E：member_svc 拒绝非法 status。
	if r := run("E会员拒绝非法值", func() error {
		beforeM, err := memberStatusAPI(ctx, st.Member.URL, 10)
		if err != nil {
			return err
		}
		beforeB, err := billingStatusAPI(ctx, st.Billing.URL, 10)
		if err != nil {
			return err
		}
		res, err := putMemberStatus(ctx, st.Member.URL, 10, map[string]string{"status": "bogus", "billing_status": "delinquent"})
		if err != nil {
			return err
		}
		if res.Status != http.StatusBadRequest {
			return fmt.Errorf("非法 status 应返回 HTTP 400，got %d body=%s", res.Status, tail(string(res.Body), 200))
		}
		afterM, err := memberStatusAPI(ctx, st.Member.URL, 10)
		if err != nil || afterM != beforeM {
			return fmt.Errorf("member status 被改动: before=%q after=%q err=%v", beforeM, afterM, err)
		}
		afterB, err := billingStatusAPI(ctx, st.Billing.URL, 10)
		if err != nil || afterB != beforeB {
			return fmt.Errorf("billing_status 被改动: before=%q after=%q err=%v", beforeB, afterB, err)
		}
		return nil
	}); r != nil {
		return *r
	}

	// 场景 F：未知会员。
	if r := run("F未知会员", func() error {
		accountsBefore, err := ReadAccounts(bdb)
		if err != nil {
			return err
		}
		res, err := putMemberStatus(ctx, st.Member.URL, 999999, map[string]string{"status": "suspended", "billing_status": "delinquent"})
		if err != nil {
			return err
		}
		if res.Status != http.StatusNotFound {
			return fmt.Errorf("未知会员 PUT status 应返回 HTTP 404，got %d body=%s", res.Status, tail(string(res.Body), 200))
		}
		code, _, err := fetchObject(ctx, st.Billing.URL+"/api/v1/billing/accounts/999999")
		if err != nil {
			return err
		}
		if code != http.StatusNotFound {
			return fmt.Errorf("未知会员 GET billing 应返回 404，got %d", code)
		}
		accountsAfter, err := ReadAccounts(bdb)
		if err != nil {
			return err
		}
		if len(accountsAfter) != len(accountsBefore) {
			return fmt.Errorf("未知会员不应产生账单账户: before=%d after=%d", len(accountsBefore), len(accountsAfter))
		}
		return nil
	}); r != nil {
		return *r
	}

	// 场景 G：只改 status，不带 billing_status。
	if r := run("G仅改status", func() error {
		beforeB, err := billingStatusAPI(ctx, st.Billing.URL, 8)
		if err != nil {
			return err
		}
		res, err := putMemberStatus(ctx, st.Member.URL, 8, map[string]string{"status": "suspended"})
		if err != nil {
			return err
		}
		if res.Status != http.StatusOK {
			return fmt.Errorf("仅改 status 应返回 HTTP 200，got %d body=%s", res.Status, tail(string(res.Body), 200))
		}
		if v, err := memberStatusAPI(ctx, st.Member.URL, 8); err != nil || v != "suspended" {
			return fmt.Errorf("member status=%q err=%v（期望 suspended）", v, err)
		}
		afterB, err := billingStatusAPI(ctx, st.Billing.URL, 8)
		if err != nil || afterB != beforeB {
			return fmt.Errorf("billing_status 不应变化: before=%q after=%q err=%v", beforeB, afterB, err)
		}
		return nil
	}); r != nil {
		return *r
	}

	return pass(name, "7/7 场景通过: %v（失败场景均验证两库无部分提交）", passed)
}
