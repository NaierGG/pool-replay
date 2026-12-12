"""`python3 -m replay <command>` — capture a cohort, replay it, read the brief, open the board."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import brief as brief_mod
from . import export, policy, study


def cmd_scan(args: argparse.Namespace) -> int:
    client = study.client()
    pol = policy.load()
    result = study.run(client, window=args.window, limit=args.limit, pol=pol)
    path = study.save(result, args.out)
    print(f"cohort {result['study']['cohort_size']} pools · replayed {result['study']['pool_count']} · excluded {result['study']['excluded_count']}")
    s = result["study"]
    print(f"alive {s['alive_share']:.1%} · LP beat holding in {s['lp_beats_hold_share']:.1%} · median LP x{s['median_lp_x']} vs hold x{s['median_hold_x']}")
    print(f"written {path}")
    if not args.no_brief:
        print(brief_mod.write(result))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    """Replay the shipped cohort from the shipped cache with no network, and compare."""
    path = Path(args.file or study.OUT / "30d.json")
    stored = study.load_result(path)
    client = study.client(offline=True)
    pol = stored.get("policy") or policy.load()
    now = stored["captured_at"]
    mismatches = []
    checked = 0
    skipped = 0
    for record in stored["pools"]:
        if not record.get("econ") or not record.get("created_at_iso"):
            # dust, no priced history, or no reserve left: the pool keeps its survival facts in the
            # result and has no economics to replay. Counted here, not treated as a mismatch.
            skipped += 1
            continue
        row = {
            "address": record["address"],
            "name": record["name"],
            "dex": record["dex"],
            "created_at": record["created_at_iso"],
        }
        fresh, reason = study.analyze_pool(client, row, pol, now)
        if fresh is None:
            mismatches.append((record["address"], f"replay failed: {reason}"))
            continue
        checked += 1
        for key in ("lp_x", "hold_x", "launch_value_usd", "value_usd", "breakeven_fee_pct", "volume_total_usd", "bars"):
            a, b = round(float(record[key]), 6), round(float(fresh[key]), 6)
            if a != b:
                mismatches.append((record["address"], f"{key}: stored {a} vs replayed {b}"))
    print(f"replayed {checked}/{len(stored['pools'])} pools offline from data/cache "
          f"({skipped} with no replayable history, counted) · mismatches {len(mismatches)}")
    for address, detail in mismatches[:10]:
        print(f"  {address}: {detail}")
    return 0 if not mismatches else 1


def cmd_brief(args: argparse.Namespace) -> int:
    path = Path(args.file or study.OUT / "30d.json")
    print(brief_mod.write(study.load_result(path), args.out))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    path = Path(args.file or study.OUT / "30d.json")
    print(export.write(study.load_result(path), args.out))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from . import server

    path = Path(args.file or study.OUT / "30d.json")
    server.serve(study.load_result(path), host=args.host, port=args.port)
    return 0


def cmd_pool(args: argparse.Namespace) -> int:
    """One pool, in the terminal: the same numbers the drawer shows."""
    path = Path(args.file or study.OUT / "30d.json")
    stored = study.load_result(path)
    match = [p for p in stored["pools"] if p["address"] == args.address or (p["name"] or "").lower() == args.address.lower()]
    if not match:
        print(f"no pool {args.address} in {path} — run `python3 -m replay scan`)")
        return 1
    p = match[0]
    print(f"{p['name']}  ({p['dex']}, born {p['created_at_iso']})")
    print(f"  liquidity   ${p['launch_value_usd']:,.0f} at birth → ${p['value_usd']:,.0f} now (peak ${p['peak_value_usd']:,.0f})")
    print(f"  price       x{p['price_multiple']:.4g}")
    print(f"  LP          x{p['lp_x']:.4f}   holding the basket x{p['hold_x']:.4f}   IL {p['il_pct']:+.2%}")
    print(f"  fees        {p['fee_growth_pct']:+.2%} of the position (${p['fee_usd']:,.0f} on ${p['volume_total_usd']:,.0f} volume)")
    print(f"  fee needed to beat holding: {p['breakeven_fee_pct']:.3f}% of volume · this venue charges {p['fee_rate']*100:.3f}%")
    print(f"  exit        2% price impact absorbs ${p['exit_2pct_usd']:,.0f} · 24h volume ${p['volume_24h_usd']:,.0f} ({p['days_of_volume'] if p['days_of_volume'] is not None else '∞'} days of volume held)")
    print(f"  status      {p['status']} · last trade {p['last_trade_age_hours']:.1f}h ago")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="replay", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="capture a birth cohort and replay every pool in it")
    scan.add_argument("--window", default="30d", choices=sorted(policy.DEFAULTS["windows"]))
    scan.add_argument("--limit", type=int, default=None, help="replay only the first N pools of the cohort (creation order)")
    scan.add_argument("--out", default=None)
    scan.add_argument("--no-brief", action="store_true")
    scan.set_defaults(func=cmd_scan)

    verify = sub.add_parser("verify", help="replay the shipped cohort offline from data/cache and compare")
    verify.add_argument("--file", default=None)
    verify.set_defaults(func=cmd_verify)

    b = sub.add_parser("brief", help="write the Markdown brief from a captured study")
    b.add_argument("--file", default=None)
    b.add_argument("--out", default=None)
    b.set_defaults(func=cmd_brief)

    e = sub.add_parser("export", help="write the dashboard as one self-contained HTML file")
    e.add_argument("--file", default=None)
    e.add_argument("--out", default=None)
    e.set_defaults(func=cmd_export)

    s = sub.add_parser("serve", help="serve the dashboard and its JSON API")
    s.add_argument("--file", default=None)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8788)
    s.set_defaults(func=cmd_serve)

    p = sub.add_parser("pool", help="print one pool's report")
    p.add_argument("address")
    p.add_argument("--file", default=None)
    p.set_defaults(func=cmd_pool)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
