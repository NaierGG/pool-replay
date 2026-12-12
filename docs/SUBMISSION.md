# CoinGecko Long Tail — Trading & Financial Markets submission

## Form fields

**Project name**
```
Pool Replay
```

**One-liner**
```
Every Solana pool born in one 24-hour window, replayed from its own price and volume history — what a dollar of liquidity actually earned, what holding would have paid, and the fee it would have needed to win.
```

**Description**
```
Every LP dashboard shows today's fee APR on today's TVL. Today's TVL is the part that survived, so the
number flatters exactly the pools that need it least. Pool Replay asks the question an LP actually asks —
would providing liquidity here have beaten not providing it here — of a whole birth cohort at once.

The cohort: every Solana pool born in the 24 hours of 2026-11-11 15:46 → 2026-11-12 15:41 UTC that
CoinGecko still indexes — 496 of them. 269 sit on pump.fun bonding curves and have no LP, counted and
removed. 227 have a real pool and are replayed; pools that died are not dropped, they are the result.
86 of the 227 are dust with nothing left to price: they keep their survival facts and lose their
multiples.

For each pool: the measured reserve today, its hourly price and USD volume for its whole life, and the
base token's mint account read straight off Solana mainnet. From that, a full-range constant-product
position is valued as V = 2·L·√p, fees raise L, and the LP's value multiple is √(p₁/p₀)·λ. Holding the
same basket is 0.5 + 0.5·(p₁/p₀). Impermanent loss falls out of the price path alone. The pool's launch
liquidity is the one inferred quantity — reconstructed by walking each pool's history backwards from
the reserve measured at capture — and the break-even fee (the fee rate at which the LP would exactly
have matched holding) is solved per pool by bisection, which is how the fee assumption gets tested
rather than trusted.

What it found, on that cohort:
  · 44% still trade; 12 are still liquid; 125 have not printed a trade today; 2 have not in a week.
  · One dollar of launch liquidity is worth ×0.456 now, against ×0.583 for holding the basket.
    Liquidity beat holding in 25% of the pools that can be replayed.
  · 75% of the pools needed a fee higher than the venue charges to match holding — median 0.77% of
    volume against 0.20%. Fees are not what decides an LP's outcome; the price path and the pool's
    survival are.
  · The pools kept 30.3% of the liquidity they ever held.
  · Read off Solana: 16 of the 141 tokens still have a live mint authority, and those pools are the
    strongest group (median LP ×0.982, 88% still trading) — they are issuer-managed assets, not
    memecoins. An authority is not a verdict.

Every row prints the fee band (0.05%–1.00%), the exit size the pool absorbs at 2% impact, and the days
of its own volume it holds. The board is one self-contained HTML file; `python3 -m replay verify`
replays every pool that carries economics (141 of the 227) from shipped data with no API key and no
network, and matches the study figure for figure; the other 86 report why they have nothing to replay. Python standard library only.

Data provided by CoinGecko (Onchain / GeckoTerminal). Token state read from Solana mainnet RPC.
```

**GitHub**
```
https://github.com/NaierGG/pool-replay
```

**Live app / demo**
```
https://naiergg.github.io/pool-replay/            (GitHub Pages, /docs)
https://htmlpreview.github.io/?https://github.com/NaierGG/pool-replay/blob/main/docs/index.html   (before Pages)
```

**Video** — `docs/DEMO_SCRIPT.md`; 2:39, captions burned in. Unlisted on the channel (no public post).
```
https://youtu.be/IpYC78QJ1S8
```

**Track** — `Long Tail: Trading & Financial Markets with Coingecko Data`

---

## Requirement checklist

| requirement | state |
|---|---|
| works end to end, README is enough to run it | ✅ `verify` (no key, no network) → `export` → `serve`. The shipped board is the output of the shipped data |
| CoinGecko API is a core part | ✅ the birth cohort itself comes from `pools/megafilter` age window; every price, volume and reserve is CoinGecko |
| Solana used meaningfully | ✅ the cohort is Solana pools; every token's mint account is read over JSON-RPC (authorities, program, supply); every row links to Solscan |
| README has "How CoinGecko API is used" / "How Solana is used" | ✅ both, with an endpoint table |
| 2–4 screenshots | ✅ `screenshots/` |
| data attribution where shown | ✅ board footer, brief, drawer |
| demo video ≤3 min, public link | ✅ 2:39, unlisted YouTube — https://youtu.be/IpYC78QJ1S8 |
| no API key committed | ✅ `.gitignore`, `.env.example`, cache holds responses only |
| one project, one track | ✅ distinct repository, distinct question, no shared code with LongTail Radar |

## Why it can win this track

This track's lens is *are the numbers right, and is the risk handled*. Most entries show a metric;
this one shows what the metric costs. The three things a judge can check in a minute:

1. **`python3 -m replay verify`** — the whole study rebuilds offline and matches.
2. **The break-even fee** — a per-pool number computed from the pool's own path, so the one assumption
   in the model can be checked against it. 75% of pools needed more fee than exists.
3. **The model check** — inferred launch liquidity lands in a tight $3.9k–$10.4k band across pools
   seeded by the same mechanism, which is not what an invented number looks like.
