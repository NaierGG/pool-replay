"""Every threshold, window, fee assumption and label the study uses, in one place.

Nothing in `model.py` or `study.py` hard-codes a number that a reader might want to disagree
with; they all live here (and can be overridden with `config/policy.json`).
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULTS: dict = {
    "network": "solana",
    # Pools on a bonding curve are not liquidity pools: no LP exists until the token migrates, so
    # they are outside the question this study asks. Every other venue in the cohort has a pool.
    "excluded_dexes": ["pump-fun", "meteora-dbc", "moonshot", "letsbonk-fun", "boop-fun", "believe"],
    "windows": {
        # label -> (min pool age in hours, max pool age in hours) at capture time
        "30d": (720, 744),
        "7d": (168, 192),
    },
    # LP fee as a fraction of traded volume, per Dex, for the default run. `pool_fee_percentage`
    # is null on these pools, so this is a published schedule, not a measurement; the break-even
    # fee computed per pool is what the reader should compare it against.
    "fee_rates": {
        "pumpswap": 0.0020,
        "raydium": 0.0022,
        "raydium-clmm": 0.0025,
        "raydium-launchlab": 0.0025,
        "orca": 0.0030,
        "meteora": 0.0025,
        "meteora-damm-v2": 0.0025,
        "fluxbeam": 0.0025,
        "default": 0.0025,
    },
    # The band every result is also reported in, so a reader can see whether the fee choice
    # changes the conclusion.
    "fee_band": [0.0005, 0.0100],
    # A pool counts as trading if any volume printed in the last 24 hours at capture time.
    "alive_volume_usd_24h": 0.0,
    # A pool counts as liquid if it still holds this much and still trades this much.
    "liquid_reserve_usd": 5000.0,
    "liquid_volume_usd_24h": 1000.0,
    # Analysis floor: below this the reconstruction says more about dust than about economics.
    "min_bars": 3,
    "min_launch_value_usd": 50.0,
    # Page limit when a pool has more bars than one request returns.
    "ohlcv_pages": 6,
    "cohort_pages": 30,
}

PATH = Path(__file__).resolve().parent.parent / "config" / "policy.json"


def load() -> dict:
    policy = json.loads(json.dumps(DEFAULTS))
    if PATH.exists():
        try:
            overrides = json.loads(PATH.read_text(encoding="utf-8"))
        except ValueError:
            overrides = {}
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(policy.get(key), dict):
                policy[key].update(value)
            else:
                policy[key] = value
    return policy


def fee_rate(policy: dict, dex: str) -> float:
    return float(policy["fee_rates"].get(dex, policy["fee_rates"]["default"]))
