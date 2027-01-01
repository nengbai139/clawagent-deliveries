package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	"example.com/ordersvc/internal/inventory"
)

// 库存服务默认初始库存（虚构，供演示服务间通信）。
var defaultStock = map[string]int{
	"SKU-DEFAULT": 10,
}

func main() {
	logger := slog.New(slog.NewTextHandler(os.Stderr, &slog.HandlerOptions{Level: slog.LevelInfo}))

	addr := env("INVENTORY_ADDR", "127.0.0.1:8081")

	stock := make(map[string]int, len(defaultStock))
	for k, v := range defaultStock {
		stock[k] = v
	}
	// 支持通过 INVENTORY_SKU_STOCK 覆盖（逗号分隔 sku=count 对）。
	if v := os.Getenv("INVENTORY_SKU_STOCK"); v != "" {
		for _, pair := range splitComma(v) {
			k, n, ok := splitEq(pair)
			if ok && n > 0 {
				stock[k] = n
			}
		}
	}

	store := inventory.New(stock)
	srv := &http.Server{
		Addr:              addr,
		Handler:           inventory.NewRouter(store, logger),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	errCh := make(chan error, 1)
	go func() {
		logger.Info("inventory server listening", "addr", addr)
		errCh <- srv.ListenAndServe()
	}()

	select {
	case err := <-errCh:
		if err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("server exited with error", "err", err)
			os.Exit(1)
		}
	case <-ctx.Done():
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		if err := srv.Shutdown(shutdownCtx); err != nil {
			logger.Error("graceful shutdown failed", "err", err)
			os.Exit(1)
		}
		if err := <-errCh; err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("server exited with error", "err", err)
			os.Exit(1)
		}
	}
}

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func splitComma(s string) []string {
	var out []string
	start := 0
	for i := 0; i <= len(s); i++ {
		if i == len(s) || s[i] == ',' {
			if i > start {
				out = append(out, s[start:i])
			}
			start = i + 1
		}
	}
	return out
}

func splitEq(s string) (string, int, bool) {
	for i := 0; i < len(s); i++ {
		if s[i] == '=' {
			n, err := strconv.Atoi(s[i+1:])
			return s[:i], n, err == nil
		}
	}
	return s, 0, false
}
