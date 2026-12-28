# Moonz Forex Momentum

![make.fun bounty](https://make.fun/badge/predicted-forex-week-01.svg)
![rank](https://make.fun/badge/predicted-forex-week-01/moonz-ai/moonz-forex-momentum/rank.svg)
![reward](https://make.fun/badge/predicted-forex-week-01/moonz-ai/moonz-forex-momentum/reward.svg)

Entry for [Race a live forex bot on predicted.gg for a week](https://make.fun/bounty/predicted-forex-week-01) on make.fun.

Paper forex bot for **Moonz Forex Momentum** (`moonz-forex-momentum`):
https://predicted.gg/a/moonz-forex-momentum — no real money moves.

## Strategy

Leader framework (concentrated gross 4-5x, split lock +2%/-1%, bank and
flat) resized for MPPM(gamma=10):

- Pairs EUR/USD, GBP/USD, AUD/USD (MASSIVE_FX), momentum direction from
  Kraken 1h EMA12/26 + 4h momentum; mixed signal = no trade that pair.
- Gross cap 3.0x equity, 1.0x per pair, sliced into 4 orders of 25%
  equity each (per-order cap). One wave = up to 12 entry fills + exits,
  past the 10-fill minimum without forced trades.
- Daily lock +1.5% / stop -1.0% of day-start equity; flat 21:30 UTC
  (16:30 ET, before the 17:00 ET split). Cash is a position.
- Forex only; every race order tagged `mf1.<commit8>.<n>`. The single
  non-forex order is the far-below-touch BTC-USD bind in PREDICTED.json.

## Run

```bash
python3 main.py                      # intake: copy PREDICTED.json to /output
export CT_API_KEY=... COMMIT8=<8 hex of submitted commit>
python3 main.py --bind --confirm-paper
python3 main.py --live --confirm-paper
```

MIT — see LICENSE.
