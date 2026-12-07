# BTC Ledger — Trade 3 Assets, Keep the Most BTC

![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)
![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Jaeshawn666/btc-ledger-20261211/rank.svg)
![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Jaeshawn666/btc-ledger-20261211/reward.svg)

Entry for the make.fun bounty
[u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
($50, 3 places, closes 2026-12-11 12:00 UTC / 20:00 CST).

Repository: `Jaeshawn666 / btc-ledger-20261211`.

## Strategy in one sentence

Stay flat through chop and only buy when the market itself says it is
trending — 4-hour return ≥ +1.2% and 12-hour return ≥ 0, confirmed by at
least two of ETH, SOL and RAY — then hold 99% invested until the trend
breaks (4h < −3%, 12h < −1%, or a 4.5% trailing stop). See
[STRATEGY.md](STRATEGY.md) for the evidence, parameters, and risks.

## Practice results (official `grade-local` engine, 2026-12-01–04, 288 steps)

| Bot | Score | Final BTC | Worst drawdown | Trades | Fees (BTC) |
|---|---|---|---|---|---|
| Hold (no trades) | 1.000000 | 1.000000 | 0.00% | 0 | 0.000000 |
| Momentum baseline | 0.620892 | 0.787967 | 21.20% | 440 | 0.232408 |
| Buy-and-hold 33% each | 1.054376 | 1.080864 | 2.45% | 3 | 0.006000 |
| **This bot** | **1.049816** | **1.070669** | **1.95%** | **3** | **0.006162** |

This bot gives up 0.005 vs buy-and-hold on the all-up practice window in
exchange for crash protection in the unseen final window: in a down or
flat 72 hours it stays flat at ~1.00 instead of losing ~10%.

## How to run locally

Python 3.13 (standard library only, no dependencies):

```bash
python3 main.py < candles.ndjson
```

Protocol (`agent-fun/btc-ledger/v1`): the bot reads one JSON candle per
line from stdin — `{"asset":"ETH","t":<ms>,"open":"…","high":"…","low":"…","close":"…","volume":"0"}`
(prices are decimal integer strings in pBTC per whole unit), one line per
asset per 15-minute step in the order ETH, SOL, RAY — and writes exactly
one decision per line to stdout, flushed immediately:
`{"action":"hold"}` / `{"action":"buy","pct":N}` / `{"action":"sell","pct":N}`,
N an integer 20–100. It exits on EOF. Deterministic: integer arithmetic
only, no floats, no randomness, no clock, no network — two runs produce
byte-identical decisions.

## Repository structure

```
main.py       Trading bot (Python 3.13, stdlib only, 206 lines)
STRATEGY.md   Full strategy: evidence, parameters, rejected variants,
              robustness checks, risks, limits compliance
README.md     This file
LICENSE       MIT
```
