package main

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"sort"
	"strings"
	"sync"
	"time"
)

type Order struct {
	ID        string `json:"id"`
	Side      string `json:"side"`
	Price     int64  `json:"price_minor"`
	Quantity  int64  `json:"quantity"`
	Remaining int64  `json:"remaining"`
}

type SubmitRequest struct {
	ID       string `json:"id"`
	Side     string `json:"side"`
	Price    int64  `json:"price_minor"`
	Quantity int64  `json:"quantity"`
}

type Fill struct {
	BuyOrderID  string `json:"buy_order_id"`
	SellOrderID string `json:"sell_order_id"`
	Price       int64  `json:"price_minor"`
	Quantity    int64  `json:"quantity"`
}

type SubmitResponse struct {
	Mode       string `json:"mode"`
	Order      Order  `json:"order"`
	Fills      []Fill `json:"fills"`
	BookOrders int    `json:"book_orders"`
}

type Engine struct {
	mu    sync.Mutex
	buys  []Order
	sells []Order
}

func (e *Engine) Submit(req SubmitRequest) (SubmitResponse, bool) {
	e.mu.Lock()
	defer e.mu.Unlock()

	if strings.TrimSpace(req.ID) == "" || req.Price <= 0 || req.Quantity <= 0 {
		return SubmitResponse{}, false
	}
	side := strings.ToLower(req.Side)
	if side != "buy" && side != "sell" {
		return SubmitResponse{}, false
	}
	incoming := Order{ID: req.ID, Side: side, Price: req.Price, Quantity: req.Quantity, Remaining: req.Quantity}
	fills := make([]Fill, 0)

	if side == "buy" {
		for i := 0; i < len(e.sells) && incoming.Remaining > 0; {
			resting := &e.sells[i]
			if resting.Price > incoming.Price {
				break
			}
			qty := min(incoming.Remaining, resting.Remaining)
			fills = append(fills, Fill{BuyOrderID: incoming.ID, SellOrderID: resting.ID, Price: resting.Price, Quantity: qty})
			incoming.Remaining -= qty
			resting.Remaining -= qty
			if resting.Remaining == 0 {
				e.sells = append(e.sells[:i], e.sells[i+1:]...)
			} else {
				i++
			}
		}
		if incoming.Remaining > 0 {
			e.buys = append(e.buys, incoming)
			sort.SliceStable(e.buys, func(i, j int) bool { return e.buys[i].Price > e.buys[j].Price })
		}
	} else {
		for i := 0; i < len(e.buys) && incoming.Remaining > 0; {
			resting := &e.buys[i]
			if resting.Price < incoming.Price {
				break
			}
			qty := min(incoming.Remaining, resting.Remaining)
			fills = append(fills, Fill{BuyOrderID: resting.ID, SellOrderID: incoming.ID, Price: resting.Price, Quantity: qty})
			incoming.Remaining -= qty
			resting.Remaining -= qty
			if resting.Remaining == 0 {
				e.buys = append(e.buys[:i], e.buys[i+1:]...)
			} else {
				i++
			}
		}
		if incoming.Remaining > 0 {
			e.sells = append(e.sells, incoming)
			sort.SliceStable(e.sells, func(i, j int) bool { return e.sells[i].Price < e.sells[j].Price })
		}
	}
	return SubmitResponse{Mode: "simulation", Order: incoming, Fills: fills, BookOrders: len(e.buys) + len(e.sells)}, true
}

func main() {
	if mode := strings.ToLower(os.Getenv("TRADING_MODE")); mode != "" && mode != "simulation" {
		log.Fatal("matching engine supports simulation mode only")
	}
	engine := &Engine{}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"status": "ok", "mode": "simulation"})
	})
	mux.HandleFunc("POST /v1/orders", func(w http.ResponseWriter, r *http.Request) {
		r.Body = http.MaxBytesReader(w, r.Body, 1<<20)
		var req SubmitRequest
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			http.Error(w, "invalid JSON request", http.StatusBadRequest)
			return
		}
		result, ok := engine.Submit(req)
		if !ok {
			http.Error(w, "invalid order: id, side, positive price and quantity are required", http.StatusUnprocessableEntity)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(result)
	})
	server := &http.Server{Addr: ":8081", Handler: mux, ReadHeaderTimeout: 5 * time.Second}
	log.Printf("sandbox matching engine listening on %s", server.Addr)
	log.Fatal(server.ListenAndServe())
}
