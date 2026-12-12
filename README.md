# Pool Replay

**What a dollar of Solana liquidity actually earned.**

Every Solana pool born in one 24-hour window, replayed from its own price and volume history —
including the ones that died. For each pool: what a launch-time liquidity position is worth today,
what simply holding the same basket would be worth, the fee income in between, the fee rate the
pool would have needed to beat holding, and how much can still get out.

The question it answers is the one an LP actually faces: *would providing liquidity here have
beaten not providing liquidity here?* The usual dashboard answers a different question — today's
fee APR on today's TVL — and today's TVL is the part that survived.

| | |
|---|---|
| Live board | https://naiergg.github.io/pool-replay/ |
| Video | 2:39 walkthrough, YouTube (unlisted) — https://youtu.be/IpYC78QJ1S8 |
| Track | Long Tail: Trading & Financial Markets with CoinGecko Data |
| Cohort | 496 Solana pools born 2026-11-11 15:46 → 2026-11-12 15:41 UTC (every pool CoinGecko still indexes from that day) |
| Replayed | 227 pools (141 with full economics, 86 too far gone to price) · 269 bonding-curve venues excluded, counted |
| Live | https://naiergg.github.io/pool-replay/ |
| Runtime | Python 3.10+ standard library only. No dependencies, no build step |
| Data | CoinGecko API (Onchain / GeckoTerminal) + Solana mainnet JSON-RPC |

---

## The finding, in five numbers

| | |
|---|---|
| **44%** | of the pools born that day still print a trade. 12 are still liquid (≥$5k and ≥$1k/day), 88 trade below that, 125 have not traded today, 2 have not traded in a week. |
| **×0.456** | the value of one dollar of launch liquidity today. Holding the same basket: **×0.583**. |
| **25%** | of pools where liquidity beat holding. |
| **0.77%** | the fee of volume the median pool needed to match holding. These venues charge **0.20%** — and **75%** of the pools needed more than they charged. |
| **30.3%** | of the liquidity a pool ever held, still there. The median pool peaked at $9.3k and holds $1.3k now. |

The conclusion the data supports: on this cohort, fees are not what decides an LP's outcome — the
price path and the pool's survival are. The fee rate could be five times higher and liquidity would
still have lost to holding in most pools.

Two further findings that only the cohort view gives:

- **The dust is the point.** 86 of the 227 pools are below the analysis floor: dust, no priced
  history, or nothing left at all. They are counted as deaths, not dropped.
- **A live mint authority is not a rug.** Read straight off Solana mainnet, 16 of the 141 tokens
  still have their mint authority live — and those pools are the strongest group (median LP ×0.982,
  88% still trading) against ×0.383 and 52% for the revoked ones. The tokens that keep an authority
  are mostly issuer-managed assets (tokenized stocks), while the memecoins all revoke on day one.
  The authority is a fact about who can still mint into the pool, not a verdict.

---

## Quickstart

No API key, no network — the repository ships the captured responses the board was built from:

```bash
python3 -m replay verify                 # replay the cohort offline from data/cache (141 pools with economics; the 86 dust pools are counted, not replayed), compare to out/30d.json
python3 -m replay export                 # write docs/index.html (one self-contained file)
python3 -m replay serve --port 8788      # the board + JSON API at http://127.0.0.1:8788
```

Live capture with your own CoinGecko key:

```bash
cp .env.example .env                     # put your Analyst/Pro key in it
export COINGECKO_API_KEY=CG-...
python3 -m replay scan --window 30d      # capture a birth cohort and replay it
python3 -m replay pool "CHADx / USDC"    # one pool, in the terminal
```

`scan` writes `out/30d.json` (every pool, every figure, the series the board draws), `out/brief-30d.md`
(the findings as prose) and `docs/index.html` (the board as one file).

**Verified**: `python3 -m replay verify` re-analyses the shipped cohort from the shipped cache with
no network and no key, and matches `out/30d.json` figure for figure: 141 of 227 pools replay (the
other 86 are dust with no priced history to replay, and are reported as counted, not as failures),
0 mismatches. That is what makes the board a
result a judge can check rather than a screenshot.

### The board

`docs/index.html` is the whole thing in one file: the KPI row, the survival strip, every pool
(worst to best, filterable, sortable), and a drawer per pool with its LP-vs-hold curve, its
liquidity valley, the fee band, the break-even fee, and the on-chain state of its token.

### Screenshots

| | |
|---|---|
| ![The board](screenshots/01-board.png) | ![The cohort table](screenshots/02-pools.png) |
| ![Grouped by venue, size, mint authority](screenshots/03-groups.png) | ![One pool](screenshots/04-drawer.png) |

---

## How the model works

A full-range constant-product position holding both sides at price `p` is worth `V = 2·L·√p`.
A price move does not change `L`; a fee does. So:

- **LP multiple** = `√(p₁/p₀) · λ`, where `λ−1` is the fee income per launch dollar.
- **Hold multiple** = `0.5 + 0.5·(p₁/p₀)` — half the dollar in the token, half in the quote asset.
- **Impermanent loss** = `√(p₁/p₀) / (0.5 + 0.5·(p₁/p₀)) − 1`, which is a property of the price path
  alone and needs no fee assumption at all.

The pool's *current* reserve is measured (`reserve_in_usd` at capture). Its *launch* reserve is
inferred: walk each bar backwards, remove that bar's fee income (which had raised `L`) and read the
pool's value at the previous price. That is the one inferred quantity in the study, and it is
checked — see below.

**The break-even fee** is then the fee rate at which the LP multiple would have exactly equalled the
hold multiple, found by bisection on the same path. It is the number that makes the fee assumption
inspectable: if a pool needed 1.9% of volume to match holding and the venue charged 0.2%, no
plausible choice of fee changes the answer. Every row prints it next to the assumed fee, and every
result is also reported across a 0.05%–1.00% band.

**The model check.** The inferred launch liquidity should look like the venue that seeded it, not
like noise. Across the 93 pumpswap pools — all seeded by the same migration mechanism — the implied
launch liquidity has a median of $6,955 with a middle half between $3,924 and $10,369. A walk that
was inventing values would not produce that shape.

## How CoinGecko API is used

The cohort, every price, every volume figure, every reserve and every pool fact come from CoinGecko.
Without the pool search endpoint there is no way to name a *birth cohort* at all — every other pool
list is ranked by what is alive today.

| endpoint | what the product does with it |
|---|---|
| `GET /onchain/pools/megafilter` | **the cohort itself**: every pool on Solana whose age at capture is between 720 and 744 hours (`pool_created_hour_min/max`), sorted by `pool_created_at_desc` so no pool is preferred for still trading. Also the venue (`dexes`), reserve, 24h volume and creation time per pool |
| `GET /onchain/networks/solana/pools/{address}` | the measured state: today's `reserve_in_usd`, base token price, 24h volume, Dex and base token — the anchor the whole reconstruction hangs on |
| `GET /onchain/networks/solana/pools/{address}/ohlcv/hour` | the pool's own price and USD volume per hour, paged backwards with `before_timestamp` — the input to the LP multiple, the hold multiple, the fee income and the break-even fee |

Responses are cached with their URL and arrival time (`data/cache/`), so the shipped board replays
without a key. Cache keys ignore the API host, so a snapshot captured with an Analyst key replays on
the public tier.

## How Solana is used

1. **The pools are Solana's.** Every row is an on-chain AMM pool, keyed by its pool address; the
   cohort is built from Solana's launch activity, and the venues in it (pumpswap, raydium,
   raydium-clmm, orca, meteora) are Solana programs.
2. **The chain is read directly, not only through CoinGecko.** For every pool, `replay/solana.py`
   batches the base token's mint account over JSON-RPC `getMultipleAccounts` (jsonParsed, 100 mints
   per call) and reads: both authorities, the supply, and the owning token program — including
   Token-2022 mints, which can carry transfer fees and hooks that a full-range model cannot see.
3. **The result is used as risk, not decoration.** The board groups every pool by its on-chain mint
   authority, and that grouping is what produced the counter-intuitive finding above.
4. **Every row links to Solscan** so a reader can check any claim about a mint or a pool without
   trusting this repository.

No wallet is connected, no transaction is signed: the Solana integration is reads.

---

## Repository layout

```
replay/
  cg.py          CoinGecko client: tiers, pacing, on-disk cache, provenance ledger
  solana.py      Solana JSON-RPC: batched mint accounts, cached on disk
  model.py       the pool economics: reconstruction, multiples, break-even fee, exit capacity
  study.py       the cohort, the replay of every pool, the aggregates
  brief.py       the findings as Markdown
  export.py      one self-contained HTML file
  server.py      the board and its JSON API (stdlib http.server)
  cli.py         scan | verify | brief | export | serve | pool
  policy.py      every threshold, window, fee assumption in one place
web/index.html   the board (vanilla JS, no CDN)
config/policy.json  optional overrides for policy.py
data/cache/      the captured CoinGecko responses `verify` replays
data/rpc-cache/  the captured Solana RPC answers
out/             the study (30d.json), the brief, the board
docs/index.html  the exported board (GitHub Pages)
tests/           29 unit tests, no network
```

## Configuration

`config/policy.json` overrides any default in `replay/policy.py`: the birth windows, the excluded
bonding-curve venues, the per-Dex fee schedule, the fee band, the floors that define `liquid`, and
the page limits. `.env.example` lists the environment variables.

**Never commit a key.** `.gitignore` excludes `.env`; `data/cache/` holds responses, not
credentials, and no key is ever written into a response, a log, or the board.

## Tests

```bash
python3 -m unittest discover -s tests     # 29 tests, no network, ~0.01s
```

They pin the arithmetic a judge would check by hand: `√r` and `0.5+0.5r` at 4x and at ¼x, IL as the
ratio of the two, zero-volume reconstruction reproducing pure impermanent loss exactly, fees raising
`L` and the multiple together, `LP = IL · λ` holding to 9 decimal places, the break-even fee at a
flat price (0), at a collapse (the 20% ceiling), and growing with the fall; the four pool states;
and the rule that a thin pool counts for survival but not for economics.

## Limits, stated

- **The index is not the chain.** The cohort is every pool CoinGecko still indexes from that day
  (496). Pools the indexer has pruned are invisible, which biases each survival figure *upward*.
  Newer windows index far more pools (thousands a day), so the cohort size is a property of the
  indexer too.
- **Closed liquidity.** The reconstruction assumes no LP enters or leaves after birth. On pumpswap,
  where pump.fun burns the LP tokens at migration, that is the actual design; on venues where
  outside LPs join, a pool's real fee yield per dollar is lower than modelled.
- **Full-range only.** Orca Whirlpool, Raydium CLMM and Meteora positions are concentrated; modelled
  as full-range they would have earned less than a well-placed range and more than a badly placed
  one. Those rows are labelled by venue.
- **Fee schedule, not fee measurement.** `pool_fee_percentage` is null on these pools, so a published
  per-Dex schedule is used. The break-even fee per pool is what the reader should compare it with,
  and the band shows whether the choice matters.
- **Authorities are read today**, not at launch. A token that revoked last week reads as revoked.
- **No survivorship correction beyond the cohort.** The study includes the dead; it cannot resurrect
  what the indexer never saw.

## Attribution

Data provided by [CoinGecko](https://www.coingecko.com/en/api). On-chain data provided by
[GeckoTerminal](https://www.geckoterminal.com). Token state read from Solana mainnet RPC.
The board, the brief and every pool drawer carry this line next to the figures.

## What was built during the hackathon

Everything in this repository was written during the hackathon (2026-12-12/13). The author's
earlier project in this hackathon, LongTail Radar, screens the long tail for tradable tokens with a
different data pipeline and a different question; no code is shared between the two repositories and
neither is a re-skin of the other.

## License

MIT — see [LICENSE](LICENSE).
