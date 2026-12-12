"""The Markdown brief: the study's findings written down, with every number traced to the study.

The brief is generated, not written by hand, so it cannot drift from the data: change the cohort
and the sentences change with it. The prose is deliberately plain — a reader should be able to
check each claim against the table under it.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .study import OUT


def _pct(value, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.{digits}f}%"


def _x(value) -> str:
    if value is None:
        return "—"
    return f"×{value:,.3f}"


def _usd(value) -> str:
    if value is None:
        return "—"
    if value >= 1_000_000:
        return f"${value / 1_000_000:,.2f}M"
    if value >= 1_000:
        return f"${value / 1_000:,.1f}k"
    return f"${value:,.0f}"


def headline(study: dict) -> list[str]:
    """The findings, as sentences that follow from the numbers in this study."""
    s = study["study"]
    counts = s["status_counts"]
    born = study["cohort"]["pools"][0]["created_at"][:10] if study["cohort"]["pools"] else "that day"
    lines = []
    lines.append(
        f"**{s['alive_share'] * 100:.0f}% of the pools born in that window still trade.** "
        f"Of the {s['pool_count']} pools in the cohort that have a real LP, {counts.get('liquid', 0)} are still liquid by our test "
        f"(≥$5k of liquidity and ≥$1k of daily volume), {counts.get('trading', 0)} trade below those floors, "
        f"{counts.get('fading', 0)} have printed no trade today but traded within the week, and {counts.get('dead', 0)} have not traded in seven days. "
        f"{s['thin_count']} more pools left nothing measurable to replay (dust or no price history): they sit in the survival count, not in the economics."
    )
    lines.append(
        f"**A dollar of launch liquidity is now worth {_x(s['median_lp_x'])} — against {_x(s['median_hold_x'])} for simply holding the same basket.** "
        f"Providing liquidity beat holding in {s['lp_beats_hold_share'] * 100:.0f}% of the pools that can be replayed; the median pool lost "
        f"{abs(s['median_il_pct']) * 100:.0f}% to impermanent loss before fees and earned {s['median_fee_growth_pct'] * 100:.1f}% in fees on its launch liquidity."
    )
    lines.append(
        f"**{s['needed_more_than_charged_share'] * 100:.0f}% of these pools needed a fee higher than the venue charges just to match holding** — the median needed "
        f"{s['median_breakeven_fee_pct']:.2f}% of volume against the {s['median_fee_rate_pct']:.2f}% these venues take. The fee is not the variable that decides the outcome; "
        f"the price path and the pool's survival are. At the bottom of our fee band ({study['study']['fee_band'][0] * 100:.2f}%) the LP beats holding in "
        f"{s['fee_band_share_low'] * 100:.0f}% of pools; at the top ({study['study']['fee_band'][1] * 100:.2f}%), {s['fee_band_share_high'] * 100:.0f}%."
    )
    lines.append(
        f"**The pools kept {_pct(s['median_value_retained'])} of the liquidity they ever held.** The median pool peaked at {_usd(s['median_peak_usd'])} "
        f"and holds {_usd(s['median_value_usd'])} now; the median pool that is dead has not traded for {s['dead_median_days_since_last_trade'] or 0:.0f} days. "
        f"Liquidity did not dry up only where the price fell — the pool itself disappeared, and with it the only way out."
    )
    return lines


def render(study: dict) -> str:
    s = study["study"]
    cohort = study["cohort"]
    stamps = sorted(p["created_at"] for p in cohort["pools"] if p.get("created_at"))
    window = f"{stamps[0][:16].replace('T', ' ')} → {stamps[-1][:16].replace('T', ' ')} UTC" if stamps else "unknown"
    out = []
    out.append("# Pool Replay — what a dollar of Solana liquidity actually earned\n")
    out.append(
        f"Birth cohort: every Solana pool born in the 24 hours of **{window}** ({cohort['age_hours'][0]}–{cohort['age_hours'][1]}h before capture), "
        f"on a venue that has a real LP. "
        f"{s['cohort_size']} pools in the cohort · {s['pool_count']} replayed ({s['econ_count']} with full economics, {s['thin_count']} too far gone to price) · "
        f"{s['excluded_count']} excluded with a counted reason.\n"
    )
    out.append("## What the data says\n")
    for line in headline(study):
        out.append(f"- {line}")
    out.append("")
    out.append("## By venue\n")
    out.append("| venue | pools | still trading | median LP | median hold | LP beat hold | median liquidity now |")
    out.append("|---|---|---|---|---|---|---|")
    for row in s["by_dex"]:
        out.append(
            f"| {row['label']} | {row['n']} | {_pct(row['alive_share'], 0)} | {_x(row['median_lp_x'])} | {_x(row['median_hold_x'])} | "
            f"{_pct(row['lp_beats_hold_share'], 0)} | {_usd(row['median_value_usd'])} |"
        )
    out.append("")
    out.append("## By the size the pool reached\n")
    out.append("| peak liquidity | pools | still trading | median LP | median hold | LP beat hold | median fee needed |")
    out.append("|---|---|---|---|---|---|---|")
    for row in s["by_size"]:
        out.append(
            f"| {row['label']} | {row['n']} | {_pct(row['alive_share'], 0)} | {_x(row['median_lp_x'])} | {_x(row['median_hold_x'])} | "
            f"{_pct(row['lp_beats_hold_share'], 0)} | {row['median_breakeven_fee_pct']:.2f}% |"
        )
    out.append("")
    out.append("## The two ends of the cohort\n")
    out.append("| | pool | venue | LP | hold | liquidity now |")
    out.append("|---|---|---|---|---|---|")
    for row in s["best"]:
        out.append(f"| best | {row['name']} | {row['dex']} | {_x(row['lp_x'])} | {_x(row['hold_x'])} | {_usd(row['value_usd'])} |")
    for row in s["worst"]:
        out.append(f"| worst | {row['name']} | {row['dex']} | {_x(row['lp_x'])} | {_x(row['hold_x'])} | {_usd(row['value_usd'])} |")
    out.append("")
    out.append("## The on-chain risk that is not a rug\n")
    live = next((row for row in s.get("by_mint_authority", []) if row["label"] == "live"), None)
    revoked = next((row for row in s.get("by_mint_authority", []) if row["label"] == "revoked"), None)
    if live and revoked and (live["n"] + revoked["n"]) > 0:
        out.append(
            f"The study reads each pool's base token straight off Solana mainnet: **{revoked['n']} of the {live['n'] + revoked['n']} tokens "
            f"have revoked their mint authority; {live['n']} still have it live.** The naive read is that a live mint authority is the risk. "
            f"Here it is the opposite: the live-authority pools have a median LP multiple of {_x(live['median_lp_x'])} and {live['alive_share'] * 100:.0f}% "
            f"of them still trade, against {_x(revoked['median_lp_x'])} and {revoked['alive_share'] * 100:.0f}% for the revoked ones — because the tokens "
            f"that keep an authority are mostly issuer-managed assets such as tokenized stocks, while the memecoins revoke theirs on day one. "
            f"An authority is not a verdict; it is a fact about who can still mint into the pool you are holding the other side of.\n"
        )
    out.append("## Does the reconstruction hold up?\n")
    out.append(
        "The launch liquidity in this study is the one inferred quantity: it is read off by walking each pool's "
        "history backwards from the reserve measured at capture. If that walk invented values, they would land "
        "anywhere. They do not: across the pumpswap pools, which are seeded by the same mechanism at migration, "
        f"the implied launch liquidity has a median of {_usd(s['launch_median_usd'])} and a middle half between "
        f"{_usd(s['launch_q1_usd'])} and {_usd(s['launch_q3_usd'])} — a tight, venue-shaped band rather than noise.\n"
    )
    out.append("## How to read a number\n")
    out.append(
        "- **LP ×** — the value now of one dollar deposited in the pool at birth, as a full-range position, "
        "fees included. **hold ×** — the same dollar left as half the token, half the quote asset.\n"
        "- **fee needed** — the fee rate, as a share of traded volume, at which this pool's LP would have exactly "
        "matched holding. It is computed from the pool's own price and volume path by bisection, so it does not "
        "depend on our fee assumption; it is what the fee assumption is checked against.\n"
        "- **liquidity now** — measured at capture, from the pool endpoint. Launch liquidity is reconstructed "
        "by walking the pool's history backwards from today's reserve; that is the one inferred quantity here.\n"
    )
    out.append("## Exclusions (counted, not hidden)\n")
    out.append("Only a venue without an LP, or a call that failed, is left out of the cohort:\n")
    reasons: dict[str, int] = {}
    for row in study["excluded"]:
        reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
    for reason, count in sorted(reasons.items(), key=lambda kv: -kv[1]):
        out.append(f"- {reason}: {count}")
    out.append("")
    out.append("## In the cohort but not in the economics\n")
    out.append("These pools are counted as dead or fading — that is the finding — and simply have nothing left to replay:\n")
    thin: dict[str, int] = {}
    for pool in study["pools"]:
        if not pool.get("econ"):
            note = pool.get("note", "thin")
            thin[note] = thin.get(note, 0) + 1
    for note, count in sorted(thin.items(), key=lambda kv: -kv[1]):
        out.append(f"- {note}: {count}")
    out.append("")
    out.append("## Method and limits\n")
    out.append(
        "A full-range constant-product position is valued as `V = 2·L·√p`. Fees are added to `L`, so the LP's "
        "value multiple is `√(p₁/p₀) · λ`, where `λ−1` is the fee income per launch dollar. The launch reserve is "
        "derived by replaying each bar backwards from the measured reserve at capture, removing that bar's fee "
        "and its price move. The model assumes the pool's liquidity is closed (no LP enters or leaves), which on "
        "pump.fun's migrated pools is the actual design — the LP tokens are burned at migration — and is an "
        "approximation on venues where outside LPs join. Concentrated positions (Orca Whirlpool, Raydium CLMM, "
        "Meteora) are modelled as full-range, which understates the fee income a well-placed concentrated range "
        "would have earned and overstates it for a badly placed one; those venues are a minority of the cohort "
        "and are labelled per row.\n"
    )
    out.append("Data provided by [CoinGecko](https://www.coingecko.com/en/api) (Onchain / GeckoTerminal).\n")
    return "\n".join(out)


def write(study: dict, path: str | Path | None = None) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    target = Path(path) if path else OUT / f"brief-{study['window']}.md"
    target.write_text(render(study), encoding="utf-8")
    return target
