// Package router 是拆分后 member_svc 的路由层。
//
// 路由替换：/api/v1/members 系列原先直接读写单体 members 表，
// 现在转发/落到 member_profiles 表（由 store 负责），响应体只含会员资料字段；
// 账单字段由 billing_svc 的 /api/v1/billing/accounts 独立提供。
package router

import (
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"strconv"

	"membership.local/member_svc/internal/store"
)

type Server struct {
	Store   *store.Store
	Billing store.BillingClient
}

type errorBody struct {
	Error   string `json:"error"`
	Message string `json:"message,omitempty"`
}

type listBody struct {
	Items []store.Profile `json:"items"`
	Total int             `json:"total"`
}

func New(st *store.Store, billing store.BillingClient) http.Handler {
	s := &Server{Store: st, Billing: billing}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", s.handleHealth)
	mux.HandleFunc("GET /api/v1/members", s.handleList)
	mux.HandleFunc("GET /api/v1/members/{id}", s.handleGet)
	mux.HandleFunc("PUT /api/v1/members/{id}/status", s.handleUpdateStatus)
	return mux
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	if err := json.NewEncoder(w).Encode(v); err != nil {
		log.Printf("write json: %v", err)
	}
}

func writeError(w http.ResponseWriter, status int, code, msg string) {
	writeJSON(w, status, errorBody{Error: code, Message: msg})
}

func parseID(r *http.Request) (int64, bool) {
	id, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
	if err != nil || id <= 0 {
		return 0, false
	}
	return id, true
}

func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok", "service": "member_svc"})
}

func (s *Server) handleList(w http.ResponseWriter, r *http.Request) {
	items, err := s.Store.ListProfiles(r.Context(), r.URL.Query().Get("status"))
	switch {
	case errors.Is(err, store.ErrNotMigrated):
		writeError(w, http.StatusNotFound, "not_migrated", "member_profiles 表不存在，请先执行 migrate_up.sql")
	case err != nil:
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, listBody{Items: items, Total: len(items)})
	}
}

func (s *Server) handleGet(w http.ResponseWriter, r *http.Request) {
	id, ok := parseID(r)
	if !ok {
		writeError(w, http.StatusBadRequest, "invalid_id", "id must be a positive integer")
		return
	}
	p, err := s.Store.GetProfile(r.Context(), id)
	switch {
	case errors.Is(err, store.ErrNotMigrated):
		writeError(w, http.StatusNotFound, "not_migrated", "member_profiles 表不存在，请先执行 migrate_up.sql")
	case errors.Is(err, store.ErrNotFound):
		writeError(w, http.StatusNotFound, "not_found", "member not found")
	case err != nil:
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, p)
	}
}

func (s *Server) handleUpdateStatus(w http.ResponseWriter, r *http.Request) {
	id, ok := parseID(r)
	if !ok {
		writeError(w, http.StatusBadRequest, "invalid_id", "id must be a positive integer")
		return
	}
	var req struct {
		Status        string `json:"status"`
		BillingStatus string `json:"billing_status"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid_json", err.Error())
		return
	}
	p, err := s.Store.UpdateMemberStatus(r.Context(), s.Billing, id, req.Status, req.BillingStatus)
	switch {
	case errors.Is(err, store.ErrInvalidInput):
		writeError(w, http.StatusBadRequest, "invalid_input", err.Error())
	case errors.Is(err, store.ErrNotMigrated):
		writeError(w, http.StatusNotFound, "not_migrated", "member_profiles 表不存在，请先执行 migrate_up.sql")
	case errors.Is(err, store.ErrNotFound):
		writeError(w, http.StatusNotFound, "not_found", "member not found")
	case errors.Is(err, store.ErrBilling):
		// 双写中远端账单失败：本地事务已 ROLLBACK，两库均无部分提交。
		writeError(w, http.StatusBadGateway, "billing_failed", err.Error())
	case err != nil:
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, p)
	}
}
