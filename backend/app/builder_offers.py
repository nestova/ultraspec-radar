"""What would a builder likely pay for a teardown lot?

Two checks, combined:

1. Lot comps: recent builder/developer lot purchases in the same zip, priced per lot sf, applied to this
   lot and kept inside that zip's 25th-75th percentile price band (up to 1.25x the 75th).
2. Residual: the median price of the new builds nearby times the share of finished price that builders paid
   for land in that zip (its middle range).

Low/high span both methods; "likely" is the average of the lot comp and the residual midpoint.
"""

import statistics
from dataclasses import dataclass

from app.config import SearchConfig
from app.models import BuilderOffer, LotSale


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def _round(x: float) -> float:
    return float(round(x / 5000) * 5000)


@dataclass
class LotStats:
    scope: str
    count: int
    p25: float
    p75: float
    median_psf: float
    ratio_low: float
    ratio_high: float


def lot_stats(lot_sales: list[LotSale], config: SearchConfig) -> dict[str, LotStats]:
    """Lot-price statistics per zip, plus a market-wide '*' entry used when a zip has too few comps."""
    usable = [s for s in lot_sales if s.lot_size_sqft and s.finished_price > 0 and s.price > 0]
    recent = [s for s in usable if s.date >= config.lot_sales_since] or usable

    def build(scope: str, sales: list[LotSale]) -> LotStats:
        prices = [s.price for s in sales]
        ratios = [s.price / s.finished_price for s in sales]
        return LotStats(
            scope=scope,
            count=len(sales),
            p25=_quantile(prices, 0.25),
            p75=_quantile(prices, 0.75),
            median_psf=statistics.median(s.price / s.lot_size_sqft for s in sales),
            ratio_low=_quantile(ratios, 0.25),
            ratio_high=_quantile(ratios, 0.75),
        )

    stats: dict[str, LotStats] = {}
    if recent:
        stats["*"] = build("market", recent)
    by_zip: dict[str, list[LotSale]] = {}
    for s in recent:
        by_zip.setdefault(s.zip_code, []).append(s)
    for zip_code, sales in by_zip.items():
        if len(sales) >= config.lot_sales_min_per_zip:
            stats[zip_code] = build(f"zip {zip_code}", sales)
    return stats


def builder_offer(
    zip_code: str,
    lot_size_sqft: float | None,
    value: float | None,
    finished_price: float,
    stats: dict[str, LotStats],
    config: SearchConfig,
) -> BuilderOffer | None:
    zs = stats.get(zip_code) or stats.get("*")
    if zs is None or not lot_size_sqft or not finished_price:
        return None
    comp = zs.median_psf * lot_size_sqft
    comp = min(max(comp, zs.p25), zs.p75 * 1.25)
    res_lo, res_hi = finished_price * zs.ratio_low, finished_price * zs.ratio_high
    likely = _round((comp + (res_lo + res_hi) / 2) / 2)
    current = value or 0.0
    if current and likely >= current * (1 + config.pitch_margin):
        verdict = "pitch"
    elif current and likely >= current * (1 - config.close_margin):
        verdict = "close"
    else:
        verdict = "above" if current else "pitch"
    return BuilderOffer(
        likely=likely,
        low=_round(min(comp, res_lo)),
        high=_round(max(comp, res_hi)),
        gap_to_value=round(likely - current, 2),
        verdict=verdict,
        lot_comp_price=round(comp, 2),
        residual_low=round(res_lo, 2),
        residual_high=round(res_hi, 2),
        finished_price=finished_price,
        comps_used=zs.count,
        comps_scope=zs.scope,
    )
