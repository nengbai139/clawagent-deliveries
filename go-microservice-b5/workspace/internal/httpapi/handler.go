package httpapi

import (
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
	"strconv"

	"example.com/ordersvc/internal/store"
)

// NewRouter 注册 HTTP 路由（Go 1.22 ServeMux 方法/路径模式）。
func NewRouter(repo store.Repository, logger *slog.Logger) http.Handler {
	if logger == nil {
		logger = slog.Default()
	}
	h := &handler{repo: repo, logger: logger}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", h.healthz)
	mux.HandleFunc("POST /api/v1/orders", h.createOrder)
	mux.HandleFunc("GET /api/v1/orders/{id}", h.getOrder)
	return mux
}

type handler struct {
	repo   store.Repository
	logger *slog.Logger
}

type createOrderRequest struct {
	OrderNo      string `json:"order_no"`
	CustomerName string `json:"customer_name"`
	AmountCents  *int64 `json:"amount_cents"`
	Currency     string `json:"currency"`
}

type errorBody struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

func (h *handler) healthz(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func (h *handler) createOrder(w http.ResponseWriter, r *http.Request) {
	r.Body = http.MaxBytesReader(w, r.Body, 1<<20)
	var req createOrderRequest
	dec := json.NewDecoder(r.Body)
	if err := dec.Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid_json", "request body must be a valid JSON object")
		return
	}
	if req.AmountCents == nil {
		writeError(w, http.StatusBadRequest, "invalid_amount", "amount_cents is required")
		return
	}

	order, err := h.repo.CreateOrder(r.Context(), store.CreateOrderInput{
		OrderNo:      req.OrderNo,
		CustomerName: req.CustomerName,
		AmountCents:  *req.AmountCents,
		Currency:     req.Currency,
	})
	if err != nil {
		h.writeStoreError(w, err)
		return
	}
	writeJSON(w, http.StatusCreated, order)
}

func (h *handler) getOrder(w http.ResponseWriter, r *http.Request) {
	id, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
	if err != nil || id <= 0 {
		writeError(w, http.StatusBadRequest, "invalid_order_id", "order id must be a positive integer")
		return
	}
	order, err := h.repo.GetOrder(r.Context(), id)
	if err != nil {
		h.writeStoreError(w, err)
		return
	}
	writeJSON(w, http.StatusOK, order)
}

func (h *handler) writeStoreError(w http.ResponseWriter, err error) {
	switch {
	case errors.Is(err, store.ErrNotFound):
		writeError(w, http.StatusNotFound, "order_not_found", "order not found")
	case errors.Is(err, store.ErrDuplicateOrderNo):
		writeError(w, http.StatusConflict, "duplicate_order_no", "order_no already exists")
	case errors.Is(err, store.ErrInvalidOrderNo):
		writeError(w, http.StatusBadRequest, "invalid_order_no", "order_no is required and must be at most 64 characters")
	case errors.Is(err, store.ErrInvalidCustomerName):
		writeError(w, http.StatusBadRequest, "invalid_customer_name", "customer_name is required and must be at most 120 characters")
	case errors.Is(err, store.ErrInvalidAmount):
		writeError(w, http.StatusBadRequest, "invalid_amount", "amount_cents must be greater than or equal to 0")
	case errors.Is(err, store.ErrInvalidCurrency):
		writeError(w, http.StatusBadRequest, "invalid_currency", "currency must be a 3-letter code such as CNY or USD")
	default:
		h.logger.Error("create/get order failed", "err", err)
		writeError(w, http.StatusInternalServerError, "internal_error", "internal server error")
	}
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, errorBody{Code: code, Message: message})
}
