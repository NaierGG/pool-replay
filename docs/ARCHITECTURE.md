# Architecture

Four steps, each a module with one job, and one rule: a figure that cannot be traced to a response
does not get printed.

```
megafilter ──▶ cohort ──▶ per pool ──▶ study ──▶ brief / board
 (study)       (rows)     replay        aggregates
                            │
              pool info ────┤ measured reserve (anchor)
              ohlcv/hour ───┤ price + volume path
              RPC mint ─────┘ token authorities
```

## 1. The cohort (`study.capture_cohort`)

The only input that decides what the study is about. `/onchain/pools/megafilter` with
`networks=solana`, an age window (`pool_created_hour_min=720`, `pool_created_hour_max=744`) and
`sort=pool_created_at_desc` returns every pool born inside one UTC day, in creation order.

Creation order matters: every other sort (volume, trending, reserve) ranks by what is alive now, and
a study of liquidity that only sees survivors is the study this one exists to avoid. Bonding-curve
venues are removed afterwards and counted — a pump.fun bonding curve has no LP, so it cannot answer
the question, but its removal is printed rather than hidden.

## 2. The capture (`study.analyze_pool`)

Per pool, three reads:

- `pools/{address}` — the measured state. `reserve_in_usd` is the anchor: the one figure the whole
  reconstruction is hung on, and one a reader can check on GeckoTerminal.
- `pools/{address}/ohlcv/hour` — the pool's own price and USD volume per bar, paged backwards with
  `before_timestamp` until a page comes back short.
- Solana RPC `getMultipleAccounts` on the base mint — batched 100 at a time, cached on disk.

A pool that cannot carry economics (dust, fewer than three priced bars, no reserve) becomes a
**thin record**: it keeps its survival facts and loses its multiples. It is not dropped, because the
pools that died fastest are exactly the ones a dropping rule would remove.

## 3. The model (`model.py`)

`V = 2·L·√p` for the pool, `0.5 + 0.5r` for holding. The curve is reconstructed backwards from the
anchor:

```
L_now = V_now / (2·√p_last)
for each bar, newest first:
    L -= fee_rate · volume_usd(bar) / (2·√close(bar))
    V(bar) = 2·L·√close(bar)
```

Three consequences fall out of it, and each is a number the board prints:

- `LP × = V_now / V_launch`
- `fee income = LP × / √r − 1` — the fee yield, independent of which way the price went
- `break-even fee` — bisection on the fee rate until `LP × = hold ×`

If the implied fee income ever exceeds the pool's own liquidity, the walk is out of its valid range
and the pool is reported as unreconcilable instead of being forced to a number.

## 4. The aggregates and the surfaces (`study.aggregate`, `brief.py`, `export.py`, `server.py`)

`aggregate` produces the survival counts, the medians, and the grouped tables (venue, peak size,
mint authority). `brief.py` turns them into prose that cannot drift from the numbers because it is
generated from them. `export.py` bakes the same data into one HTML file; `server.py` serves the same
renderer plus a JSON API.

## Why the fee band exists

`pool_fee_percentage` is null on these pools, so a published per-Dex schedule is used. Rather than
defend one number, every result carries a 0.05%–1.00% band, the break-even fee is computed from the
path (no fee assumption), and the headline states both shares. If the conclusion moved with the fee,
the band is where a reader would see it.
