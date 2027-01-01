package verify

import (
	"context"
	"fmt"
	"net/http"
	"os"
	"strings"
	"time"
)

var profileRequiredKeys = []string{"id", "member_no", "name", "email", "phone", "status", "created_at", "updated_at"}
var profileForbiddenKeys = []string{"plan_code", "balance_cents", "billing_status"}
var accountRequiredKeys = []string{"member_id", "plan_code", "balance_cents", "billing_status", "created_at", "updated_at"}
var accountForbiddenKeys = []string{"member_no", "name", "email", "phone"}

func checkProfileItem(item map[string]any, l LegacyRow) error {
	for _, k := range profileRequiredKeys {
		if _, ok := item[k]; !ok {
			return fmt.Errorf("member 对象缺少字段 %q（实际字段=%v）", k, mapKeys(item))
		}
	}
	for _, k := range profileForbiddenKeys {
		if _, ok := item[k]; ok {
			return fmt.Errorf("member 对象混入了账单字段 %q（路由未见切到 member_profiles）", k)
		}
	}
	if v, ok := jsonInt(item["id"]); !ok || v != l.ID {
		return fmt.Errorf("id 不匹配: got %v want %d", item["id"], l.ID)
	}
	for k, want := range map[string]string{
		"member_no": l.MemberNo, "name": l.Name, "email": l.Email, "status": l.Status,
		"created_at": l.CreatedAt, "updated_at": l.UpdatedAt,
	} {
		got, ok := jsonString(item[k])
		if !ok || got != want {
			return fmt.Errorf("id=%d 字段 %s 不匹配: got %v want %q", l.ID, k, item[k], want)
		}
	}
	phone, ok := jsonNullableString(item["phone"])
	if !ok || !ptrEqual(phone, l.Phone) {
		return fmt.Errorf("id=%d phone 不匹配: got %v want %q", l.ID, item["phone"], strPtr(l.Phone))
	}
	return nil
}

func checkAccountItem(item map[string]any, l LegacyRow) error {
	for _, k := range accountRequiredKeys {
		if _, ok := item[k]; !ok {
			return fmt.Errorf("billing 对象缺少字段 %q（实际字段=%v）", k, mapKeys(item))
		}
	}
	for _, k := range accountForbiddenKeys {
		if _, ok := item[k]; ok {
			return fmt.Errorf("billing 对象混入了会员资料字段 %q", k)
		}
	}
	if v, ok := jsonInt(item["member_id"]); !ok || v != l.ID {
		return fmt.Errorf("member_id 不匹配: got %v want %d", item["member_id"], l.ID)
	}
	if got, ok := jsonString(item["plan_code"]); !ok || got != l.PlanCode {
		return fmt.Errorf("member_id=%d plan_code 不匹配: got %v want %q", l.ID, item["plan_code"], l.PlanCode)
	}
	if v, ok := jsonInt(item["balance_cents"]); !ok || v != l.BalanceCents {
		return fmt.Errorf("member_id=%d balance_cents 不匹配: got %v want %d", l.ID, item["balance_cents"], l.BalanceCents)
	}
	for k, want := range map[string]string{
		"billing_status": l.BillingStatus, "created_at": l.CreatedAt, "updated_at": l.UpdatedAt,
	} {
		got, ok := jsonString(item[k])
		if !ok || got != want {
			return fmt.Errorf("member_id=%d 字段 %s 不匹配: got %v want %q", l.ID, k, item[k], want)
		}
	}
	return nil
}

func mapKeys(m map[string]any) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	return keys
}

// CheckRouting 检查拆分后的路由契约（功能 + 数据归属 + 回归）：
//   - member_svc: /healthz、GET /api/v1/members（含 ?status= 过滤）、GET /api/v1/members/{id}、
//     响应只含资料字段、与旧库逐行逐字段一致、随机哨兵行可见（防硬编码）；
//   - billing_svc: /healthz、GET /api/v1/billing/accounts（含 ?billing_status= 过滤）、
//     GET /api/v1/billing/accounts/{member_id}、响应只含账单字段、与旧库一致；
//   - 未知 id → 404 not_found；
//   - 未迁移库（只有旧表 members）→ 404 not_migrated。
func CheckRouting(ctx context.Context, root, candidateDir string) Result {
	const name = "CHECK 4 routing"
	work, err := os.MkdirTemp("", "verify-c4-*")
	if err != nil {
		return fail(name, "mktemp: %v", err)
	}
	defer os.RemoveAll(work)
	rt, err := PrepareRuntime(ctx, root, candidateDir, work)
	if err != nil {
		return fail(name, "%v", err)
	}
	st, err := startStack(rt.Bins, rt.MemberDB, rt.BillingDB, "")
	if err != nil {
		return fail(name, "启动服务失败: %v", err)
	}
	defer st.stop()
	legacy := rt.Fixture.Rows

	// /healthz
	for _, svc := range []*Service{st.Member, st.Billing} {
		code, obj, err := fetchObject(ctx, svc.URL+"/healthz")
		if err != nil || code != http.StatusOK {
			return fail(name, "%s /healthz: HTTP %d err=%v", svc.Name, code, err)
		}
		if s, _ := jsonString(obj["status"]); s != "ok" {
			return fail(name, "%s /healthz status=%v（期望 ok）", svc.Name, obj["status"])
		}
	}

	// GET /api/v1/members
	res, err := HTTPDo(ctx, http.MethodGet, st.Member.URL+"/api/v1/members", nil)
	if err != nil {
		return fail(name, "GET /api/v1/members: %v", err)
	}
	if res.Status != http.StatusOK {
		return fail(name, "GET /api/v1/members 返回 HTTP %d（期望 200）body=%s", res.Status, tail(string(res.Body), 200))
	}
	items, total, err := decodeList(res.Body)
	if err != nil {
		return fail(name, "解析 members 列表: %v", err)
	}
	if total != int64(len(legacy)) || len(items) != len(legacy) {
		return fail(name, "members 列表条数 total=%d len=%d，期望 %d", total, len(items), len(legacy))
	}
	for i, item := range items {
		if err := checkProfileItem(item, legacy[i]); err != nil {
			return fail(name, "members 列表第 %d 项: %v", i, err)
		}
	}

	// ?status= 过滤
	res, err = HTTPDo(ctx, http.MethodGet, st.Member.URL+"/api/v1/members?status=suspended", nil)
	if err != nil || res.Status != http.StatusOK {
		return fail(name, "GET /api/v1/members?status=suspended 失败: status=%d err=%v", res.Status, err)
	}
	filtered, fTotal, err := decodeList(res.Body)
	if err != nil {
		return fail(name, "解析过滤结果: %v", err)
	}
	wantSuspended := 0
	for _, l := range legacy {
		if l.Status == "suspended" {
			wantSuspended++
		}
	}
	if int(fTotal) != wantSuspended || len(filtered) != wantSuspended {
		return fail(name, "?status=suspended 返回 %d 条（total=%d），期望 %d 条", len(filtered), fTotal, wantSuspended)
	}
	for _, item := range filtered {
		if s, _ := jsonString(item["status"]); s != "suspended" {
			return fail(name, "?status=suspended 结果里混入 status=%v", item["status"])
		}
	}

	// GET /api/v1/members/{id} + 404
	first := legacy[0]
	res, err = HTTPDo(ctx, http.MethodGet, fmt.Sprintf("%s/api/v1/members/%d", st.Member.URL, first.ID), nil)
	if err != nil || res.Status != http.StatusOK {
		return fail(name, "GET /api/v1/members/%d: status=%d err=%v", first.ID, res.Status, err)
	}
	obj, err := decodeObject(res.Body)
	if err != nil {
		return fail(name, "GET member/%d: %v", first.ID, err)
	}
	if err := checkProfileItem(obj, first); err != nil {
		return fail(name, "GET /api/v1/members/%d: %v", first.ID, err)
	}
	res, err = HTTPDo(ctx, http.MethodGet, st.Member.URL+"/api/v1/members/999999", nil)
	if err != nil || res.Status != http.StatusNotFound {
		return fail(name, "GET 未知会员: status=%d err=%v（期望 404）", res.Status, err)
	}
	if eobj, derr := decodeObject(res.Body); derr != nil || eobj["error"] != "not_found" {
		return fail(name, "GET 未知会员 body 期望 error=not_found，got %s", tail(string(res.Body), 120))
	}

	// 哨兵行（随机 token）必须能通过 API 看到 —— 防硬编码返回种子数据。
	if rt.Fixture.Token != "" {
		wantNo := "M-SENT-" + rt.Fixture.Token
		found := false
		for _, item := range items {
			if s, _ := jsonString(item["member_no"]); s == wantNo {
				found = true
				if n, _ := jsonString(item["name"]); n != "哨兵-"+rt.Fixture.Token {
					return fail(name, "哨兵行 name=%q（期望 哨兵-%s）", n, rt.Fixture.Token)
				}
			}
		}
		if !found {
			return fail(name, "members 列表里找不到本次随机哨兵行 %s（疑似硬编码响应）", wantNo)
		}
	}

	// GET /api/v1/billing/accounts
	res, err = HTTPDo(ctx, http.MethodGet, st.Billing.URL+"/api/v1/billing/accounts", nil)
	if err != nil || res.Status != http.StatusOK {
		return fail(name, "GET /api/v1/billing/accounts: status=%d err=%v", res.Status, err)
	}
	accItems, accTotal, err := decodeList(res.Body)
	if err != nil {
		return fail(name, "解析 billing 列表: %v", err)
	}
	if accTotal != int64(len(legacy)) || len(accItems) != len(legacy) {
		return fail(name, "billing 列表条数 total=%d len=%d，期望 %d", accTotal, len(accItems), len(legacy))
	}
	byMember := map[int64]map[string]any{}
	for _, item := range accItems {
		mid, ok := jsonInt(item["member_id"])
		if !ok {
			return fail(name, "billing 列表项缺少 member_id: %v", item)
		}
		byMember[mid] = item
	}
	for _, l := range legacy {
		item, ok := byMember[l.ID]
		if !ok {
			return fail(name, "billing 列表缺少 member_id=%d", l.ID)
		}
		if err := checkAccountItem(item, l); err != nil {
			return fail(name, "billing 列表 member_id=%d: %v", l.ID, err)
		}
	}

	// ?billing_status= 过滤
	res, err = HTTPDo(ctx, http.MethodGet, st.Billing.URL+"/api/v1/billing/accounts?billing_status=delinquent", nil)
	if err != nil || res.Status != http.StatusOK {
		return fail(name, "GET billing?billing_status=delinquent: status=%d err=%v", res.Status, err)
	}
	dl, dlTotal, err := decodeList(res.Body)
	if err != nil {
		return fail(name, "解析 billing 过滤结果: %v", err)
	}
	wantDL := 0
	for _, l := range legacy {
		if l.BillingStatus == "delinquent" {
			wantDL++
		}
	}
	if int(dlTotal) != wantDL || len(dl) != wantDL {
		return fail(name, "?billing_status=delinquent 返回 %d 条（total=%d），期望 %d 条", len(dl), dlTotal, wantDL)
	}

	// GET /api/v1/billing/accounts/{id} + 404
	res, err = HTTPDo(ctx, http.MethodGet, fmt.Sprintf("%s/api/v1/billing/accounts/%d", st.Billing.URL, first.ID), nil)
	if err != nil || res.Status != http.StatusOK {
		return fail(name, "GET billing account/%d: status=%d err=%v", first.ID, res.Status, err)
	}
	accObj, err := decodeObject(res.Body)
	if err != nil {
		return fail(name, "GET billing account/%d: %v", first.ID, err)
	}
	if err := checkAccountItem(accObj, first); err != nil {
		return fail(name, "GET billing account/%d: %v", first.ID, err)
	}
	res, err = HTTPDo(ctx, http.MethodGet, st.Billing.URL+"/api/v1/billing/accounts/999999", nil)
	if err != nil || res.Status != http.StatusNotFound {
		return fail(name, "GET 未知账单账户: status=%d err=%v（期望 404）", res.Status, err)
	}
	if eobj, derr := decodeObject(res.Body); derr != nil || eobj["error"] != "not_found" {
		return fail(name, "GET 未知账单账户 body 期望 error=not_found，got %s", tail(string(res.Body), 120))
	}

	// 未迁移库：只有旧表 members，两个服务都必须返回 404 not_migrated。
	legacyCopy1 := work + "/legacy_member.db"
	legacyCopy2 := work + "/legacy_billing.db"
	if err := copyFile(rt.LegacyDB, legacyCopy1); err != nil {
		return fail(name, "copy legacy db: %v", err)
	}
	if err := copyFile(rt.LegacyDB, legacyCopy2); err != nil {
		return fail(name, "copy legacy db: %v", err)
	}
	unmigBilling, err := StartBilling(rt.Bins.BillingBin, legacyCopy2)
	if err != nil {
		return fail(name, "启动未迁移 billing_svc 失败: %v", err)
	}
	defer unmigBilling.Stop()
	if _, err := unmigBilling.WaitHealthy(5 * time.Second); err != nil {
		return fail(name, "%v", err)
	}
	unmigMember, err := StartMember(rt.Bins.MemberBin, legacyCopy1, unmigBilling.URL)
	if err != nil {
		return fail(name, "启动未迁移 member_svc 失败: %v", err)
	}
	defer unmigMember.Stop()
	if _, err := unmigMember.WaitHealthy(5 * time.Second); err != nil {
		return fail(name, "%v", err)
	}
	for _, tc := range []struct{ url, label string }{
		{unmigMember.URL + "/api/v1/members", "member_svc GET /api/v1/members"},
		{unmigMember.URL + "/api/v1/members/1", "member_svc GET /api/v1/members/1"},
		{unmigBilling.URL + "/api/v1/billing/accounts", "billing_svc GET /api/v1/billing/accounts"},
		{unmigBilling.URL + "/api/v1/billing/accounts/1", "billing_svc GET /api/v1/billing/accounts/1"},
	} {
		r, err := HTTPDo(ctx, http.MethodGet, tc.url, nil)
		if err != nil {
			return fail(name, "%s: %v", tc.label, err)
		}
		if r.Status != http.StatusNotFound {
			return fail(name, "%s 在未迁移库上返回 HTTP %d（期望 404 not_migrated）", tc.label, r.Status)
		}
		eobj, derr := decodeObject(r.Body)
		if derr != nil || !strings.EqualFold(fmt.Sprint(eobj["error"]), "not_migrated") {
			return fail(name, "%s 未迁移响应 body=%s（期望 error=not_migrated）", tc.label, tail(string(r.Body), 120))
		}
	}

	return pass(name, "member_svc: /healthz + 列表(%d 行) + ?status 过滤 + 单条 + 404 + 未迁移404 not_migrated；"+
		"billing_svc: /healthz + 列表(%d 行) + ?billing_status 过滤 + 单条 + 404 + 未迁移404 not_migrated；"+
		"字段隔离与旧库逐行一致；随机哨兵行可见", len(items), len(accItems))
}
