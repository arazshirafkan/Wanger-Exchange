package main

import "testing"

func TestBuyMatchesRestingSellAtRestingPrice(t *testing.T) {
	engine := &Engine{}
	_, ok := engine.Submit(SubmitRequest{ID: "sell-1", Side: "sell", Price: 100, Quantity: 5})
	if !ok {
		t.Fatal("expected valid sell order")
	}
	result, ok := engine.Submit(SubmitRequest{ID: "buy-1", Side: "buy", Price: 110, Quantity: 3})
	if !ok {
		t.Fatal("expected valid buy order")
	}
	if len(result.Fills) != 1 {
		t.Fatalf("expected 1 fill, got %d", len(result.Fills))
	}
	if result.Fills[0].Price != 100 || result.Fills[0].Quantity != 3 {
		t.Fatalf("unexpected fill: %+v", result.Fills[0])
	}
	if result.BookOrders != 1 {
		t.Fatalf("expected one remaining book order, got %d", result.BookOrders)
	}
}

func TestRejectsInvalidOrder(t *testing.T) {
	engine := &Engine{}
	_, ok := engine.Submit(SubmitRequest{ID: "bad", Side: "buy", Price: 0, Quantity: 1})
	if ok {
		t.Fatal("expected invalid order to be rejected")
	}
}

func TestBestPriceIsMatchedFirst(t *testing.T) {
	engine := &Engine{}
	engine.Submit(SubmitRequest{ID: "sell-expensive", Side: "sell", Price: 105, Quantity: 1})
	engine.Submit(SubmitRequest{ID: "sell-cheap", Side: "sell", Price: 101, Quantity: 1})
	result, ok := engine.Submit(SubmitRequest{ID: "buy", Side: "buy", Price: 110, Quantity: 1})
	if !ok || len(result.Fills) != 1 || result.Fills[0].SellOrderID != "sell-cheap" {
		t.Fatalf("expected best ask to match first, got %+v", result)
	}
}
