// 重构前的单体 membership_svc 入口。
//
// 启动：cd workspace && go run ./cmd/server
// 环境变量：
//
//	MEMBERSHIP_ADDR  监听地址，默认 :8080
//	MEMBERSHIP_DB    SQLite 文件路径，默认 data/membership.db（不存在时用内嵌 schema + seed 初始化）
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

	"membership.local/membership_svc/fixtures"
	"membership.local/membership_svc/internal/router"
	"membership.local/membership_svc/internal/store"
)

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func main() {
	addr := env("MEMBERSHIP_ADDR", ":8080")
	dbPath := env("MEMBERSHIP_DB", "data/membership.db")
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
	if err := st.InitIfEmpty(context.Background(), fixtures.SchemaSQL, fixtures.SeedSQL); err != nil {
		log.Fatalf("init db %s: %v", dbPath, err)
	}

	srv := &http.Server{
		Addr:              addr,
		Handler:           router.New(st),
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		log.Printf("membership_svc listening on %s db=%s", addr, dbPath)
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
