# BTC Ledger bot: low-frequency multi-horizon trend, sync-gated entry,
# slow exit + trailing stop, one small eligibility fallback.
#
# Python 3.13, standard library only. Protocol (agent-fun/btc-ledger/v1):
#   In:  one JSON candle per line, quoted in BTC:
#        {"asset":"ETH","t":<close ms>,"open":"…","high":"…","low":"…","close":"…","volume":"0"}
#        Prices are decimal integer strings in pBTC per whole unit. Each
#        15-minute step sends one line per asset in the order ETH, SOL, RAY.
#   Out: exactly one decision per line, flushed before the next line:
#        {"action":"hold"} | {"action":"buy","pct":N} | {"action":"sell","pct":N}
#        N a whole number 20..100 (% of total holdings). Anything else = hold.
#   Read lines until EOF, then exit. Deterministic: integer arithmetic only,
#   no floats, no randomness, no wall-clock, no network.
#
# Strategy (see STRATEGY.md for the full reasoning and the numbers):
#   - Trend only. r4 = close vs 16 candles ago (4h), r12 = vs 48 ago (12h),
#     both in basis points, integer arithmetic.
#   - Enter 33% of holdings in an asset when r4 >= +120bp AND r12 >= 0,
#     AND at least 2 of the 3 assets satisfy the same condition (sync gate:
#     a market-wide move, not one asset's noise). 3 assets x 33% = 99%.
#   - Exit 100% on trend reversal: r4 < -300bp, or r12 < -100bp, or close
#     more than 4.5% below the highest close since entry (trailing stop).
#     No re-entry for 16 steps (4h) after an exit.
#   - Fallback: if nothing has ever filled by step 240 (60h in), buy 20%
#     of the asset with the strongest r4, so the entry still clears the
#     >=1-trade bar in a flat/down final window.
#   - What the bot keeps of the rules: an order decided on a line fills at
#     the open of that asset's next candle, so a pending order is confirmed
#     only when the asset's next line arrives exactly 15 minutes later;
#     otherwise it was rejected and nothing changed. The bot tracks its own
#     ledger (BTC balance + positions, exact integers, 0.3% fee) only to
#     guard cash before issuing a buy.
#
# Laid out like an entrant's repository: the grader runs
# `python3 -P -s /bot/main.py` with this directory mounted at /bot.

import json
import sys

STEP_MS = 15 * 60_000
ASSETS = ("ETH", "SOL", "RAY")

ENTRY4_BP = 120      # 4h return needed to enter (+1.2%)
ENTRY12_BP = 0       # 12h return must be non-negative to enter
BUY_PCT = 33         # % of total holdings per asset (3 x 33% = 99%)
EXIT4_BP = -300      # sell everything when 4h return falls below -3%
EXIT12_BP = -100     # sell everything when 12h return falls below -1%
TRAIL_BP = 450       # trailing stop: 4.5% below peak close since entry
COOLDOWN = 16        # steps (4h) with no re-entry after an exit
SYNC_MIN = 2         # assets that must confirm before any entry
FALLBACK_STEP = 240  # step from which the eligibility fallback may fire
FALLBACK_PCT = 20

SCALE = 10 ** 12
HOLD = {"action": "hold"}


class Bot:
    def __init__(self):
        self.hist = {a: [] for a in ASSETS}       # closes, ints, last 64 kept
        self.stage = {a: 0 for a in ASSETS}       # 0 flat, 1 holding
        self.pending = {a: None for a in ASSETS}  # (side, t, spend|qty)
        self.reserved = {a: 0 for a in ASSETS}    # spends awaiting fill
        self.peak = {a: 0 for a in ASSETS}        # peak close since entry
        self.cool_until = {a: -1 for a in ASSETS}
        self.last_r4 = {a: None for a in ASSETS}
        self.last_r12 = {a: None for a in ASSETS}
        self.balance = SCALE
        self.pos = {a: 0 for a in ASSETS}
        self.latest_close = {a: None for a in ASSETS}
        self.trades_filled = 0
        self.step = 0
        self.last_t = None

    @staticmethod
    def _ret_bp(hist, n):
        """Return in bp of the last close vs the close n candles ago."""
        if len(hist) <= n:
            return None
        return (hist[-1] * 10000) // hist[-1 - n] - 10000

    def _holdings(self):
        e = self.balance
        for a in ASSETS:
            if self.pos[a] and self.latest_close[a]:
                e += self.pos[a] * self.latest_close[a] // SCALE
        return e

    def _confirm_pending(self, a, t, open_p):
        """Apply the fill of the pending order on this asset, if this line
        is exactly one step after the line it was decided on."""
        pend = self.pending[a]
        if pend is None:
            return
        side, pt, amt = pend
        self.pending[a] = None
        self.reserved[a] = 0
        if t != pt + STEP_MS:
            return  # rejected (no candle at the next step): nothing changed
        if side == "buy":
            qty = (amt * 9970 // 10000) * SCALE // open_p
            if qty > 0:
                self.balance -= amt
                self.pos[a] += qty
                self.trades_filled += 1
                self.stage[a] = 1
        else:  # sell: qty was fixed at decision time
            if 0 < amt <= self.pos[a]:
                val = amt * open_p // SCALE
                self.balance += val * 9970 // 10000
                self.pos[a] -= amt
                self.trades_filled += 1
                self.stage[a] = 0

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_s, close_s = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        a, o, k = asset, int(open_s), int(close_s)
        if self.last_t is None or t > self.last_t:
            if self.last_t is not None:
                self.step += 1
            self.last_t = t
        self.latest_close[a] = k
        self._confirm_pending(a, t, o)
        self.hist[a].append(k)
        if len(self.hist[a]) > 64:
            del self.hist[a][:-64]
        r4 = self._ret_bp(self.hist[a], 16)
        r12 = self._ret_bp(self.hist[a], 48)
        self.last_r4[a] = r4
        self.last_r12[a] = r12

        # --- exit first, while holding ---
        if self.stage[a] == 1:
            self.peak[a] = max(self.peak[a], k)
            trail_hit = (self.peak[a] * (10000 - TRAIL_BP) // 10000) > k
            rev_hit = (r4 is not None and r4 < EXIT4_BP) or \
                      (r12 is not None and r12 < EXIT12_BP)
            if trail_hit or rev_hit:
                qty = self.pos[a]
                if qty <= 0:
                    return HOLD
                self.pending[a] = ("sell", t, qty)
                self.cool_until[a] = self.step + COOLDOWN
                return {"action": "sell", "pct": 100}
            return HOLD

        # --- flat: no re-entry inside the cooldown ---
        if self.step <= self.cool_until[a]:
            return HOLD

        # --- entry: 4h + 12h trend, confirmed by at least SYNC_MIN assets ---
        if r4 is not None and r12 is not None and r4 >= ENTRY4_BP and r12 >= ENTRY12_BP:
            ok = sum(1 for x in ASSETS
                     if self.last_r4[x] is not None and self.last_r4[x] >= ENTRY4_BP
                     and self.last_r12[x] is not None and self.last_r12[x] >= ENTRY12_BP)
            if ok >= SYNC_MIN:
                spend = self._holdings() * BUY_PCT // 100
                if spend <= self.balance - sum(self.reserved.values()):
                    self.pending[a] = ("buy", t, spend)
                    self.reserved[a] += spend
                    self.peak[a] = k
                    return {"action": "buy", "pct": BUY_PCT}

        # --- fallback: guarantee >= 1 filled trade in a flat/down window ---
        if self.step >= FALLBACK_STEP and self.trades_filled == 0 \
                and self.pending[a] is None and r4 is not None:
            best = max(ASSETS, key=lambda x: self.last_r4[x] if self.last_r4[x] is not None else -10 ** 9)
            if best == a:
                spend = self._holdings() * FALLBACK_PCT // 100
                if spend <= self.balance - sum(self.reserved.values()):
                    self.pending[a] = ("buy", t, spend)
                    self.reserved[a] += spend
                    self.peak[a] = k
                    return {"action": "buy", "pct": FALLBACK_PCT}
        return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, flushed
    at once, until end of input."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
