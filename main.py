#!/usr/bin/env python3
"""Replay-top bot: diversified burst momentum, fixed exits, fade guard.

Ten places pay here and the historical 10th-place cutoff is
1.17-1.87 SOL on 10 SOL, so this variant spreads wider than the
sharpest-sprint build but still sizes for variance: 0.15 SOL per
curve, up to 4 open, on a solid early burst (>=8 buys from >=4
wallets, >=0.45 SOL net inflow in ~96 seconds, price up 6-25% and
holding 85% of its peak, real reserves 3-70 SOL, curve under
~4 minutes old).

Exits are fixed and quick: take +30%, stop -10%, out after 900
slots, or immediately when flow fades (net outflow over the last
120 slots) or one sell of 0.5 SOL lands. Account guards: no new
entries after 0.80 SOL realized losses, and a profit lock at
+1.40 SOL realized once 24 mints have round-tripped (the guardrail
bar is 20). One entry per curve, ever.

Deterministic: no clock, no randomness, integer math only.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE = 150_000_000            # 0.15 SOL
MIN_STAKE = 30_000_000
MAX_OPEN = 4
BUY_SLIP, SELL_SLIP = 500, 10000
WINDOW = 240                   # ~96 s burst window
MAX_AGE = 600                  # enter within ~4 min of creation
NEED_BUYS, NEED_WALLETS = 8, 4
NEED_FLOW = 450_000_000        # 0.7 SOL net inflow
RISE_LO, RISE_HI = 600, 2500  # +6% .. +25%
PEAK_KEEP_BPS = 8500
TOP_SHARE_MAX = 6000
RES_LO, RES_HI = 3 * SOL, 70 * SOL
TAKE_BPS, STOP_BPS = 3000, 1000
HOLD_MAX = 900
FADE_SPAN, FADE_FLOW = 120, -100_000_000
DUMP = 500_000_000             # one 0.5 SOL sell = leave
LOSS_CAP = 800_000_000
PROFIT_LOCK = 1_400_000_000
LOCK_MIN_MINTS = 24


class Track:
    __slots__ = ("born", "tape", "done", "entry_slot")

    def __init__(self, born):
        self.born, self.tape, self.done, self.entry_slot = born, [], False, -1


TRACKS = {}
PENDING_BUY, PENDING_SELL = set(), set()
REALIZED = 0
CLOSED_MINTS = set()
COST = {}


def on_batch(state, batch):
    global REALIZED
    slot = state.slot
    for fill in batch["fills"]:
        mint = fill["mint"]
        if fill["side"] == "buy":
            PENDING_BUY.discard(mint)
            if fill["status"] == "filled":
                COST[mint] = int(fill["quote_lamports"])
                t = TRACKS.get(mint)
                if t is not None:
                    t.done, t.entry_slot = True, fill["slot"]
        else:
            PENDING_SELL.discard(mint)
            if fill["status"] == "filled":
                REALIZED += int(fill["quote_lamports"]) - COST.pop(mint, 0)
                CLOSED_MINTS.add(mint)
    live, seen = [], set()
    for e in batch["events"]:
        mint = e["mint"]
        if e["event"] == "CreateEvent":
            TRACKS.setdefault(mint, Track(e["slot"]))
        elif e["event"] == "TradeEvent":
            t = TRACKS.get(mint)
            if t is None:
                t = TRACKS[mint] = Track(e["slot"])
            t.tape.append((e["slot"], bool(e["is_buy"]), int(e["sol_amount"]),
                           e["user"], int(e["virtual_quote_reserves"]),
                           int(e["virtual_token_reserves"])))
            while t.tape and t.tape[0][0] <= slot - WINDOW:
                t.tape.pop(0)
            if mint not in seen:
                seen.add(mint)
                live.append(mint)
    orders = []
    limit = state.hello["caps"]["max_orders_per_batch"]
    for mint, hold in list(state.positions.items()):
        if len(orders) >= limit:
            return orders
        if mint in PENDING_SELL or hold.cost_lamports <= 0:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete or curve.virtual_token_reserves <= 0:
            continue
        value = hold.token_amount * curve.virtual_quote_reserves // curve.virtual_token_reserves
        gain_bps = value * 10000 // hold.cost_lamports - 10000
        t = TRACKS.get(mint)
        sell = gain_bps >= TAKE_BPS or gain_bps <= -STOP_BPS
        if t is not None and t.entry_slot >= 0 and slot - t.entry_slot > HOLD_MAX:
            sell = True
        if not sell and t is not None:
            fade = _read(t, slot, FADE_SPAN)
            if fade is not None and (fade["flow"] < FADE_FLOW
                                     or fade["worst_sell"] >= DUMP):
                sell = True
        if sell:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": hold.token_amount,
                           "max_slippage_bps": SELL_SLIP})
            PENDING_SELL.add(mint)
    if REALIZED <= -LOSS_CAP:
        return orders
    if REALIZED >= PROFIT_LOCK and len(CLOSED_MINTS) >= LOCK_MIN_MINTS:
        return orders
    room = min(MAX_OPEN, state.hello["caps"]["max_open_positions"]) \
        - state.committed_position_count()
    cash, tx = state.free_cash_lamports(), state.tx_fee_lamports()
    for mint in live:
        if room <= 0 or len(orders) >= limit:
            break
        t, curve = TRACKS[mint], state.curves.get(mint)
        if curve is None or curve.complete or t.done:
            continue
        if mint in state.positions or mint in PENDING_BUY:
            continue
        if slot - t.born > MAX_AGE:
            continue
        if not RES_LO <= curve.real_quote_reserves <= RES_HI:
            continue
        s = _read(t, slot, WINDOW)
        if s is None or s["flow"] < NEED_FLOW or s["buys"] < NEED_BUYS:
            continue
        if s["wallets"] < NEED_WALLETS or s["top"] > TOP_SHARE_MAX:
            continue
        rise, near = _bps(s["last"], s["first"]), _bps(s["last"], s["peak"])
        if rise is None or near is None:
            continue
        if not RISE_LO <= rise <= RISE_HI or near + 10000 < PEAK_KEEP_BPS:
            continue
        size = min(STAKE, state.max_buy_lamports(mint))
        if size < MIN_STAKE or cash < size + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": size,
                       "max_slippage_bps": BUY_SLIP})
        PENDING_BUY.add(mint)
        cash -= size + tx
        room -= 1
    return orders


def _bps(top, base):
    if top[1] <= 0 or base[1] <= 0 or base[0] <= 0:
        return None
    return top[0] * base[1] * 10000 // (top[1] * base[0]) - 10000


def _read(t, slot, span):
    fresh = [x for x in t.tape if x[0] > slot - span]
    if not fresh:
        return None
    flow = buys = buy_flow = worst_sell = 0
    per_wallet = {}
    peak = (0, 1)
    for _, is_buy, amount, user, num, den in fresh:
        if num * peak[1] > peak[0] * den:
            peak = (num, den)
        if is_buy:
            flow += amount
            buy_flow += amount
            buys += 1
            per_wallet[user] = per_wallet.get(user, 0) + amount
        else:
            flow -= amount
            worst_sell = max(worst_sell, amount)
    top = max(per_wallet.values()) * 10000 // buy_flow if buy_flow else 10000
    return {"flow": flow, "buys": buys, "wallets": len(per_wallet), "top": top,
            "worst_sell": worst_sell,
            "first": (fresh[0][4], fresh[0][5]),
            "last": (fresh[-1][4], fresh[-1][5]), "peak": peak}


if __name__ == "__main__":
    makefun_bot.run(on_batch)
