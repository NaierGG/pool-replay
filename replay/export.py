"""One self-contained HTML file: the dashboard with its data baked in.

The file is written so a judge can open it from disk — no server, no CDN, no key — and still get
the whole board, every drawer, and the method. `serve` uses the same renderer, so what a browser
shows locally and what sits in `docs/index.html` cannot diverge.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import brief as brief_mod
from .study import OUT

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "web" / "index.html"

PLACEHOLDER = "/*__DATA__*/null"

POOL_FIELDS = (
    "address", "econ", "name", "dex", "created_at", "created_at_iso", "fee_rate", "status",
    "launch_value_usd", "value_usd", "peak_value_usd", "price_launch_usd", "price_now_usd",
    "price_multiple", "lp_x", "hold_x", "il_x", "il_pct", "fee_growth_pct", "fee_usd",
    "fee_apr_pct", "breakeven_fee_pct", "volume_total_usd", "volume_24h_usd", "age_hours",
    "last_trade_age_hours", "bars", "exit_2pct_usd", "days_of_volume", "cuts", "band",
    "series", "links", "mint_authority_state", "base_mint", "note", "token",
)


def findings_html(study: dict) -> list[str]:
    out = []
    for line in brief_mod.headline(study):
        html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        out.append(html)
    return out


def payload(study: dict) -> dict:
    pools = [{key: pool[key] for key in POOL_FIELDS if key in pool} for pool in study["pools"]]
    return {
        "window": study["window"],
        "captured_at": study["captured_at"],
        "captured_at_iso": study["captured_at_iso"],
        "cohort": {"age_hours": study["cohort"]["age_hours"], "size": len(study["cohort"]["pools"])},
        "study": {k: v for k, v in study["study"].items()},
        "pools": pools,
        "findings": findings_html(study),
    }


def render(study: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    data = json.dumps(payload(study), ensure_ascii=False, separators=(",", ":"))
    # `</script>` inside the JSON would end the tag early; escaping the slash is valid JSON.
    data = data.replace("</", "<\\/")
    if PLACEHOLDER not in template:
        raise SystemExit("web/index.html is missing its data placeholder")
    return template.replace(PLACEHOLDER, data)


def write(study: dict, path: str | Path | None = None) -> Path:
    target = Path(path) if path else ROOT / "docs" / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(study), encoding="utf-8")
    return target
