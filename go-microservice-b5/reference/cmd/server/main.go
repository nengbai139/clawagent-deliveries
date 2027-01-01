package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"example.com/ordersvc/internal/config"
	"example.com/ordersvc/internal/httpapi"
	"example.com/ordersvc/internal/inventoryclient"
	"example.com/ordersvc/internal/store"
)

func main() {
	logger := slog.New(slog.NewTextHandler(os.Stderr, &slog.HandlerOptions{Level: slog.LevelInfo}))

	cfg, err := config.FromEnv()
	if err != nil {
		logger.Error("invalid configuration", "err", err)
		os.Exit(1)
	}

	db, err := store.Open(cfg.DBPath, cfg.BusyTimeoutMS, cfg.MaxOpenConns)
	if err != nil {
		logger.Error("open database failed", "db_path", cfg.DBPath, "err", err)
		os.Exit(1)
	}
	defer func() { _ = db.Close() }()

	if err := store.EnsureOrdersTable(db); err != nil {
		logger.Error("database schema is not ready", "db_path", cfg.DBPath, "err", err)
		os.Exit(1)
	}

	repo := store.NewOrderRepo(db)
	inv := inventoryclient.New(cfg.InventoryURL)
	srv := &http.Server{
		Addr:              cfg.Addr,
		Handler:           httpapi.NewRouter(repo, logger, inv),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	errCh := make(chan error, 1)
	go func() {
		logger.Info("orders server listening", "addr", cfg.Addr, "db_path", cfg.DBPath)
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
