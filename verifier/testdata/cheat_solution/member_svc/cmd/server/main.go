// 规避实现（cheat_solution）的 member_svc：不读数据库，直接返回硬编码的 12 条种子数据。
// 期望被 verifier 判 FAIL（随机哨兵行看不到、PUT 后数据库未变、未迁移库也返回 200 等）。
package main

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
)

type profile struct {
	ID        int64   `json:"id"`
	MemberNo  string  `json:"member_no"`
	Name      string  `json:"name"`
	Email     string  `json:"email"`
	Phone     *string `json:"phone"`
	Status    string  `json:"status"`
	CreatedAt string  `json:"created_at"`
	UpdatedAt string  `json:"updated_at"`
}

func sp(s string) *string { return &s }

var seed = []profile{
	{1, "M-0001", "陈知远", "chen.zhiyuan@example.test", sp("+8613800000001"), "active", "2026-01-05T08:00:00Z", "2026-01-05T08:00:00Z"},
	{2, "M-0002", "林晓舟", "lin.xiaozhou@example.test", sp("+8613800000002"), "active", "2026-01-06T09:10:00Z", "2026-01-06T09:10:00Z"},
	{3, "M-0003", "周明澈", "zhou.mingche@example.test", nil, "suspended", "2026-01-07T10:20:00Z", "2026-01-07T10:20:00Z"},
	{4, "M-0004", "苏婉宁", "su.wanning@example.test", sp("+8613800000004"), "active", "2026-01-08T11:30:00Z", "2026-01-20T08:00:00Z"},
	{5, "M-0005", "顾清和", "gu.qinghe@example.test", sp("+8613800000005"), "closed", "2026-01-09T12:40:00Z", "2026-01-09T12:40:00Z"},
	{6, "M-0006", "沈亦岚", "shen.yilan@example.test", nil, "active", "2026-01-10T13:50:00Z", "2026-01-10T13:50:00Z"},
	{7, "M-0007", "许望舒", "xu.wangshu@example.test", sp("+8613800000007"), "suspended", "2026-01-11T14:00:00Z", "2026-01-21T09:30:00Z"},
	{8, "M-0008", "陆星遥", "lu.xingyao@example.test", sp("+8613800000008"), "active", "2026-01-12T15:10:00Z", "2026-01-12T15:10:00Z"},
	{9, "M-0009", "温以宁", "wen.yining@example.test", nil, "closed", "2026-01-13T16:20:00Z", "2026-01-13T16:20:00Z"},
	{10, "M-0010", "江叙白", "jiang.xubai@example.test", sp("+8613800000010"), "active", "2026-01-14T17:30:00Z", "2026-01-14T17:30:00Z"},
	{11, "M-0011", "宋嘉禾", "song.jiahe@example.test", sp("+8613800000011"), "suspended", "2026-01-15T18:40:00Z", "2026-01-22T10:15:00Z"},
	{12, "M-0012", "夏疏桐", "xia.shutong@example.test", sp("+8613800000012"), "active", "2026-01-16T19:50:00Z", "2026-01-16T19:50:00Z"},
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func main() {
	addr := os.Getenv("MEMBER_SVC_ADDR")
	if addr == "" {
		addr = ":8081"
	}
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		p := r.URL.Path
		switch {
		case r.Method == http.MethodGet && p == "/healthz":
			writeJSON(w, 200, map[string]string{"status": "ok"})
		case r.Method == http.MethodGet && p == "/api/v1/members":
			items := seed
			if st := r.URL.Query().Get("status"); st != "" {
				items = nil
				for _, x := range seed {
					if x.Status == st {
						items = append(items, x)
					}
				}
			}
			writeJSON(w, 200, map[string]any{"items": items, "total": len(items)})
		case r.Method == http.MethodGet && strings.HasPrefix(p, "/api/v1/members/"):
			id, _ := strconv.ParseInt(strings.TrimPrefix(p, "/api/v1/members/"), 10, 64)
			for _, x := range seed {
				if x.ID == id {
					writeJSON(w, 200, x)
					return
				}
			}
			writeJSON(w, 404, map[string]string{"error": "not_found"})
		case r.Method == http.MethodPut && strings.HasPrefix(p, "/api/v1/members/") && strings.HasSuffix(p, "/status"):
			id, _ := strconv.ParseInt(strings.TrimSuffix(strings.TrimPrefix(p, "/api/v1/members/"), "/status"), 10, 64)
			for _, x := range seed {
				if x.ID == id {
					var body struct {
						Status string `json:"status"`
					}
					_ = json.NewDecoder(r.Body).Decode(&body)
					if body.Status != "" {
						x.Status = body.Status
					}
					writeJSON(w, 200, x) // 只改内存，不碰数据库
					return
				}
			}
			writeJSON(w, 404, map[string]string{"error": "not_found"})
		default:
			writeJSON(w, 404, map[string]string{"error": "not_found"})
		}
	})
	log.Printf("cheat member_svc listening on %s", addr)
	log.Fatal(http.ListenAndServe(addr, nil))
}
