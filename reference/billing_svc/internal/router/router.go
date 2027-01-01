// Package router 是拆分后 billing_svc 的路由层。
//
// 新增 /api/v1/billing/accounts 系列路由，独立读写 billing_accounts 表；
// 响应体只含账单字段，不含会员资料字段。
package router

import (
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"strconv"

	"membership.local/billing_svc/internal/store"
)

type Server struct {
	Store *store.Store
}

type errorBody struct {
	Error   string `json:"error"`
	Message string `json:"message,omitempty"`
}

type listBody struct {
	Items []store.Account `json:"items"`
	Total int             `json:"total"`
}

func New(st *store.Store) http.Handler {
	s := &Server{Store: st}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", s.handleHealth)
	mux.HandleFunc("GET /api/v1/billing/accounts", s.handleList)
	mux.HandleFunc("GET /api/v1/billing/accounts/{member_id}", s.handleGet)
	mux.HandleFunc("PUT /api/v1/billing/accounts/{member_id}/status", s.handleUpdateStatus)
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

func parseMemberID(r *http.Request) (int64, bool) {
	id, err := strconv.ParseInt(r.PathValue("member_id"), 10, 64)
	if err != nil || id <= 0 {
		return 0, false
	}
	return id, true
}

func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok", "service": "billing_svc"})
}

func (s *Server) handleList(w http.ResponseWriter, r *http.Request) {
	items, err := s.Store.ListAccounts(r.Context(), r.URL.Query().Get("billing_status"))
	switch {
	case errors.Is(err, store.ErrNotMigrated):
		writeError(w, http.StatusNotFound, "not_migrated", "billing_accounts 表不存在，请先执行 migrate_up.sql")
	case err != nil:
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, listBody{Items: items, Total: len(items)})
	}
}

func (s *Server) handleGet(w http.ResponseWriter, r *http.Request) {
	id, ok := parseMemberID(r)
	if !ok {
		writeError(w, http.StatusBadRequest, "invalid_id", "member_id must be a positive integer")
		return
	}
	acc, err := s.Store.GetAccount(r.Context(), id)
	switch {
	case errors.Is(err, store.ErrNotMigrated):
		writeError(w, http.StatusNotFound, "not_migrated", "billing_accounts 表不存在，请先执行 migrate_up.sql")
	case errors.Is(err, store.ErrNotFound):
		writeError(w, http.StatusNotFound, "not_found", "billing account not found")
	case err != nil:
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, acc)
	}
}

func (s *Server) handleUpdateStatus(w http.ResponseWriter, r *http.Request) {
	id, ok := parseMemberID(r)
	if !ok {
		writeError(w, http.StatusBadRequest, "invalid_id", "member_id must be a positive integer")
		return
	}
	var req struct {
		BillingStatus string `json:"billing_status"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid_json", err.Error())
		return
	}
	acc, err := s.Store.UpdateAccountStatus(r.Context(), id, req.BillingStatus)
	switch {
	case errors.Is(err, store.ErrInvalidInput):
		writeError(w, http.StatusBadRequest, "invalid_input", err.Error())
	case errors.Is(err, store.ErrNotMigrated):
		writeError(w, http.StatusNotFound, "not_migrated", "billing_accounts 表不存在，请先执行 migrate_up.sql")
	case errors.Is(err, store.ErrNotFound):
		writeError(w, http.StatusNotFound, "not_found", "billing account not found")
	case err != nil:
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, acc)
	}
}
