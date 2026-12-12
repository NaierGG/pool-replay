"""The study: build a birth cohort of Solana pools, replay every one of them, and aggregate.

A cohort is the whole point. Asking "how do Solana LPs do?" of today's pool list answers a
different question — today's list is the survivors. So the cohort is defined by *when the pool
was born*, and pools that have since died are still in it, with their dying.

The capture is deterministic: a birth window in hours (`720–744` = born on one UTC day, 30 days
before capture), every Dex that has a real LP, sorted by creation time so nothing is ranked by
current volume. The result is stored with its capture time and replayed offline afterwards.
"""

from __future__ import annotations

import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from . import model, policy
from .cg import CoinGecko, CoinGeckoError

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
CACHE = ROOT / "data" / "cache"


def utc(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def capture_cohort(client: CoinGecko, window: str, pol: dict) -> dict:
    """Every pool born inside one 24-hour window, page by page, in creation order.

    Sorted by `pool_created_at_desc` and filtered only by age and network: the ordering cannot
    prefer a pool because it is still trading today.
    """
    low, high = pol["windows"][window]
    rows: list[dict] = []
    page = 1
    while page <= pol["cohort_pages"]:
        payload = client.megafilter(
            {
                "networks": pol["network"],
                "pool_created_hour_min": low,
                "pool_created_hour_max": high,
                "sort": "pool_created_at_desc",
                "page": page,
            },
            label=f"megafilter {window} page {page}",
        )
        data = payload.data.get("data") or []
        for row in data:
            attributes = row.get("attributes") or {}
            dex = ((row.get("relationships") or {}).get("dex") or {}).get("data") or {}
            rows.append(
                {
                    "address": attributes.get("address"),
                    "name": attributes.get("name"),
                    "created_at": attributes.get("pool_created_at"),
                    "reserve_usd": _float(attributes.get("reserve_in_usd")),
                    "volume_24h_usd": _float((attributes.get("volume_usd") or {}).get("h24")),
                    "dex": dex.get("id"),
                    "base_token": ((row.get("relationships") or {}).get("base_token") or {}).get("data", {}).get("id"),
                    "quote_token": ((row.get("relationships") or {}).get("quote_token") or {}).get("data", {}).get("id"),
                    "fetched_at": payload.fetched_at,
                    "source": payload.source,
                }
            )
        if len(data) < 20:
            break
        page += 1
    return {"window": window, "age_hours": [low, high], "pools": rows}


def _float(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _parse_iso(value: str | None) -> int:
    if not value:
        return 0
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


def history(client: CoinGecko, address: str, pol: dict) -> tuple[list[model.Bar], str | None]:
    """Full hourly history, paging backwards while a page comes back full."""
    bars: list[model.Bar] = []
    before = None
    for _ in range(pol["ohlcv_pages"]):
        try:
            payload = client.ohlcv(pol["network"], address, "hour", limit=1000, before_timestamp=before)
        except CoinGeckoError as error:
            return bars, f"history error: {error.status or 'network'}"
        rows = ((payload.data.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        page_bars = model.parse_bars(rows)
        if not page_bars:
            break
        bars = page_bars + bars
        if len(rows) < 1000:
            break
        before = min(bar.ts for bar in page_bars)
    # De-duplicate on the bar timestamp, keeping the first occurrence.
    seen: set[int] = set()
    unique: list[model.Bar] = []
    for bar in sorted(bars, key=lambda b: b.ts):
        if bar.ts in seen:
            continue
        seen.add(bar.ts)
        unique.append(bar)
    return unique, None


def enrich_tokens(pools: list[dict], pol: dict, offline: bool = False) -> None:
    """One batched on-chain read per base token: both authorities and the token program.

    This is the Solana half of the risk picture. It is a read of the chain as it is *now*, not as
    it was at launch — a token that revoked its mint authority last week reads as revoked — so the
    study reports it as present state, never as a launch condition.
    """
    from .solana import RpcError, Solana

    mints = sorted({p["base_mint"] for p in pools if p.get("base_mint")})
    if not mints:
        return
    rpc = Solana(
        endpoint=pol.get("rpc_url") or "https://api.mainnet-beta.solana.com",
        cache_dir=ROOT / "data" / "rpc-cache",
        ttl=0,
        offline=offline,
    )
    states: dict = {}
    for start in range(0, len(mints), 100):
        batch = mints[start : start + 100]
        try:
            states.update(rpc.mint_accounts(batch))
        except RpcError as error:
            print(f"  on-chain read failed for {len(batch)} mints: {error}", flush=True)
    for pool in pools:
        mint = pool.get("base_mint")
        account = states.get(mint) if mint else None
        pool["base_mint"] = mint
        if account is None:
            pool["token"] = {"mint": mint, "mint_authority": "unread", "freeze_authority": "unread", "program": None}
            pool["mint_authority_state"] = "unread"
            continue
        pool["token"] = {
            "mint": mint,
            "mint_authority": "revoked" if account.mint_authority == "" else ("live" if account.mint_authority else "unread"),
            "freeze_authority": "revoked" if account.freeze_authority == "" else ("live" if account.freeze_authority else "unread"),
            "program": account.program,
        }
        pool["mint_authority_state"] = pool["token"]["mint_authority"]


def thin_record(row: dict, attributes: dict, dex: str | None, created_at: int, value_now: float, volume_24h: float, bars: list, now: int, pol: dict, note: str) -> dict:
    """A pool that cannot be given LP economics, but whose survival is still a fact.

    Dust (liquidity below the floor), a pool with too few priced bars, and a pool whose reserves
    are zero all belong in the cohort count: dropping them would drop exactly the deaths this
    study is about.
    """
    last_bar = bars[-1].ts if bars else created_at
    record = {
        "address": row.get("address"),
        "name": row.get("name") or attributes.get("name"),
        "dex": dex,
        "base_mint": None,
        "launch_value_usd": None,
        "value_usd": value_now,
        "peak_value_usd": None,
        "lp_x": None,
        "hold_x": None,
        "il_pct": None,
        "fee_growth_pct": None,
        "fee_usd": None,
        "fee_apr_pct": None,
        "breakeven_fee_pct": None,
        "volume_total_usd": sum(b.volume_usd for b in bars),
        "volume_24h_usd": volume_24h,
        "age_hours": max((now - created_at) / 3600.0, 0.0),
        "last_trade_age_hours": max((now - last_bar) / 3600.0, 0.0),
        "bars": len(bars),
        "exit_2pct_usd": model.exit_capacity(value_now),
        "days_of_volume": model.days_of_volume(value_now, volume_24h),
        "band": {},
        "cuts": {},
        "series": [],
        "links": {
            "geckoterminal": f"https://www.geckoterminal.com/solana/pools/{row.get('address')}",
            "solscan": f"https://solscan.io/account/{row.get('address')}",
        },
    }
    record["status"] = status(
        {"volume_24h_usd": volume_24h, "value_usd": value_now, "last_trade_age_hours": record["last_trade_age_hours"]},
        pol,
    )
    return record


def analyze_pool(client: CoinGecko, row: dict, pol: dict, now: int) -> tuple[dict | None, str | None]:
    """Replay one pool. Returns (record, exclusion reason).

    A pool that cannot carry LP economics — too few priced bars, dust liquidity, no reserve left —
    is recorded as a **thin** pool rather than dropped: its death is real and belongs in the
    survival count. Only a bonding-curve venue (no LP exists) or a failed call is excluded.
    """
    address = row.get("address")
    if not address:
        return None, "no address"
    bars, error = history(client, address, pol)
    if error:
        return None, error
    base_mint = None
    # The measured state: today's reserve, from the pool endpoint (the megafilter row is a
    # snapshot too, but the pool call is the same one a reader can check).
    try:
        payload = client.pool(pol["network"], address)
    except CoinGeckoError as pool_error:
        return None, f"pool info error: {pool_error.status or 'network'}"
    attributes = (payload.data.get("data") or {}).get("attributes") or {}
    value_now = _float(attributes.get("reserve_in_usd"))
    volume_24h = _float((attributes.get("volume_usd") or {}).get("h24"))
    dex = ((payload.data.get("data") or {}).get("relationships") or {}).get("dex", {}).get("data", {}).get("id") or row.get("dex")
    base_token = ((payload.data.get("data") or {}).get("relationships") or {}).get("base_token", {}).get("data", {}).get("id") or ""
    base_mint = base_token.split("_", 1)[1] if base_token.startswith("solana_") else None
    created_at = _parse_iso(attributes.get("pool_created_at") or row.get("created_at"))

    if len(bars) < pol["min_bars"]:
        return thin_record(row, attributes, dex, created_at, value_now, volume_24h, bars, now, pol,
                           f"fewer than {pol['min_bars']} priced bars"), None

    fee = policy.fee_rate(pol, dex or "")
    metrics = model.summarize(bars, value_now, fee, created_at, now) if value_now > 0 else {}
    if not metrics:
        return thin_record(row, attributes, dex, created_at, value_now, volume_24h, bars, now, pol,
                           "no reconstructable liquidity"), None
    if metrics["launch_value_usd"] < pol["min_launch_value_usd"]:
        return thin_record(row, attributes, dex, created_at, value_now, volume_24h, bars, now, pol,
                           "launch liquidity below the analysis floor"), None
    if metrics.get("truncated"):
        return thin_record(row, attributes, dex, created_at, value_now, volume_24h, bars, now, pol,
                           "traded volume implies more fees than the pool ever held"), None

    curve = model.reconstruct(bars, value_now, fee)
    step = max(1, len(curve.points) // 140)
    band = {}
    for label, rate in (("low", pol["fee_band"][0]), ("high", pol["fee_band"][1])):
        band_curve = model.reconstruct(bars, value_now, rate)
        band[label] = {
            "lp_x": model.lp_multiple(band_curve, metrics["price_now_usd"]),
            "fee_growth_pct": model.fee_growth(band_curve, metrics["price_now_usd"]),
            # past this rate the backward walk runs out of liquidity (the volume implies more fee
            # income than the pool ever held), so the multiple is not a number to print
            "truncated": band_curve.truncated,
        }

    return (
        {
            "address": address,
            "name": row.get("name") or attributes.get("name"),
            "dex": dex,
            "base_mint": base_mint,
            "network": pol["network"],
            "created_at": created_at,
            "created_at_iso": utc(created_at) if created_at else None,
            "fee_rate": fee,
            "econ": True,
            **metrics,
            "band": band,
            "status": status(metrics, pol),
            "series": model.series(curve, fee, every=step),
            "links": {
                "geckoterminal": f"https://www.geckoterminal.com/solana/pools/{address}",
                "solscan": f"https://solscan.io/account/{address}",
            },
        },
        None,
    )


def status(metrics: dict, pol: dict) -> str:
    """Four states, each one a fact about the pool's own trading:

    `liquid`  — holds at least the reserve floor and traded at least the volume floor today
    `trading` — traded today, below one of those floors
    `fading`  — no trade today, but a trade within the last week
    `dead`    — no trade printed in seven days
    """
    if metrics["volume_24h_usd"] > pol["alive_volume_usd_24h"]:
        return "liquid" if (
            metrics["value_usd"] >= pol["liquid_reserve_usd"]
            and metrics["volume_24h_usd"] >= pol["liquid_volume_usd_24h"]
        ) else "trading"
    if metrics["last_trade_age_hours"] <= 24 * 7:
        return "fading"
    return "dead"


def _median(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 4) if values else None


def _share(count: int, total: int) -> float:
    return round(count / total, 4) if total else 0.0


def aggregate(pools: list[dict], cohort: dict, pol: dict, excluded: list[dict]) -> dict:
    n = len(pools)
    econ = [p for p in pools if p.get("econ")]
    ne = len(econ)
    by_status: dict[str, int] = {}
    for pool in pools:
        by_status[pool["status"]] = by_status.get(pool["status"], 0) + 1

    lp_beats_hold = [p for p in econ if p["lp_x"] > p["hold_x"]]
    fees_cover_il = [p for p in econ if p["fee_growth_pct"] > -p["il_pct"]]
    losing = [p for p in econ if p["lp_x"] < 1.0]

    def table(key: str) -> list[dict]:
        groups: dict[str, list[dict]] = {}
        for pool in pools:
            groups.setdefault(str(pool.get(key)), []).append(pool)
        rows = []
        for name, group in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            group_econ = [p for p in group if p.get("econ")]
            rows.append(
                {
                    "label": name,
                    "n": len(group),
                    "alive_share": _share(sum(1 for p in group if p["status"] in ("liquid", "trading")), len(group)),
                    "median_lp_x": _median([p["lp_x"] for p in group_econ]),
                    "median_hold_x": _median([p["hold_x"] for p in group_econ]),
                    "lp_beats_hold_share": _share(sum(1 for p in group_econ if p["lp_x"] > p["hold_x"]), len(group_econ)),
                    "median_value_usd": _median([p["value_usd"] for p in group]),
                    "median_peak_usd": _median([p["peak_value_usd"] for p in group]),
                }
            )
        return rows

    def size_buckets() -> list[dict]:
        edges = [(0, 10_000, "<$10k"), (10_000, 50_000, "$10k–50k"), (50_000, 250_000, "$50k–250k"), (250_000, 1e15, "$250k+")]
        rows = []
        for low, high, label in edges:
            group = [p for p in econ if p["peak_value_usd"] is not None and low <= p["peak_value_usd"] < high]
            if not group:
                continue
            rows.append(
                {
                    "label": label,
                    "n": len(group),
                    "alive_share": _share(sum(1 for p in group if p["status"] in ("liquid", "trading")), len(group)),
                    "median_lp_x": _median([p["lp_x"] for p in group]),
                    "median_hold_x": _median([p["hold_x"] for p in group]),
                    "lp_beats_hold_share": _share(sum(1 for p in group if p["lp_x"] > p["hold_x"]), len(group)),
                    "median_breakeven_fee_pct": _median([p["breakeven_fee_pct"] for p in group]),
                }
            )
        return rows

    ranked = sorted(econ, key=lambda p: p["lp_x"])
    dead = [p for p in pools if p["status"] == "dead"]
    thin = [p for p in pools if not p.get("econ")]
    # The model check that matters: the inferred launch liquidity should look like the venue that
    # seeded it, not like noise from a walk that went wrong.
    seeded = sorted(p["launch_value_usd"] for p in econ if p["dex"] == "pumpswap")

    def quartile(values: list[float], fraction: float) -> float | None:
        if not values:
            return None
        return round(values[min(int(len(values) * fraction), len(values) - 1)], 2)

    return {
        "pool_count": n,
        "econ_count": ne,
        "thin_count": len(thin),
        "cohort_size": len(cohort["pools"]),
        "excluded_count": len(excluded),
        "status_counts": by_status,
        "alive_share": _share(by_status.get("liquid", 0) + by_status.get("trading", 0), n),
        "liquid_share": _share(by_status.get("liquid", 0), n),
        "lp_beats_hold_share": _share(len(lp_beats_hold), ne),
        "fees_cover_il_share": _share(len(fees_cover_il), ne),
        "lp_lost_money_share": _share(len(losing), ne),
        "median_lp_x": _median([p["lp_x"] for p in econ]),
        "median_hold_x": _median([p["hold_x"] for p in econ]),
        "median_il_pct": _median([p["il_pct"] for p in econ]),
        "median_fee_growth_pct": _median([p["fee_growth_pct"] for p in econ]),
        "median_breakeven_fee_pct": _median([p["breakeven_fee_pct"] for p in econ]),
        "median_fee_rate_pct": _median([p["fee_rate"] * 100 for p in econ]),
        "median_value_usd": _median([p["value_usd"] for p in pools]),
        "median_peak_usd": _median([p["peak_value_usd"] for p in econ]),
        "median_value_retained": _median([p["value_usd"] / p["peak_value_usd"] for p in econ if p["peak_value_usd"]]),
        "median_days_since_last_trade": _median([p["last_trade_age_hours"] / 24 for p in pools]),
        "dead_median_days_since_last_trade": _median([p["last_trade_age_hours"] / 24 for p in dead]),
        "median_volume_usd_24h": _median([p["volume_24h_usd"] for p in pools]),
        "thin_alive_share": _share(sum(1 for p in thin if p["status"] in ("liquid", "trading")), len(thin)),
        "by_dex": table("dex"),
        "by_mint_authority": table("mint_authority_state"),
        "by_size": size_buckets(),
        "best": [{"name": p["name"], "dex": p["dex"], "lp_x": p["lp_x"], "hold_x": p["hold_x"], "value_usd": p["value_usd"], "address": p["address"]} for p in ranked[-3:][::-1]],
        "worst": [{"name": p["name"], "dex": p["dex"], "lp_x": p["lp_x"], "hold_x": p["hold_x"], "value_usd": p["value_usd"], "address": p["address"]} for p in ranked[:3]],
        "fee_band": pol["fee_band"],
        "fee_band_share_low": _share(sum(1 for p in econ if p["band"]["low"]["lp_x"] > p["hold_x"]), ne),
        "fee_band_share_high": _share(sum(1 for p in econ if p["band"]["high"]["lp_x"] > p["hold_x"]), ne),
        "launch_median_usd": _median(seeded),
        "launch_q1_usd": quartile(seeded, 0.25),
        "launch_q3_usd": quartile(seeded, 0.75),
        "needed_more_than_charged_share": _share(
            sum(1 for p in econ if p["breakeven_fee_pct"] > p["fee_rate"] * 100), ne
        ),
    }


def run(client: CoinGecko, window: str = "30d", limit: int | None = None, pol: dict | None = None) -> dict:
    pol = pol or policy.load()
    started = int(time.time())
    cohort = capture_cohort(client, window, pol)
    excluded: list[dict] = []
    # Bonding-curve venues are dropped before any call: they have no LP to replay.
    candidates = []
    for row in cohort["pools"]:
        if row["dex"] in pol["excluded_dexes"]:
            excluded.append({"address": row["address"], "name": row["name"], "dex": row["dex"], "reason": "bonding curve, no LP"})
            continue
        candidates.append(row)
    if limit:
        # A deterministic slice: the cohort is in creation order, so the first N are the first N
        # pools of that day, not the ones with the most volume.
        candidates = candidates[:limit]

    pools: list[dict] = []
    for index, row in enumerate(candidates, 1):
        record, reason = analyze_pool(client, row, pol, started)
        if record:
            pools.append(record)
        else:
            excluded.append({"address": row.get("address"), "name": row.get("name"), "dex": row.get("dex"), "reason": reason})
        if index % 25 == 0:
            print(f"  replayed {index}/{len(candidates)} pools · kept {len(pools)}", flush=True)

    enrich_tokens(pools, pol, offline=client.offline)

    return {
        "window": window,
        "captured_at": started,
        "captured_at_iso": utc(started),
        "cohort": cohort,
        "excluded": excluded,
        "pools": pools,
        "study": aggregate(pools, cohort, pol, excluded),
        "policy": pol,
    }


def save(result: dict, name: str | None = None) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / (name or f"{result['window']}.json")
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def load_result(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def client(offline: bool = False) -> CoinGecko:
    import os

    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    tier = os.environ.get("COINGECKO_TIER", "analyst").strip() or "analyst"
    return CoinGecko(
        api_key=key or None,
        tier=tier,
        cache_dir=CACHE,
        offline=offline,
        min_interval=float(os.environ.get("COINGECKO_MIN_INTERVAL", "0") or 0) or None,
    )
