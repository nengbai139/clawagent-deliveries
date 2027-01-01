package main

import (
	"fmt"
	"os"
	"strings"

	"example.com/ordersvc/internal/config"
	"example.com/ordersvc/internal/store"
	"example.com/ordersvc/migrations"
)

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "usage: migrate up|down|seed")
		os.Exit(2)
	}
	action := os.Args[1]

	var file string
	switch action {
	case "up":
		file = "0001_init.up.sql"
	case "down":
		file = "0001_init.down.sql"
	case "seed":
		file = "seed.sql"
	default:
		fmt.Fprintf(os.Stderr, "unknown migrate action %q (want up|down|seed)\n", action)
		os.Exit(2)
	}

	cfg, err := config.FromEnv()
	if err != nil {
		fmt.Fprintln(os.Stderr, "invalid configuration:", err)
		os.Exit(2)
	}

	script, err := migrations.FS.ReadFile(file)
	if err != nil {
		fmt.Fprintf(os.Stderr, "read migration %s failed: %v\n", file, err)
		os.Exit(1)
	}

	db, err := store.Open(cfg.DBPath, cfg.BusyTimeoutMS, 1)
	if err != nil {
		fmt.Fprintln(os.Stderr, "open database failed:", err)
		os.Exit(1)
	}
	defer func() { _ = db.Close() }()

	if _, err := db.Exec(string(script)); err != nil {
		fmt.Fprintf(os.Stderr, "migrate %s failed: %v\n", action, err)
		os.Exit(1)
	}

	if strings.TrimSpace(string(script)) == "" {
		fmt.Printf("migrate %s: empty script (no-op)\n", action)
		return
	}
	fmt.Printf("migrate %s: ok (%s)\n", action, file)
}
