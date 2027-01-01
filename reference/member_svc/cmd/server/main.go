// member_svc 入口（拆分后的会员资料服务）。
//
// 启动：cd reference/member_svc && go run ./cmd/server
// 环境变量：
//
//	MEMBER_SVC_ADDR   监听地址，默认 :8081
//	MEMBER_DB         SQLite 文件路径（只含 member_profiles 表），默认 data/member.db
//	BILLING_BASE_URL  billing_svc 地址，默认 http://127.0.0.1:8082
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

	"membership.local/member_svc/internal/billingclient"
	"membership.local/member_svc/internal/router"
	"membership.local/member_svc/internal/store"
)

func env(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func main() {
	addr := env("MEMBER_SVC_ADDR", ":8081")
	dbPath := env("MEMBER_DB", "data/member.db")
	billingURL := env("BILLING_BASE_URL", "http://127.0.0.1:8082")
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
		Handler:           router.New(st, billingclient.New(billingURL)),
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		log.Printf("member_svc listening on %s db=%s billing=%s", addr, dbPath, billingURL)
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
