// billing_svc 入口（拆分后的账单服务）。
//
// 启动：cd reference/billing_svc && go run ./cmd/server
// 环境变量：
//
//	BILLING_SVC_ADDR  监听地址，默认 :8082
//	BILLING_DB        SQLite 文件路径（只含 billing_accounts 表），默认 data/billing.db
package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"

	"membership.local/billing_svc/internal/router"
	"membership.local/billing_svc/internal/store"
)

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func main() {
	addr := env("BILLING_SVC_ADDR", ":8082")
	dbPath := env("BILLING_DB", "data/billing.db")
	if dir := filepath.Dir(dbPath); dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			log.Fatalf("mkdir %s: %v", dir, err)
		}
	}
	st, err := store.Open(dbPath)
	if err != nil {
		log.Fatalf("open db %s: %v", dbPath, err)
	}
	defer st.Close()

	srv := &http.Server{
		Addr:              addr,
		Handler:           router.New(st),
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		log.Printf("billing_svc listening on %s db=%s", addr, dbPath)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("listen: %v", err)
		}
	}()

	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	<-stop
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
}
