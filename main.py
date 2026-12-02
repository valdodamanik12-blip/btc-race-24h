"""Donchian breakout bot for make.fun btc-race-24h-20261201-1800 (bars-replay/v1).

Trades Coinbase Wrapped BTC (CBBTC) on 1-minute on-chain bars, long only, $1,000
paper money. One idea, kept deliberately slow because a full-size round trip
pays ~26-32 bps in fees, slippage and price impact: only a 2-hour breakout is
worth paying for.

Rules, all in integer price units (price_scale 5):
- Track every CBBTC close/high/low the harness sends.
- Enter (full cash) when the latest close breaks above the highest high of the
  previous 120 bars.
- Exit (sell the whole position) when the latest close breaks below the lowest
  low of the previous 120 bars, or when it falls 1.2% below the highest close
  of the previous 241 bars (trailing stop: insurance against a sharp reversal;
  it never fired on the dev window).
- No new entries in the final 120 bars: a breakout that late cannot earn back
  the ~30 bps round trip before the window's flatten, so it is skipped. Exits
  still run to the end.
- No orders during warm-up, and at most one order per batch.

Deterministic: pure function of the bars seen so far. No clock, no network,
no files, no randomness, no environment reads. Standard library only, plus
the kit's Python shim vendored byte-for-byte under vendor/.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
LOOKBACK = 120          # bars of channel history for entry and exit
TRAIL_BARS = 240        # bars of rolling peak for the trailing stop
TRAIL_BPS = 120         # 1.2% below the rolling peak
MAX_SLIP_BPS = 200      # generous: 1-minute moves rarely exceed 2%
WINDOW_BARS = 1440      # bars in the window; no new entries in the last LOOKBACK

_closes = []
_highs = []
_lows = []


def on_batch(state, batch):
    if state.warming_up:
        return []
    for bar in batch["bars"]:
        if bar["symbol"] == SYMBOL:
            _closes.append(int(bar["c"]))
            _highs.append(int(bar["h"]))
            _lows.append(int(bar["l"]))
    n = len(_closes)
    if n <= LOOKBACK:
        return []
    close = _closes[-1]
    hi = max(_highs[-LOOKBACK - 1:-1])
    lo = min(_lows[-LOOKBACK - 1:-1])
    pos = state.positions.get(SYMBOL)
    qty = pos.qty if pos is not None else 0
    if qty == 0:
        if close > hi and n <= WINDOW_BARS - LOOKBACK:
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": state.cash,
                     "max_slippage_bps": MAX_SLIP_BPS}]
        return []
    peak = max(_closes[-TRAIL_BARS - 1:])
    if close < lo or close * 10000 < peak * (10000 - TRAIL_BPS):
        return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                 "max_slippage_bps": MAX_SLIP_BPS}]
    return []


makefun_bars.run(on_batch)
