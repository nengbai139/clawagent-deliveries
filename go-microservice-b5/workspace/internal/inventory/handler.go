package inventory

import (
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
)

// NewRouter 注册库存服务路由。
func NewRouter(store *Store, logger *slog.Logger) http.Handler {
	if logger == nil {
		logger = slog.Default()
	}
	h := &handler{store: store, logger: logger}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", h.healthz)
	mux.HandleFunc("GET /api/v1/inventory/{sku}", h.getInventory)
	mux.HandleFunc("POST /api/v1/inventory/reserve", h.reserve)
	return mux
}

type handler struct {
	store  *Store
	logger *slog.Logger
}

type reserveRequest struct {
	SKU string `json:"sku"`
	Qty int    `json:"qty"`
}

type errorBody struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

func (h *handler) healthz(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"service": "inventory_svc", "status": "ok"})
}

func (h *handler) getInventory(w http.ResponseWriter, r *http.Request) {
	sku := r.PathValue("sku")
	avail, ok := h.store.Available(r.Context(), sku)
	if !ok {
		writeError(w, http.StatusNotFound, "unknown_sku", "sku not found")
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"sku": sku, "available": avail})
}

func (h *handler) reserve(w http.ResponseWriter, r *http.Request) {
	var req reserveRequest
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	if err := dec.Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid_json", "request body must be a valid JSON object")
		return
	}
	if err := h.store.Reserve(r.Context(), req.SKU, req.Qty); err != nil {
		switch {
		case errors.Is(err, ErrInsufficient):
			writeError(w, http.StatusConflict, "insufficient_inventory", "not enough inventory")
		case errors.Is(err, ErrUnknownSKU):
			writeError(w, http.StatusNotFound, "unknown_sku", "sku not found")
		default:
			h.logger.Error("reserve failed", "err", err)
			writeError(w, http.StatusBadRequest, "invalid_qty", "qty must be positive")
		}
		return
	}
	writeJSON(w, http.StatusOK, map[string]string{"status": "reserved"})
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, errorBody{Code: code, Message: message})
}
