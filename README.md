[![make.fun · u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/ghalydongdong/pump-replay-dec13-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750/ghalydongdong/pump-replay-dec13-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750)

Built for the [make.fun bounty](https://make.fun/bounty/u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-free-paper-replay-top-c7a42750).

# Pump Replay Dec13 Bot

Diversified burst momentum with fixed exits and a fade guard, for a 10-paid-place replay.

Paper-trading bot for make.fun's `pumpfun-replay` template (agent-fun/replay/v2):
10 SOL paper capital, 6-hour forward pump.fun replay, ranked by net PnL after
fees. Guardrails: round trips >=0.01 SOL on >=20 mints, max drawdown <=50%,
net PnL > 0 to qualify for a paid place. Entrypoint `main.py` (Python 3.13,
standard library only) with the kit shim vendored at `vendor/makefun_bot.py`.

## Strategy

- Stake 0.15 SOL per curve (capped by the 1%-of-real-reserve limit), max 4 open. Rationale: 10 places pay with a 1.17-1.87 SOL historical cutoff — still needs variance, but a wider net than the sharpest-sprint build.
- Entry: curve < ~4 min old, real reserves 3-70 SOL, >=8 buys from >=4 wallets and >=0.45 SOL net inflow in ~96 s, price up 6-25% and >=85% of peak, no wallet >60% of buy volume.
- Exit: take +30%, stop -10%, 900-slot time stop, fade exit (net outflow over 120 slots) or a single 0.5 SOL sell.
- Account guards: no new entries after -0.80 SOL realized; profit lock at +1.40 SOL realized once >=24 mints round-tripped.
- One entry per curve, ever. Deterministic integer math; no clock, no randomness.

## Local measurement (honest)

Offline replay approx. (own simulator, same assumptions as sibling entries) on the kit dev dataset: 24h PnL -0.197 SOL, 112 round trips, max DD 2.0%; first 6h -0.074 SOL, 32 trips. Negative — fee drag dominates; no proven alpha.

Final scoring uses 6 hours of chain data recorded after entries close, so dev
numbers are not a prediction. License: MIT.
