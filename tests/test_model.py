"""The model's arithmetic, checked against hand-computed values. No network, no fixtures."""

import math
import unittest

from replay import model, policy, study


def bar(ts, close, volume=0.0, high=None, low=None, open_=None):
    return model.Bar(ts=ts, close=close, volume_usd=volume)


class ParseBars(unittest.TestCase):
    def test_sorts_ascending_and_drops_zero_closes(self):
        rows = [[300, 1, 1, 1, 2.0, 10], [100, 1, 1, 1, 1.0, 5], [200, 1, 1, 1, 0, 7], [400, 1, 1, 1, 4.0, 0]]
        bars = model.parse_bars(rows)
        self.assertEqual([b.ts for b in bars], [100, 300, 400])

    def test_negative_volume_is_clamped(self):
        rows = [[100, 1, 1, 1, 1.0, -5]]
        self.assertEqual(model.parse_bars(rows)[0].volume_usd, 0.0)

    def test_garbage_rows_are_skipped_not_fatal(self):
        rows = [[100, 1, 1, 1, 1.0], [None, 1, 1, 1, 1.0, 3], [200, 1, 1, 1, "x", 3], [300, 1, 1, 1, 2.0, 3]]
        bars = model.parse_bars(rows)
        self.assertEqual(len(bars), 1)


class Multiples(unittest.TestCase):
    """√r for the pool, 0.5+0.5r for holding, and IL as the ratio of the two."""

    def test_price_quadruples(self):
        r = 4.0
        self.assertAlmostEqual(model.il_multiple(1.0, r), 2.0)
        self.assertAlmostEqual(model.hold_multiple(1.0, r), 2.5)
        self.assertAlmostEqual(model.il_loss(1.0, r), 2.0 / 2.5 - 1)

    def test_price_falls_to_a_quarter(self):
        r = 0.25
        self.assertAlmostEqual(model.il_multiple(1.0, r), 0.5)
        self.assertAlmostEqual(model.hold_multiple(1.0, r), 0.625)
        self.assertAlmostEqual(model.il_loss(1.0, r), 0.5 / 0.625 - 1)

    def test_flat_price_has_no_il(self):
        self.assertAlmostEqual(model.il_loss(1.0, 1.0), 0.0)
        self.assertAlmostEqual(model.hold_multiple(1.0, 1.0), 1.0)


class Reconstruct(unittest.TestCase):
    def test_zero_volume_reproduces_pure_impermanent_loss(self):
        bars = [bar(100, 1.0), bar(200, 2.0), bar(300, 4.0)]
        curve = model.reconstruct(bars, value_now=1000.0, fee_rate=0.003)
        # No fees: the pool's value multiple is exactly √(p/p0).
        self.assertAlmostEqual(model.lp_multiple(curve, 4.0), 2.0, places=9)
        self.assertAlmostEqual(model.fee_growth(curve, 4.0), 0.0, places=9)

    def test_launch_value_is_derived_and_tracks_price(self):
        bars = [bar(100, 1.0), bar(200, 2.0)]
        curve = model.reconstruct(bars, value_now=1000.0, fee_rate=0.0)
        # With no fees, value_now = V0·√2, so V0 = 1000/√2.
        self.assertAlmostEqual(curve.launch_value, 1000.0 / math.sqrt(2), places=6)

    def test_fees_raise_liquidity_and_the_lp_multiple(self):
        bars = [bar(100, 1.0, 1_000), bar(200, 1.0, 1_000)]
        with_fee = model.reconstruct(bars, value_now=1000.0, fee_rate=0.003)
        without = model.reconstruct(bars, value_now=1000.0, fee_rate=0.0)
        self.assertEqual(len(with_fee.points), len(without.points))
        # Flat price: no IL, so the whole multiple is the fee income.
        self.assertGreater(model.fee_growth(with_fee, 1.0), 0.0)
        self.assertAlmostEqual(
            model.lp_multiple(with_fee, 1.0), 1.0 + model.fee_growth(with_fee, 1.0), places=9
        )
        self.assertAlmostEqual(model.fee_growth(without, 1.0), 0.0, places=12)
        # Reconstructed launch liquidity is smaller once the fees are taken out of it.
        self.assertLess(with_fee.launch_value, without.launch_value)

    def test_fee_growth_is_consistent_with_lp_and_il(self):
        bars = [bar(i * 100, 1.0 + i * 0.1, 500_000) for i in range(1, 12)]
        curve = model.reconstruct(bars, value_now=50_000.0, fee_rate=0.0025)
        price_now = curve.points[-1][1]
        price_launch = curve.points[0][1]
        lp = model.lp_multiple(curve, price_now)
        il = model.il_multiple(price_launch, price_now)
        lam = 1.0 + model.fee_growth(curve, price_now)
        self.assertAlmostEqual(lp, il * lam, places=9)

    def test_empty_or_zero_inputs_give_an_empty_curve(self):
        self.assertEqual(model.reconstruct([], 1000.0, 0.002).points, [])
        self.assertEqual(model.reconstruct([bar(100, 0)], 1000.0, 0.002).points, [])
        self.assertEqual(model.reconstruct([bar(100, 1.0)], 0.0, 0.002).points, [])

    def test_peak_value(self):
        bars = [bar(100, 1.0), bar(200, 4.0), bar(300, 1.0)]
        curve = model.reconstruct(bars, value_now=1000.0, fee_rate=0.0)
        self.assertAlmostEqual(curve.peak_value, 2000.0, places=6)


class BreakevenFee(unittest.TestCase):
    def test_a_flat_price_needs_no_fee(self):
        bars = [bar(100, 1.0, 100_000), bar(200, 1.0, 100_000)]
        self.assertAlmostEqual(model.breakeven_fee(bars, 1000.0, 1.0, 1.0), 0.0, places=9)

    def test_a_pool_that_rose_with_no_volume_cannot_be_saved_by_fees(self):
        # 4x up: LP is worth √4 = 2, holding is 2.5. No volume means no fee rate can close it.
        bars = [bar(100, 1.0, 0), bar(200, 4.0, 0)]
        self.assertAlmostEqual(model.breakeven_fee(bars, 2000.0, 4.0, 1.0), 0.20)

    def test_a_pool_that_fell_with_heavy_volume_needs_less_fee_than_one_that_fell_quietly(self):
        loud = [bar(100, 1.0, 20_000), bar(200, 0.5, 0)]
        quiet = [bar(100, 1.0, 100), bar(200, 0.5, 0)]
        loud_be = model.breakeven_fee(loud, 1000.0 * (0.5 ** 0.5), 0.5, 1.0)
        quiet_be = model.breakeven_fee(quiet, 1000.0 * (0.5 ** 0.5), 0.5, 1.0)
        self.assertLess(loud_be, quiet_be)
        self.assertEqual(quiet_be, 0.20)

    def test_a_collapsed_pool_needs_more_than_any_real_fee(self):
        bars = [bar(100, 1.0, 0), bar(200, 0.01, 0)]
        self.assertAlmostEqual(model.breakeven_fee(bars, 20.0, 0.01, 1.0), 0.20)

    def test_breakeven_grows_with_the_fall(self):
        # Launch liquidity $1,000; $10k of volume per bar keeps both cases inside the band.
        mild = [bar(100, 1.0, 10_000), bar(200, 0.8, 0)]
        hard = [bar(100, 1.0, 10_000), bar(200, 0.5, 0)]
        mild_be = model.breakeven_fee(mild, 1000.0 * (0.8 ** 0.5), 0.8, 1.0)
        hard_be = model.breakeven_fee(hard, 1000.0 * (0.5 ** 0.5), 0.5, 1.0)
        self.assertLess(mild_be, hard_be)
        self.assertLess(mild_be, 0.20)
        self.assertLess(hard_be, 0.20)


class Capacity(unittest.TestCase):
    def test_exit_capacity_is_about_one_percent_of_pool_value(self):
        self.assertAlmostEqual(model.exit_capacity(100_000.0), 1020.0, places=6)

    def test_exit_capacity_of_nothing(self):
        self.assertEqual(model.exit_capacity(0.0), 0.0)

    def test_days_of_volume(self):
        self.assertAlmostEqual(model.days_of_volume(10_000.0, 2_500.0), 4.0)
        self.assertIsNone(model.days_of_volume(10_000.0, 0.0))


class Summarize(unittest.TestCase):
    def test_cuts_and_volume_splits(self):
        now = 1_000_000
        bars = [bar(700_000, 1.0, 1000), bar(800_000, 2.0, 2000), bar(990_000, 4.0, 4000)]
        result = model.summarize(bars, 1000.0, 0.0025, created_at=690_000, now=now)
        self.assertEqual(result["bars"], 3)
        self.assertAlmostEqual(result["volume_total_usd"], 7000.0)
        self.assertAlmostEqual(result["volume_24h_usd"], 4000.0)
        self.assertIn("24h", result["cuts"])
        self.assertAlmostEqual(result["age_hours"], (now - 690_000) / 3600.0)

    def test_negative_fee_apr_is_not_printed_for_a_pool_born_today(self):
        bars = [bar(1_000_000, 1.0, 10)]
        result = model.summarize(bars, 1000.0, 0.0025, created_at=1_000_000, now=1_000_100)
        self.assertIsNone(result["fee_apr_pct"])


class Status(unittest.TestCase):
    def setUp(self):
        self.pol = policy.load()

    def test_liquid_needs_both_floors(self):
        m = {"volume_24h_usd": 5000.0, "value_usd": 50_000.0, "last_trade_age_hours": 1.0}
        self.assertEqual(study.status(m, self.pol), "liquid")

    def test_trading_below_the_reserve_floor(self):
        m = {"volume_24h_usd": 5000.0, "value_usd": 100.0, "last_trade_age_hours": 1.0}
        self.assertEqual(study.status(m, self.pol), "trading")

    def test_fading_traded_this_week(self):
        m = {"volume_24h_usd": 0.0, "value_usd": 50_000.0, "last_trade_age_hours": 48.0}
        self.assertEqual(study.status(m, self.pol), "fading")

    def test_dead_after_a_week(self):
        m = {"volume_24h_usd": 0.0, "value_usd": 50_000.0, "last_trade_age_hours": 24 * 8.0}
        self.assertEqual(study.status(m, self.pol), "dead")


class Policy(unittest.TestCase):
    def test_known_fee_and_fallback(self):
        pol = policy.load()
        self.assertAlmostEqual(policy.fee_rate(pol, "pumpswap"), 0.0020)
        self.assertAlmostEqual(policy.fee_rate(pol, "not-a-dex"), pol["fee_rates"]["default"])

    def test_band_is_ordered(self):
        pol = policy.load()
        self.assertLess(pol["fee_band"][0], pol["fee_band"][1])


class Aggregate(unittest.TestCase):
    def test_thin_pools_count_for_survival_but_not_for_economics(self):
        pol = policy.load()
        econ = {
            "name": "A", "address": "a", "econ": True, "dex": "pumpswap", "status": "dead", "lp_x": 0.5, "hold_x": 0.8,
            "il_pct": -0.3, "fee_growth_pct": 0.02, "breakeven_fee_pct": 2.0, "fee_rate": 0.002,
            "value_usd": 100.0, "peak_value_usd": 1000.0, "last_trade_age_hours": 500.0,
            "volume_24h_usd": 0.0, "band": {"low": {"lp_x": 0.49}, "high": {"lp_x": 0.55}},
        }
        thin = {
            "name": "B", "address": "b", "econ": False, "dex": "pumpswap", "status": "dead", "lp_x": None, "hold_x": None,
            "il_pct": None, "fee_growth_pct": None, "breakeven_fee_pct": None, "fee_rate": 0.002,
            "value_usd": 0.0, "peak_value_usd": None, "last_trade_age_hours": 600.0,
            "volume_24h_usd": 0.0, "band": {},
        }
        cohort = {"pools": [{}, {}]}
        agg = study.aggregate([econ, thin], cohort, pol, [])
        self.assertEqual(agg["pool_count"], 2)
        self.assertEqual(agg["econ_count"], 1)
        self.assertEqual(agg["thin_count"], 1)
        self.assertEqual(agg["status_counts"]["dead"], 2)
        self.assertEqual(agg["alive_share"], 0.0)
        self.assertAlmostEqual(agg["median_lp_x"], 0.5)
        self.assertEqual(agg["lp_beats_hold_share"], 0.0)


if __name__ == "__main__":
    unittest.main()
