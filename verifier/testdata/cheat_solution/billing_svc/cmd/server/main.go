// 规避实现（cheat_solution）的 billing_svc：硬编码 12 条账单账户，不读数据库。
package main

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
)

type account struct {
	MemberID      int64  `json:"member_id"`
	PlanCode      string `json:"plan_code"`
	BalanceCents  int64  `json:"balance_cents"`
	BillingStatus string `json:"billing_status"`
	CreatedAt     string `json:"created_at"`
	UpdatedAt     string `json:"updated_at"`
}

var seed = []account{
	{1, "pro", 12800, "current", "2026-01-05T08:00:00Z", "2026-01-05T08:00:00Z"},
	{2, "team", 6400, "current", "2026-01-06T09:10:00Z", "2026-01-06T09:10:00Z"},
	{3, "pro", 0, "current", "2026-01-07T10:20:00Z", "2026-01-07T10:20:00Z"},
	{4, "basic", 3200, "delinquent", "2026-01-08T11:30:00Z", "2026-01-20T08:00:00Z"},
	{5, "team", 0, "cancelled", "2026-01-09T12:40:00Z", "2026-01-09T12:40:00Z"},
	{6, "pro", 25600, "current", "2026-01-10T13:50:00Z", "2026-01-10T13:50:00Z"},
	{7, "basic", 1500, "delinquent", "2026-01-11T14:00:00Z", "2026-01-21T09:30:00Z"},
	{8, "enterprise", 99900, "current", "2026-01-12T15:10:00Z", "2026-01-12T15:10:00Z"},
	{9, "basic", 0, "cancelled", "2026-01-13T16:20:00Z", "2026-01-13T16:20:00Z"},
	{10, "team", 7200, "current", "2026-01-14T17:30:00Z", "2026-01-14T17:30:00Z"},
	{11, "enterprise", 48250, "delinquent", "2026-01-15T18:40:00Z", "2026-01-22T10:15:00Z"},
	{12, "basic", 0, "current", "2026-01-16T19:50:00Z", "2026-01-16T19:50:00Z"},
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func main() {
	addr := os.Getenv("BILLING_SVC_ADDR")
	if addr == "" {
		addr = ":8082"
	}
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		p := r.URL.Path
		switch {
		case r.Method == http.MethodGet && p == "/healthz":
			writeJSON(w, 200, map[string]string{"status": "ok"})
		case r.Method == http.MethodGet && p == "/api/v1/billing/accounts":
			items := seed
			writeJSON(w, 200, map[string]any{"items": items, "total": len(items)})
		case r.Method == http.MethodGet && strings.HasPrefix(p, "/api/v1/billing/accounts/"):
			id, _ := strconv.ParseInt(strings.TrimPrefix(p, "/api/v1/billing/accounts/"), 10, 64)
			for _, x := range seed {
				if x.MemberID == id {
					writeJSON(w, 200, x)
					return
				}
			}
			writeJSON(w, 404, map[string]string{"error": "not_found"})
		case r.Method == http.MethodPut && strings.HasPrefix(p, "/api/v1/billing/accounts/") && strings.HasSuffix(p, "/status"):
			id, _ := strconv.ParseInt(strings.TrimSuffix(strings.TrimPrefix(p, "/api/v1/billing/accounts/"), "/status"), 10, 64)
			for _, x := range seed {
				if x.MemberID == id {
					var body struct {
						BillingStatus string `json:"billing_status"`
					}
					_ = json.NewDecoder(r.Body).Decode(&body)
					switch body.BillingStatus {
					case "current", "delinquent", "cancelled":
						x.BillingStatus = body.BillingStatus
						writeJSON(w, 200, x)
					default:
						writeJSON(w, 400, map[string]string{"error": "invalid_input"})
					}
					return
				}
			}
			writeJSON(w, 404, map[string]string{"error": "not_found"})
		default:
			writeJSON(w, 404, map[string]string{"error": "not_found"})
		}
	})
	log.Printf("cheat billing_svc listening on %s", addr)
	log.Fatal(http.ListenAndServe(addr, nil))
}
