// Package router 是重构前单体 membership_svc 的 HTTP 路由层。
//
// REFACTOR-2：只暴露单体 /api/v1/members（整行读写 members 表），没有拆出
// member_svc / billing_svc，也没有 /api/v1/billing/accounts 路由或任何转发逻辑。
package router

import (
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"strconv"

	"membership.local/membership_svc/internal/store"
)

type Server struct {
	Store *store.Store
}

type errorBody struct {
	Error   string `json:"error"`
	Message string `json:"message,omitempty"`
}

type listBody struct {
	Items []store.Member `json:"items"`
	Total int            `json:"total"`
}

func New(st *store.Store) http.Handler {
	s := &Server{Store: st}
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
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok", "service": "membership_svc"})
}

func (s *Server) handleList(w http.ResponseWriter, r *http.Request) {
	items, err := s.Store.List(r.Context(), r.URL.Query().Get("status"))
	if err != nil {
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
		return
	}
	writeJSON(w, http.StatusOK, listBody{Items: items, Total: len(items)})
}

func (s *Server) handleGet(w http.ResponseWriter, r *http.Request) {
	id, ok := parseID(r)
	if !ok {
		writeError(w, http.StatusBadRequest, "invalid_id", "id must be a positive integer")
		return
	}
	m, err := s.Store.Get(r.Context(), id)
	if errors.Is(err, store.ErrNotFound) {
		writeError(w, http.StatusNotFound, "not_found", "member not found")
		return
	}
	if err != nil {
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
		return
	}
	writeJSON(w, http.StatusOK, m)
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
	m, err := s.Store.UpdateMemberStatus(r.Context(), id, req.Status, req.BillingStatus)
	switch {
	case errors.Is(err, store.ErrInvalidInput):
		writeError(w, http.StatusBadRequest, "invalid_input", "status or billing_status is required")
	case errors.Is(err, store.ErrNotFound):
		writeError(w, http.StatusNotFound, "not_found", "member not found")
	case err != nil:
		// 旧实现把数据库约束错误直接映射成 500，且此时第一条 UPDATE 已经提交。
		writeError(w, http.StatusInternalServerError, "internal_error", err.Error())
	default:
		writeJSON(w, http.StatusOK, m)
	}
}
