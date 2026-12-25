# Strategy: wave-rider

Diversified cross-asset trend-following on the 1h bar universe. No shorts, no
leverage, no random or clock reads (deterministic: identical bar stream in,
identical order stream out).

## Parameters
- `FAST_N = 4`, `SLOW_N = 12` — fast/slow exponential moving averages.
- `MAX_OPEN = 6` — maximum concurrent positions (harness caps at 10).
- `SLICE = 18` — percent of live equity aimed at each fresh buy.
- `SLIPPAGE_BPS = 200` — slippage bound for every order.
- `WARM_BARS = 2` — extra bars of history before a symbol is eligible.

## Behaviour
- Skip every order while `state.warming_up`.
- On each scored bar, first liquidate any held symbol whose fast EMA has crossed
  back under its slow EMA (raises cash), then buy cheap slices of symbols whose
  fast EMA sits above the slow EMA — in ascending symbol order, up to the
  harness `max_orders_per_bar`, each slice capped by `weight_room()` and the
  `min_notional_quote_units` floor.
- Diversification across 6-7 symbols keeps any single adverse bar small, and the
  per-order slice keeps drawdown under the 25% guardrail.
- This is a participation entry: beating the buy-and-hold baseline on a trending
  window is genuinely hard for a crossover system, so the goal is a clean,
  deterministic, safe action log that meets every guardrail.
