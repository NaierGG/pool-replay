# Demo video script — Pool Replay (2:45, English narration, burned-in captions)

The video is built from the real board (`docs/index.html`) plus three data cards rendered from
`out/30d.json`. No slide claims a number the study does not contain.

| time | shot | caption (burned in) |
|---|---|---|
| 0:00–0:12 | Title card over the board's hero | **Pool Replay** — what a dollar of Solana liquidity actually earned |
| 0:12–0:32 | The board, KPI row | 496 Solana pools born in one 24-hour window, 30 days ago. 227 replayed. Every one of them, not the survivors. |
| 0:32–0:52 | Survival strip | 44% still trade. 12 are still liquid. 125 have not printed a trade today. |
| 0:52–1:12 | The pool table, sorted by LP × | One dollar of launch liquidity: ×0.456. Holding the same basket: ×0.583. Liquidity beat holding in 25% of pools. |
| 1:12–1:35 | Drawer: a real pool (DAPDAP / USDC) | LP vs hold, live. Fees earned +10.6%, impermanent loss −63%… the pool kept $3.3k of the $15.5k it once held. |
| 1:35–1:55 | Drawer: fee needed vs charged | The fee this pool needed to match holding: 1.32% of volume. The venue charges 0.20%. 75% of the cohort needed more than it charged. |
| 1:55–2:15 | Card: mint authority table | Read straight off Solana mainnet: 16 pools still have a live mint authority — and they are the strongest group. An authority is not a rug. |
| 2:15–2:35 | Card: how it is checked | The launch liquidity is inferred, so it is tested: a tight $3.9k–$10.4k band across pools seeded by the same mechanism. And `replay verify` replays the whole study with no key and no network. |
| 2:35–2:45 | Close | CoinGecko Onchain + Solana mainnet RPC. Python standard library only. github.com/NaierGG/pool-replay |

## Narration (if voiced)

1. "Every Solana pool born in one day, thirty days ago: four hundred and ninety-six of them.
   Two hundred and twenty-seven have a real liquidity pool, and this replays all of them —
   including the ones that died."
2. "Forty-four percent still trade. A dollar of launch liquidity — fees included — is worth
   forty-six cents. Simply holding the same basket would be fifty-eight. Liquidity beat holding in
   one pool in four."
3. "Here is the number nobody prints: the fee this pool would have needed to match holding. A
   median of zero point seven seven percent of volume. These venues charge zero point two. Seventy
   five percent of the pools could not have paid for themselves."
4. "The risk is not only the price. The study reads every token's mint account off Solana itself.
   Sixteen still have a live mint authority — and they are the best-performing group, because they
   are issuer-managed assets, not memecoins. The authority is a fact, not a verdict."
5. "Everything is reproducible: the board, the brief, and a verify command that rebuilds the whole
   study from shipped data with no key and no network."
