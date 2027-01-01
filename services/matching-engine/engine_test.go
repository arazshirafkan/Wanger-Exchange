package main

import (
	"fmt"
	"sync"
	"sync/atomic"
	"testing"
)

func TestSubmitMatchesAtRestingPriceAndPreservesPartialRemainder(t *testing.T) {
	engine := &Engine{}
	resting, ok := engine.Submit(SubmitRequest{ID: "sell-1", Side: "sell", Price: 100, Quantity: 7})
	if !ok || resting.Order.Remaining != 7 { t.Fatalf("resting sell was not accepted: %+v, ok=%v", resting, ok) }
	result, ok := engine.Submit(SubmitRequest{ID: "buy-1", Side: "buy", Price: 120, Quantity: 3})
	if !ok { t.Fatal("buy order was rejected") }
	if len(result.Fills) != 1 { t.Fatalf("expected one fill, got %d", len(result.Fills)) }
	fill := result.Fills[0]
	if fill.Price != 100 || fill.Quantity != 3 || fill.BuyOrderID != "buy-1" || fill.SellOrderID != "sell-1" { t.Fatalf("unexpected fill: %+v", fill) }
	if len(engine.sells) != 1 || engine.sells[0].Remaining != 4 { t.Fatalf("expected four units to remain: %+v", engine.sells) }
	if result.Order.Remaining != 0 { t.Fatalf("incoming order should be fully filled: %+v", result.Order) }
}

func TestSubmitUsesPricePriorityThenFIFO(t *testing.T) {
	engine := &Engine{}
	for _, order := range []SubmitRequest{
		{ID: "sell-low-first", Side: "sell", Price: 100, Quantity: 1},
		{ID: "sell-high", Side: "sell", Price: 110, Quantity: 1},
		{ID: "sell-low-second", Side: "sell", Price: 100, Quantity: 1},
	} {
		if _, ok := engine.Submit(order); !ok { t.Fatalf("failed to add resting order %s", order.ID) }
	}
	result, ok := engine.Submit(SubmitRequest{ID: "buy-all", Side: "buy", Price: 120, Quantity: 3})
	if !ok { t.Fatal("buy order was rejected") }
	if len(result.Fills) != 3 { t.Fatalf("expected three fills, got %d", len(result.Fills)) }
	wantIDs := []string{"sell-low-first", "sell-low-second", "sell-high"}
	for i, want := range wantIDs {
		if result.Fills[i].SellOrderID != want { t.Fatalf("fill %d matched %q; want %q", i, result.Fills[i].SellOrderID, want) }
	}
	if result.Fills[0].Price != 100 || result.Fills[1].Price != 100 || result.Fills[2].Price != 110 { t.Fatalf("price priority violated: %+v", result.Fills) }
}

func TestSubmitRejectsInvalidOrdersWithoutMutatingBook(t *testing.T) {
	engine := &Engine{}
	cases := []SubmitRequest{
		{ID: "", Side: "buy", Price: 1, Quantity: 1},
		{ID: "bad-side", Side: "hold", Price: 1, Quantity: 1},
		{ID: "bad-price", Side: "buy", Price: 0, Quantity: 1},
		{ID: "bad-quantity", Side: "sell", Price: 1, Quantity: 0},
	}
	for _, tc := range cases { if _, ok := engine.Submit(tc); ok { t.Errorf("invalid order unexpectedly accepted: %+v", tc) } }
	if len(engine.buys) != 0 || len(engine.sells) != 0 { t.Fatalf("invalid requests mutated the book: buys=%d sells=%d", len(engine.buys), len(engine.sells)) }
}

func TestConcurrentSubmissionsAreRaceSafe(t *testing.T) {
	engine := &Engine{}
	const count = 500
	var wg sync.WaitGroup
	var accepted atomic.Int64
	errs := make(chan string, count)
	for i := 0; i < count; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			side := "buy"
			if i%2 == 1 { side = "sell" }
			req := SubmitRequest{ID: fmt.Sprintf("concurrent-%d", i), Side: side, Price: int64(100+i%5), Quantity: int64(1+i%3)}
			if _, ok := engine.Submit(req); !ok { errs <- req.ID; return }
			accepted.Add(1)
		}(i)
	}
	wg.Wait()
	close(errs)
	for id := range errs { t.Errorf("valid concurrent order rejected: %s", id) }
	if got := accepted.Load(); got != count { t.Fatalf("accepted %d orders; want %d", got, count) }
	if got := len(engine.buys)+len(engine.sells); got == 0 || got > count { t.Fatalf("unexpected final book size: %d", got) }
}
