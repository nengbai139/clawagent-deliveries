package store

import (
	"context"
	"errors"
	"fmt"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"

	"example.com/ordersvc/migrations"
)

func openTestRepo(t *testing.T) *OrderRepo {
	t.Helper()
	dbPath := filepath.Join(t.TempDir(), "orders.db")
	db, err := Open(dbPath, 5000, 8)
	if err != nil {
		t.Fatalf("open sqlite: %v", err)
	}
	t.Cleanup(func() { _ = db.Close() })

	up, err := migrations.FS.ReadFile("0001_init.up.sql")
	if err != nil {
		t.Fatalf("read up migration: %v", err)
	}
	if _, err := db.Exec(string(up)); err != nil {
		t.Fatalf("apply up migration: %v", err)
	}
	return NewOrderRepo(db)
}

func TestCreateOrderDuplicateSequential(t *testing.T) {
	repo := openTestRepo(t)
	ctx := context.Background()
	in := CreateOrderInput{OrderNo: "ORD-STORE-0001", CustomerName: "虚构客户甲", AmountCents: 1999, Currency: "CNY"}

	first, err := repo.CreateOrder(ctx, in)
	if err != nil {
		t.Fatalf("first create: %v", err)
	}
	if first.ID == 0 || first.Status != StatusPending {
		t.Fatalf("unexpected created order: %+v", first)
	}

	if _, err := repo.CreateOrder(ctx, in); !errors.Is(err, ErrDuplicateOrderNo) {
		t.Fatalf("second create error = %v, want ErrDuplicateOrderNo", err)
	}

	var count int
	if err := repo.db.QueryRow(`SELECT COUNT(*) FROM orders WHERE order_no = ?`, in.OrderNo).Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 1 {
		t.Fatalf("rows for order_no = %d, want 1", count)
	}
}

func TestCreateOrderConcurrentUnique(t *testing.T) {
	repo := openTestRepo(t)
	ctx := context.Background()
	const workers = 20
	orderNo := "ORD-STORE-RACE-0001"

	var okCount, dupCount, otherCount atomic.Int64
	var wg sync.WaitGroup
	start := make(chan struct{})
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			_, err := repo.CreateOrder(ctx, CreateOrderInput{
				OrderNo:      orderNo,
				CustomerName: "虚构客户乙",
				AmountCents:  2599,
				Currency:     "CNY",
			})
			switch {
			case err == nil:
				okCount.Add(1)
			case errors.Is(err, ErrDuplicateOrderNo):
				dupCount.Add(1)
			default:
				otherCount.Add(1)
				t.Errorf("unexpected error: %v", err)
			}
		}()
	}
	close(start)
	wg.Wait()

	if okCount.Load() != 1 || dupCount.Load() != workers-1 || otherCount.Load() != 0 {
		t.Fatalf("ok=%d dup=%d other=%d, want ok=1 dup=%d other=0", okCount.Load(), dupCount.Load(), otherCount.Load(), workers-1)
	}

	var count int
	if err := repo.db.QueryRow(`SELECT COUNT(*) FROM orders WHERE order_no = ?`, orderNo).Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 1 {
		t.Fatalf("rows for order_no = %d, want 1", count)
	}
}

func TestCreateOrderValidation(t *testing.T) {
	repo := openTestRepo(t)
	ctx := context.Background()

	cases := []struct {
		name string
		in   CreateOrderInput
		want error
	}{
		{"empty order_no", CreateOrderInput{OrderNo: "  ", CustomerName: "虚构客户"}, ErrInvalidOrderNo},
		{"empty customer_name", CreateOrderInput{OrderNo: "ORD-V-0001", CustomerName: " "}, ErrInvalidCustomerName},
		{"negative amount", CreateOrderInput{OrderNo: "ORD-V-0002", CustomerName: "虚构客户", AmountCents: -1}, ErrInvalidAmount},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			if _, err := repo.CreateOrder(ctx, tc.in); !errors.Is(err, tc.want) {
				t.Fatalf("error = %v, want %v", err, tc.want)
			}
		})
	}

	var count int
	if err := repo.db.QueryRow(`SELECT COUNT(*) FROM orders`).Scan(&count); err != nil {
		t.Fatalf("count rows: %v", err)
	}
	if count != 0 {
		t.Fatalf("invalid requests persisted %d rows, want 0", count)
	}
}

func TestGetOrderNotFound(t *testing.T) {
	repo := openTestRepo(t)
	if _, err := repo.GetOrder(context.Background(), 999999); !errors.Is(err, ErrNotFound) {
		t.Fatalf("error = %v, want ErrNotFound", err)
	}
}

func ExampleOrderRepo_CreateOrder() {
	fmt.Println("see TestCreateOrderDuplicateSequential")
	// Output: see TestCreateOrderDuplicateSequential
}
