"""The economics of one liquidity pool, reconstructed from its own price and volume history.

The question this module answers is deliberately narrow, because a narrow question can be
answered exactly: *a dollar of this pool's liquidity, from the pool's birth to now — what did it
earn in fees, what did the price path cost it, and what would simply holding the same basket have
returned?*

Everything here is a closed-form consequence of two inputs the API gives us — the pool's price
path and its traded volume per bar — plus one assumption that is stated wherever a number from
this module appears: **the pool's liquidity is treated as closed** (no LP joins or leaves after
birth). On the venue that dominates this cohort, pump.fun's migrated pools, the LP tokens are
burned at migration, so closed is not an assumption there but the actual design.

The algebra
-----------
A full-range constant-product pool holding both sides at a price `p` has value

    V = 2 · L · sqrt(p)

where `L` is the pool's liquidity. Trading fees are added to the pool, which raises `L`; a price
move does not change `L`, it changes `V` through `sqrt(p)`. So:

* price-only ("impermanent loss") multiple from p0 to p1:  sqrt(r) / (0.5 + 0.5·r),  r = p1/p0
* fees raise L, and therefore the LP's value, in proportion:  V_now/V_launch = sqrt(r) · λ,
  where λ = L_now / L_launch ≥ 1 is the fee growth.

We do not know the pool's liquidity at birth (the API reports today's reserves, not history).
We get it by walking the history *backwards* from the measured state: undo each bar's price move
and each bar's fee, and read off what the pool must have been worth at its first bar. That makes
the reconstructed launch liquidity a *derived* quantity — the one number in the study that is
inferred rather than measured, and it is checked against the venue's known seeding in `docs/`.

The fee rate is an input. Dex fee schedules are published per venue, not per pool (the API's
`pool_fee_percentage` is null on these pools), so `policy.py` carries a default per Dex and every
result also carries a band. The break-even fee — the rate this pool would have needed to beat
holding — is computed from the same path, which makes the assumption inspectable rather than
load-bearing: if a pool's break-even fee is 1.9% and the venue charges 0.2%, no plausible fee
choice changes the answer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

EPS = 1e-12


@dataclass(frozen=True)
class Bar:
    """One OHLCV bar, in USD. `ts` is the bar's open time, seconds since epoch (UTC)."""

    ts: int
    close: float
    volume_usd: float


def parse_bars(ohlcv_list: list) -> list[Bar]:
    """GeckoTerminal's `[[ts, o, h, l, c, v], ...]` (newest first) into ascending bars.

    Bars with a non-positive close are dropped: a price of zero is missing data, not a price, and
    a zero would make every multiple in the study meaningless.
    """
    bars: list[Bar] = []
    for row in ohlcv_list or []:
        try:
            ts, close, vol = int(row[0]), float(row[4]), float(row[5])
        except (TypeError, ValueError, IndexError):
            continue
        if close <= 0:
            continue
        bars.append(Bar(ts=ts, close=close, volume_usd=max(vol, 0.0)))
    bars.sort(key=lambda b: b.ts)
    return bars


@dataclass
class LiquidityCurve:
    """The pool's value over its life, reconstructed backwards from today's measured reserves.

    `points` is ascending in time: (ts, price, pool_value_usd, liquidity).

    `truncated` says the walk ran out of liquidity: the fees implied by the traded volume are
    larger than the pool itself, so no initial reserve explains this pool's present state. That is
    a fact about the data (or about fees leaving the pool), not a number to print — the pool is
    reported as unreconcilable instead.
    """

    points: list[tuple[int, float, float, float]] = field(default_factory=list)
    truncated: bool = False

    @property
    def launch_value(self) -> float:
        return self.points[0][2] if self.points else 0.0

    @property
    def last_value(self) -> float:
        return self.points[-1][2] if self.points else 0.0

    @property
    def peak_value(self) -> float:
        return max((p[2] for p in self.points), default=0.0)


def reconstruct(bars: list[Bar], value_now: float, fee_rate: float) -> LiquidityCurve:
    """Walk the pool's history backwards from its measured state.

    The anchor is today's measured reserve valued at the last bar's own close, so the curve is
    internally consistent even for a pool that stopped trading weeks ago (its price cannot have
    moved since: nothing traded in it).

    At each bar, in reverse: remove the fee income that bar added to the pool (which raised
    liquidity), then read the pool's value at that bar's price with the remaining liquidity.
    """
    if not bars or value_now <= 0:
        return LiquidityCurve()
    price_now = bars[-1].close
    if price_now <= 0:
        return LiquidityCurve()
    liquidity = value_now / (2.0 * math.sqrt(price_now))
    points: list[tuple[int, float, float, float]] = []
    truncated = False
    for bar in reversed(bars):
        # Fees accrued during this bar, valued at the bar's own close.
        fee_usd = bar.volume_usd * fee_rate
        fee_liquidity = fee_usd / (2.0 * math.sqrt(bar.close))
        if fee_liquidity >= liquidity:
            # The volume implies more fee income than the pool has liquidity: the history cannot
            # be explained by this model, so it is flagged rather than forced to a number.
            truncated = True
            liquidity = EPS
        else:
            liquidity -= fee_liquidity
        points.append((bar.ts, bar.close, 2.0 * liquidity * math.sqrt(bar.close), liquidity))
    points.reverse()
    return LiquidityCurve(points=points, truncated=truncated)


def value_at(curve: LiquidityCurve, ts: int) -> float | None:
    """Pool value at the last bar at or before `ts` (used for the 24h and 7d cuts)."""
    value = None
    for point_ts, _, pool_value, _ in curve.points:
        if point_ts > ts:
            break
        value = pool_value
    return value


def price_at(curve: LiquidityCurve, ts: int) -> float | None:
    price = None
    for point_ts, point_price, _, _ in curve.points:
        if point_ts > ts:
            break
        price = point_price
    return price


def hold_multiple(price_launch: float, price_now: float) -> float:
    """A 50/50 basket left untouched: half the dollar in the token, half in the quote asset."""
    if price_launch <= 0:
        return 0.0
    return 0.5 + 0.5 * (price_now / price_launch)


def il_multiple(price_launch: float, price_now: float) -> float:
    """The pool's value multiple with no fees at all — pure impermanent loss."""
    if price_launch <= 0 or price_now <= 0:
        return 0.0
    return math.sqrt(price_now / price_launch)


def il_loss(price_launch: float, price_now: float) -> float:
    """Impermanent loss as a fraction of the hold value (negative when the LP lost)."""
    hold = hold_multiple(price_launch, price_now)
    if hold <= 0:
        return 0.0
    return il_multiple(price_launch, price_now) / hold - 1.0


def lp_multiple(curve: LiquidityCurve, price_now: float) -> float:
    """Per dollar of launch liquidity, the LP's value now: sqrt(r) · λ."""
    if curve.launch_value <= 0:
        return 0.0
    return curve.last_value / curve.launch_value


def fee_growth(curve: LiquidityCurve, price_now: float) -> float:
    """λ − 1: how much the fee income multiplied the LP's position, over and above the price path.

    λ = (LP multiple) / sqrt(r).  This is the fee yield the LP actually kept, independent of
    which way the price went — the number to compare against impermanent loss.
    """
    if curve.launch_value <= 0 or not curve.points:
        return 0.0
    price_launch = curve.points[0][1]
    if price_launch <= 0:
        return 0.0
    ratio = math.sqrt(price_now / price_launch)
    if ratio <= 0:
        return 0.0
    return lp_multiple(curve, price_now) / ratio - 1.0


def breakeven_fee(
    bars: list[Bar],
    value_now: float,
    price_now: float,
    price_launch: float,
    hi: float = 0.20,
) -> float:
    """The fee rate (as a fraction of volume) at which this pool's LP would exactly have matched
    simply holding the basket.

    Monotone in the fee rate, so bisection is enough. Returns `hi` when even a 20%-of-volume fee
    would not have been enough (the pool's price fell so far that no fee covers it) — an honest
    ceiling rather than a made-up number.
    """
    target = hold_multiple(price_launch, price_now)

    def lp_at(rate: float) -> float:
        curve = reconstruct(bars, value_now, rate)
        return lp_multiple(curve, price_now)

    if lp_at(hi) < target:
        return hi
    if lp_at(0.0) >= target:
        return 0.0
    lo = 0.0
    for _ in range(48):
        mid = (lo + hi) / 2.0
        if lp_at(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def exit_capacity(value_now: float, impact: float = 0.02) -> float:
    """Largest sale, in USD, the pool absorbs for roughly `impact` of price impact.

    For a constant-product pool the price impact of selling `S` into the quote reserve `R` is
    `S / (R + S)`; inverting at 2% gives ≈ 2.04% of R, and R is half the pool's value. Rounded to
    1% of pool value, which is the same figure the earlier screening work printed.
    """
    return max(value_now, 0.0) * impact / 2.0 * 1.02


def days_of_volume(value_now: float, volume_24h: float) -> float | None:
    """How many days of the pool's own current trading volume sit in the pool."""
    if volume_24h <= 0:
        return None
    return value_now / volume_24h


def summarize(
    bars: list[Bar],
    value_now: float,
    fee_rate: float,
    created_at: int,
    now: int,
) -> dict:
    """Every figure the study and the dashboard print for one pool."""
    curve = reconstruct(bars, value_now, fee_rate)
    if not curve.points:
        return {}
    price_now = curve.points[-1][1]
    price_launch = curve.points[0][1]
    value_launch = curve.launch_value
    lp_x = lp_multiple(curve, price_now)
    hold_x = hold_multiple(price_launch, price_now)
    il_x = il_multiple(price_launch, price_now)
    lam = fee_growth(curve, price_now)

    age_h = max((now - created_at) / 3600.0, 0.0)
    last_trade_age_h = max((now - bars[-1].ts) / 3600.0, 0.0)
    volume_total = sum(b.volume_usd for b in bars)
    volume_24h = sum(b.volume_usd for b in bars if b.ts >= now - 86400)
    fee_usd = volume_total * fee_rate

    cuts = {}
    for label, horizon_h in (("24h", 24), ("7d", 168), ("30d", 720)):
        ts = now - horizon_h * 3600
        price_then = price_at(curve, ts)
        value_then = value_at(curve, ts)
        if price_then and value_then and created_at <= ts:
            cuts[label] = {
                "lp_x": value_now / value_then,
                "hold_x": hold_multiple(price_then, price_now),
                "volume_usd": sum(b.volume_usd for b in bars if ts <= b.ts < now),
            }

    return {
        "truncated": curve.truncated,
        "launch_value_usd": value_launch,
        "value_usd": value_now,
        "peak_value_usd": curve.peak_value,
        "price_launch_usd": price_launch,
        "price_now_usd": price_now,
        "price_multiple": price_now / price_launch if price_launch else 0.0,
        "lp_x": lp_x,
        "hold_x": hold_x,
        "il_x": il_x,
        "il_pct": il_loss(price_launch, price_now),
        "fee_growth_pct": lam,
        "fee_usd": fee_usd,
        "fee_yield_pct": lam,  # λ−1 is the fee income per launch dollar, before IL
        "fee_apr_pct": (lam * 365.0 / (age_h / 24.0) * 100.0) if age_h >= 24 else None,
        "breakeven_fee_pct": breakeven_fee(bars, value_now, price_now, price_launch) * 100.0,
        "volume_total_usd": volume_total,
        "volume_24h_usd": volume_24h,
        "age_hours": age_h,
        "last_trade_age_hours": last_trade_age_h,
        "bars": len(bars),
        "first_bar_ts": bars[0].ts,
        "last_bar_ts": bars[-1].ts,
        "exit_2pct_usd": exit_capacity(value_now),
        "days_of_volume": days_of_volume(value_now, volume_24h),
        "cuts": cuts,
    }


def series(curve: LiquidityCurve, fee_rate: float, every: int = 1) -> list[dict]:
    """The per-bar series the dashboard draws, as per-dollar-of-launch-liquidity multiples."""
    if not curve.points:
        return []
    value_launch = curve.launch_value
    if value_launch <= 0:
        return []
    out = []
    for index, (ts, price, pool_value, _) in enumerate(curve.points):
        if index % every and index not in (0, len(curve.points) - 1):
            continue
        out.append(
            {
                "t": ts,
                "p": float(f"{price:.10g}"),
                "lp": round(pool_value / value_launch, 4),
                "hold": round(hold_multiple(curve.points[0][1], price), 4),
                "tvl": round(pool_value),
            }
        )
    return out
