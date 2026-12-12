# Pool Replay — what a dollar of Solana liquidity actually earned

Birth cohort: every Solana pool born in the 24 hours of **2026-11-11 15:46 → 2026-11-12 15:41 UTC** (720–744h before capture), on a venue that has a real LP. 496 pools in the cohort · 227 replayed (141 with full economics, 86 too far gone to price) · 269 excluded with a counted reason.

## What the data says

- **44% of the pools born in that window still trade.** Of the 227 pools in the cohort that have a real LP, 12 are still liquid by our test (≥$5k of liquidity and ≥$1k of daily volume), 88 trade below those floors, 125 have printed no trade today but traded within the week, and 2 have not traded in seven days. 86 more pools left nothing measurable to replay (dust or no price history): they sit in the survival count, not in the economics.
- **A dollar of launch liquidity is now worth ×0.456 — against ×0.583 for simply holding the same basket.** Providing liquidity beat holding in 25% of the pools that can be replayed; the median pool lost 30% to impermanent loss before fees and earned 8.3% in fees on its launch liquidity.
- **75% of these pools needed a fee higher than the venue charges just to match holding** — the median needed 0.77% of volume against the 0.20% these venues take. The fee is not the variable that decides the outcome; the price path and the pool's survival are. At the bottom of our fee band (0.05%) the LP beats holding in 12% of pools; at the top (1.00%), 57%.
- **The pools kept 30.3% of the liquidity they ever held.** The median pool peaked at $9.3k and holds $1.3k now; the median pool that is dead has not traded for 7 days. Liquidity did not dry up only where the price fell — the pool itself disappeared, and with it the only way out.

## By venue

| venue | pools | still trading | median LP | median hold | LP beat hold | median liquidity now |
|---|---|---|---|---|---|---|
| pumpswap | 146 | 41% | ×0.292 | ×0.532 | 16% | $1.3k |
| raydium | 28 | 29% | ×0.688 | ×0.645 | 21% | $20 |
| meteora-damm-v2 | 18 | 50% | ×0.522 | ×0.638 | 17% | $753 |
| raydium-clmm | 10 | 100% | ×0.999 | ×0.999 | 100% | $831.9k |
| meteora | 8 | 75% | ×0.870 | ×0.872 | 50% | $1.8k |
| orca | 7 | 86% | ×0.973 | ×0.945 | 60% | $873 |
| raydium-launchlab | 5 | 0% | ×0.873 | ×0.876 | 33% | $22.9k |
| stonkfun | 4 | 25% | ×0.793 | ×0.807 | 0% | $1.8k |
| manifest | 1 | 0% | — | — | 0% | $0 |

## By the size the pool reached

| peak liquidity | pools | still trading | median LP | median hold | LP beat hold | median fee needed |
|---|---|---|---|---|---|---|
| <$10k | 74 | 42% | ×0.495 | ×0.599 | 28% | 0.76% |
| $10k–50k | 47 | 64% | ×0.350 | ×0.541 | 11% | 1.20% |
| $50k–250k | 11 | 91% | ×0.397 | ×0.564 | 18% | 0.52% |
| $250k+ | 9 | 89% | ×0.998 | ×0.998 | 78% | 0.17% |

## The two ends of the cohort

| | pool | venue | LP | hold | liquidity now |
|---|---|---|---|---|---|
| best | CHADx / USDC | raydium-clmm | ×5.175 | ×0.997 | $1.1k |
| best | RAXNAR / SOL | raydium | ×2.361 | ×3.264 | $17.9k |
| best | Petitioner / SOL | pumpswap | ×1.960 | ×2.406 | $21.2k |
| worst | Max / SOL | pumpswap | ×0.008 | ×0.500 | $1.1k |
| worst | XTO / SOL | pumpswap | ×0.012 | ×0.500 | $1.1k |
| worst | NATF / SOL | pumpswap | ×0.014 | ×0.500 | $1.1k |

## The on-chain risk that is not a rug

The study reads each pool's base token straight off Solana mainnet: **125 of the 141 tokens have revoked their mint authority; 16 still have it live.** The naive read is that a live mint authority is the risk. Here it is the opposite: the live-authority pools have a median LP multiple of ×0.982 and 88% of them still trade, against ×0.383 and 52% for the revoked ones — because the tokens that keep an authority are mostly issuer-managed assets such as tokenized stocks, while the memecoins revoke theirs on day one. An authority is not a verdict; it is a fact about who can still mint into the pool you are holding the other side of.

## Does the reconstruction hold up?

The launch liquidity in this study is the one inferred quantity: it is read off by walking each pool's history backwards from the reserve measured at capture. If that walk invented values, they would land anywhere. They do not: across the pumpswap pools, which are seeded by the same mechanism at migration, the implied launch liquidity has a median of $7.0k and a middle half between $3.9k and $10.4k — a tight, venue-shaped band rather than noise.

## How to read a number

- **LP ×** — the value now of one dollar deposited in the pool at birth, as a full-range position, fees included. **hold ×** — the same dollar left as half the token, half the quote asset.
- **fee needed** — the fee rate, as a share of traded volume, at which this pool's LP would have exactly matched holding. It is computed from the pool's own price and volume path by bisection, so it does not depend on our fee assumption; it is what the fee assumption is checked against.
- **liquidity now** — measured at capture, from the pool endpoint. Launch liquidity is reconstructed by walking the pool's history backwards from today's reserve; that is the one inferred quantity here.

## Exclusions (counted, not hidden)

Only a venue without an LP, or a call that failed, is left out of the cohort:

- bonding curve, no LP: 269

## In the cohort but not in the economics

These pools are counted as dead or fading — that is the finding — and simply have nothing left to replay:

- thin: 86

## Method and limits

A full-range constant-product position is valued as `V = 2·L·√p`. Fees are added to `L`, so the LP's value multiple is `√(p₁/p₀) · λ`, where `λ−1` is the fee income per launch dollar. The launch reserve is derived by replaying each bar backwards from the measured reserve at capture, removing that bar's fee and its price move. The model assumes the pool's liquidity is closed (no LP enters or leaves), which on pump.fun's migrated pools is the actual design — the LP tokens are burned at migration — and is an approximation on venues where outside LPs join. Concentrated positions (Orca Whirlpool, Raydium CLMM, Meteora) are modelled as full-range, which understates the fee income a well-placed concentrated range would have earned and overstates it for a badly placed one; those venues are a minority of the cohort and are labelled per row.

Data provided by [CoinGecko](https://www.coingecko.com/en/api) (Onchain / GeckoTerminal).
