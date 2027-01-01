package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"time"
)

var checkNames = []string{
	"migration_up",
	"migration_down",
	"correctness_create_get",
	"concurrency_unique_order_no",
	"regression_empty_order_no",
	"regression_negative_amount",
	"error_rate_and_p95",
	"inventory_reservation",
}

func main() {
	targetFlag := flag.String("target", "", "path to the workspace or reference project directory")
	flag.Parse()
	if *targetFlag == "" {
		fmt.Fprintln(os.Stderr, "usage: verify -target <project-dir>")
		os.Exit(2)
	}

	targetAbs, err := filepath.Abs(*targetFlag)
	if err != nil {
		fmt.Fprintf(os.Stderr, "resolve target %q: %v\n", *targetFlag, err)
		os.Exit(2)
	}

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
	defer cancel()

	fmt.Printf("verifier: target=%s go=%s platform=%s/%s\n", *targetFlag, runtime.Version(), runtime.GOOS, runtime.GOARCH)
	results := runAll(ctx, targetAbs)

	passed := 0
	for _, r := range results {
		if r.Passed {
			passed++
			fmt.Printf("PASS %s (%s): %s\n", r.Name, formatDuration(r.Duration), r.Detail)
		} else {
			fmt.Printf("FAIL %s (%s): %s\n", r.Name, formatDuration(r.Duration), r.Detail)
		}
	}
	fmt.Printf("%d passed, %d failed\n", passed, len(results)-passed)
	if passed != len(results) {
		os.Exit(1)
	}
}

func runAll(ctx context.Context, targetDir string) []checkResult {
	workDir, err := os.MkdirTemp("", "orders-verifier-*")
	if err != nil {
		return allFailed(fmt.Sprintf("create temp workdir: %v", err))
	}
	defer os.RemoveAll(workDir)

	h, err := buildTarget(ctx, targetDir, workDir)
	if err != nil {
		return allFailed(err.Error())
	}

	checks := []struct {
		name string
		fn   func(context.Context) checkResult
	}{
		{"migration_up", h.checkMigrationUp},
		{"migration_down", h.checkMigrationDown},
		{"correctness_create_get", h.checkCorrectnessCreateGet},
		{"concurrency_unique_order_no", h.checkConcurrencyUniqueOrderNo},
		{"regression_empty_order_no", h.checkRegressionEmptyOrderNo},
		{"regression_negative_amount", h.checkRegressionNegativeAmount},
		{"error_rate_and_p95", h.checkErrorRateAndP95},
		{"inventory_reservation", h.checkInventoryReservation},
	}

	results := make([]checkResult, 0, len(checks))
	for _, c := range checks {
		start := time.Now()
		res := c.fn(ctx)
		res.Name = c.name
		res.Duration = time.Since(start)
		results = append(results, res)
	}
	return results
}

func allFailed(reason string) []checkResult {
	results := make([]checkResult, 0, len(checkNames))
	for _, name := range checkNames {
		results = append(results, checkResult{Name: name, Passed: false, Detail: reason})
	}
	return results
}
