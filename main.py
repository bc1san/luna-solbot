"""Diversified trend-following paper bot for make.fun's Hourly SOL/USDC challenge.

Strategy "wave-rider": a cross-asset momentum system. For each symbol in the 1h
universe it tracks an exponential-moving-average crossover and trades a
diversified basket so no single coin dominates the book. It never shorts, uses
only the caps the harness exposes and stays fully deterministic (no clock, no
random, no network): the same bar stream always yields the same order stream.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402  (agent-fun/bars-replay/v1 shim)

# --- tunable parameters (documented in STRATEGY.md) ---
FAST_N = 4          # fast EMAs err on the responsive side for 72 bars of history
SLOW_N = 12         # slow EMA filters one-off wicks
MAX_OPEN = 6        # never hold more than this many symbols at once
SLICE = 18          # % of the live equity aimed at each fresh buy (weight cap still applies)
SLIPPAGE_BPS = 200  # bound next-open moves, fees and AMM impact together
WARM_BARS = 2       # bars of a symbol's history required before it is eligible

# symbol -> list of integer closes, appended in arrival order per bar
_closes = {}
# symbol -> integer last notional requested for a buy (for readout only)
_last_buy = {}


def _ema(values, n):
    """Exponential moving average over integer closes, kept in float space."""
    if len(values) < 2:
        return float(values[0]) if values else 0.0
    k = 2.0 / (n + 1.0)
    e = float(values[0])
    for v in values[1:]:
        e = v * k + e * (1.0 - k)
    return e


def _append(state):
    for bar in state.latest.values():
        sym = bar["symbol"]
        c = int(bar["c"])
        h = _closes.setdefault(sym, [])
        if not h or h[-1] != c:
            h.append(c)


def on_batch(state, batch):
    """Decide the orders for the current bar.

    Rules:
      * Never trade during warm-up or on a symbol without enough history.
      * Buy a symbol when its fast EMA has just climbed above its slow EMA and
        we are under MAX_OPEN positions: one slice of equity, capped by the
        harness weight room and its minimum notional.
      * Sell the whole holding when the fast EMA drops back under the slow EMA.
    """
    if state.warming_up:
        return []

    _append(state)
    orders = []
    held = set(state.positions.keys())

    # harvest: close positions whose momentum has gone stale -> raises cash
    for sym in sorted(held):
        slist = _closes.get(sym, [])
        if len(slist) < SLOW_N:
            continue
        if _ema(slist, FAST_N) < _ema(slist, SLOW_N):
            pos = state.positions.get(sym)
            qty = pos.qty if pos is not None else 0
            if qty:
                orders.append({
                    "side": "sell",
                    "symbol": sym,
                    "qty": str(qty),  # asset units at qty_scale: the whole holding
                    "max_slippage_bps": SLIPPAGE_BPS,
                })

    # deploy: open fresh positions in ascending symbol order up to the cap.
    # count the holdings plus the buys this reply already decided, so the
    # position cap is never exceeded.
    universe = [s["symbol"] for s in state.hello["symbols"]]
    decided = set()
    for sym in universe:
        if sym in held:
            continue
        if len(orders) >= state.hello["caps"]["max_orders_per_bar"]:
            break
        if len(held) + len(decided) >= MAX_OPEN:
            break
        slist = _closes.get(sym, [])
        if len(slist) < SLOW_N + WARM_BARS:
            continue
        if _ema(slist, FAST_N) <= _ema(slist, SLOW_N):
            continue
        notional = int(state.equity * SLICE // 100)
        room = state.weight_room(sym)
        if notional > room:
            notional = room
        if notional < int(state.hello["fees"]["min_notional_quote_units"]):
            continue
        orders.append({
            "side": "buy",
            "symbol": sym,
            "notional_quote_units": str(notional),
            "max_slippage_bps": SLIPPAGE_BPS,
        })
        decided.add(sym)
        _last_buy[sym] = notional

    return orders


makefun_bars.run(on_batch)
