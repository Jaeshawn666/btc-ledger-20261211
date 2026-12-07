# STRATEGY.md — BTC Ledger bot: low-frequency multi-horizon trend

## What the bot does, in one paragraph

The bot stays flat through chop and only buys when the market itself says
it is trending: the 4-hour return is at least +1.2% **and** the 12-hour
return is non-negative, **and** at least two of ETH, SOL and RAY confirm at
the same time. It then buys 33% of total holdings in each asset (99%
invested) and holds until the trend breaks — 4-hour return below −3%, or
12-hour return below −1%, or a 4.5% trailing stop from the peak since entry
— at which point it sells everything. It trades at most a handful of times
per 72-hour window, because every trade pays 0.3% and the 15-minute noise
is larger than the fee.

## Why this shape (evidence from the practice window, 2026-12-01–04)

- **15 minutes is noise, 4–12 hours is signal.** 15-minute returns have
  lag-1 autocorrelation −0.13 (ETH) / −0.16 (SOL): after an up candle the
  next candle is *weaker*, not stronger — buying 15-minute momentum buys
  the top. The official momentum baseline does exactly that and scores
  **0.621** (440 trades, 0.232 BTC of fees). 4-hour returns average
  +0.38–0.58% with 56–62% positive; 12-hour returns +1.0–1.9% with
  57–64% positive.
- **The money is in rare bursts.** All three assets rose 7–10% in the
  practice window, but the first 48 hours were flat (ETH −0.16%/+0.40%,
  SOL −0.13%/−1.29%, RAY −1.61%/+0.56%) and almost the whole gain came on
  day 3 (ETH +9.67%, SOL +9.41%, RAY +11.73%). A bot that is flat for
  two days and invested for the burst beats a bot that churns.
- **The three assets move together** (15-minute return correlations
  ETH–SOL +0.78, SOL–RAY +0.60, ETH–RAY +0.49), so the decision that
  matters is *whether to be invested*, not *which coin*. The sync gate
  uses that: a single asset spiking is usually noise; two or three
  confirming together is a market move.
- **Fees punish frequency, not size.** One round trip on a 33% position
  costs ~0.2% of holdings. The momentum baseline's 440 trades cost 23%.

## Rules and parameters (all in `main.py`, integer arithmetic only)

| Parameter | Value | Meaning |
|---|---|---|
| `ENTRY4_BP` | 120 | Enter when 4h return ≥ +1.2% |
| `ENTRY12_BP` | 0 | …and 12h return ≥ 0% |
| `SYNC_MIN` | 2 | …and ≥ 2 of 3 assets confirm |
| `BUY_PCT` | 33 | Buy 33% of holdings per asset (99% total) |
| `EXIT4_BP` | −300 | Sell all when 4h return < −3% |
| `EXIT12_BP` | −100 | Sell all when 12h return < −1% |
| `TRAIL_BP` | 450 | Sell all 4.5% below peak close since entry |
| `COOLDOWN` | 16 steps | No re-entry for 4h after an exit |
| `FALLBACK_STEP` / `FALLBACK_PCT` | 240 / 20 | If nothing ever filled by step 240, buy 20% of the strongest-r4 asset (see below) |

Entry needs 48 closes of history (12h), so the bot cannot trade in the
first 12 hours of the window — by design; the first 12 hours of the
practice window earned ~nothing anyway.

## The fallback (why it exists)

At least one filled trade is required for any prize. In a flat or
down-trending final window the trend gate may never fire, which would
leave the entry prize-ineligible. From step 240 (60 hours in) the bot
buys 20% of the asset with the strongest 4-hour return. Measured cost of
this insurance on a chop-only window: about −1.5% of score (final 0.993
instead of 1.000). It never fired on the practice window.

## What was tried and rejected (with numbers)

- **Staged entry (20% on the 4h signal, +20% on a stronger 12h
  signal).** Scored 1.036–1.040 vs 1.050 single-shot: the second tranche
  pays another fee, enters later at higher prices, and adds chop
  exposure. A "top-up the strongest asset" variant scored 1.037. The
  minimum trade size (20% of holdings) makes staging expensive — three
  assets × two tranches already exceeds cash — so the entry is a single
  33% tranche per asset, and the *staging* is the confirmation ladder
  itself (4h, then 12h, then the sync gate).
- **Fast entry on the 3-hour return.** Fires on the same step as the 4h
  signal in the breakout (no gain) and fires falsely in chop at a
  slightly lower threshold (score 1.030). Dropped.
- **Tighter exits (4h < −0.8%/−1.8%, trailing stop 3%).** Each costs
  0.005–0.015 of score on practice: exits trigger on rally pullbacks and
  the bot re-buys higher. The wide exits (−3% / −1% / 4.5%) never fired
  on practice; they are crash insurance for the final window, not
  profit-taking.
- **Lower entry thresholds (4h +0.8%/+1.0%).** Chop then produces joint
  false entries (two assets' 4h returns exceed +1.1% together) and the
  score falls to 1.02–1.04. At +1.2%, chop produced *zero* joint
  confirmations in 192 steps, while the breakout still confirms on the
  same step as at +1.1% or +1.4% — the threshold sits in a clean gap.

## Practice results (official `grade-local` engine / exact-integer replay)

| Bot | Score | Final BTC | Worst drawdown | Trades | Fees (BTC) |
|---|---|---|---|---|---|
| Hold (no trades) | 1.000000 | 1.000000 | 0.00% | 0 | 0.000000 |
| Momentum baseline | 0.620892 | 0.787967 | 21.20% | 440 | 0.232408 |
| Buy-and-hold 33% each | 1.054376 | 1.080864 | 2.45% | 3 | 0.006000 |
| **This bot** | **1.049816** | **1.070669** | **1.95%** | **3** | **0.006162** |

Trades: buys of 33% in ETH, SOL and RAY at step 230 (the breakout, ~9.5h
into day 3), held to the end. No rejections. All three legs profitable
(ETH +0.0220, SOL +0.0228, RAY +0.0259 BTC net of fees).

Verified with the official Kit CLI (`makefun grade-local --driver
process`, Python 3.13.13): status `finished`, `valid: true`,
`ranked: true`, `trades_ok: true`, `compliant: true`, two runs reproduced
(`l1.reproduced: true`), action log sha256
`1d5c09c4b6b43d7d376d7e690a432b26d2ea8846f08b69991ca6436443be7943`.
`prize_eligible` is false only for packaging reasons
(`no_transcripts`, `cost_unpriced`) — no transcript bundle was passed,
as this task covers the bot only, not submission. Full output saved
alongside as `grade-local.json`.

Buy-and-hold scores 0.005 higher *on this window* because the whole
window trends up — it is near-optimal when the market only goes up. This
bot gives up that 0.005 to buy crash protection for the final window:
in a down or flat 72 hours buy-and-hold loses ~10% or churns, while
this bot stays flat at ~1.00 (minus at most the small fallback trade).

## Robustness (same bot, no re-fitting)

- **Chop-only window** (practice steps 0–191, fresh start): score
  **1.0000**, final 1.0000, drawdown 0.00%, **0 trades** — the bot does
  not bleed in chop. Segment attribution of the full run: chop −0.97%
  return / 1.48% drawdown in the earlier ungated variant; 0.00%/0.00%
  with the sync gate.
- **Breakout-only window** (practice steps 192–287, fresh start):
  score **1.0326**, final 1.0531, drawdown 1.95%, 3 trades — the bot
  captures the rally from a cold start with only 96 steps of history.
- **Threshold stability:** entry thresholds +1.2% and +1.3% give
  byte-identical decisions on practice; +1.4% enters one step later
  (score 1.046). The strategy does not hinge on a knife-edge value.
- **Determinism:** two runs on the practice window produce
  byte-identical decision logs (sha256 `c8d0a8570ae380be…`, 864 lines),
  exit code 0, zero stderr.

## Suitable market conditions, and risks

- **Best:** a 72-hour window with a clear directional burst after a flat
  stretch (like practice), or a sustained trend in either direction —
  the bot rides up-moves and sits out down-moves.
- **Worst:** a slow grind with no 4-hour move ever reaching +1.2%
  (fallback buys 20% late; score ≈ 0.99), or a whipsaw where the market
  breaks out +1.2% and immediately reverses more than 4.5% (the trailing
  stop caps the loss at roughly the stop distance on 99% invested).
- **Key risks:** (1) the final window is unseen — all thresholds are
  fitted on one 72-hour sample, so a regime where 4h/12h trends do not
  persist would hurt; the sync gate and wide exits are the mitigation.
  (2) All three assets are highly correlated, so the 99% position is
  effectively one bet on "crypto vs BTC goes up"; there is no
  diversification to hide behind. (3) If the rally starts in the first
  12 hours (before the 12h signal exists) the bot misses its first part.
- **What the bot does not do:** no leverage, no shorting (impossible in
  this protocol), no 15-minute signals, no use of high/low/volume (high
  and low are widened informational bounds, volume is always "0").

## Limits compliance

Standard library only; no network, no files, no clock, no randomness.
One decision per input line, flushed immediately; exits on EOF well
inside the 5-second limit. Runs in ~0.2 s on the 864-line practice
window (limit 300 s, 1 CPU, 512 MB). Two runs are byte-identical.
