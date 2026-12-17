"""Teardown score, 0-100, as used in the field.

Points: price spread vs the nearby new builds, lot size, age past 40 years, distance to the anchor, years
owned (long holds are likelier sellers) and absentee ownership. Points come off for parcels an entity bought
in the last few years (probably already a builder project), for pending sales and for bad value data.
"""

import re
from datetime import date

from app.config import SearchConfig
from app.models import OwnershipClassification, Parcel

_ENTITY = re.compile(r"\b(llc|inc|ltd|trs?|trust|fund|corp|lp)\b", re.IGNORECASE)
PENDING_STATUSES = {"ACTIVE_UNDER_CONTRACT", "PENDING"}


def years_owned(last_sale_date: str | None, today: date) -> float | None:
    if not last_sale_date:
        return None
    try:
        sold = date.fromisoformat(last_sale_date[:10])
    except ValueError:
        return None
    return (today - sold).days / 365.25


def choose_value(parcel: Parcel, min_plausible_value: float) -> tuple[float | None, str, bool]:
    """Value to score against: the estimate, or the last sale when the estimate looks wrong."""
    est = parcel.estimated_value
    bad = est is None or est < min_plausible_value
    if not bad:
        return est, "estimate", False
    if parcel.last_sale_price:
        return parcel.last_sale_price, "last_sale", True
    return None, "none", True


def score_parcel(
    parcel: Parcel,
    ownership: OwnershipClassification,
    value: float | None,
    bad_value: bool,
    anchor_top_price: float,
    distance_ft: float,
    config: SearchConfig,
    today: date,
) -> tuple[float, dict[str, float], list[str], float | None]:
    hold = years_owned(parcel.last_sale_date, today)
    flags: list[str] = []

    ratio = (value / anchor_top_price) if value and anchor_top_price else 1.0
    lot = min(parcel.lot_size_sqft or 0, config.lot_size_full_credit_sqft) / config.lot_size_full_credit_sqft
    age_years = today.year - (parcel.year_built or today.year)
    age = min(max(age_years - config.age_credit_starts_years, 0), config.age_full_credit_years)
    age /= config.age_full_credit_years
    proximity = max(0.0, 1 - distance_ft / config.adjacent_radius_feet)
    if hold is None or hold >= config.long_hold_years:
        hold_credit = 1.0
    elif hold >= 8:
        hold_credit = 0.6
    else:
        hold_credit = 0.2
    absentee = 1.0 if parcel.owner_occupied is False else 0.0

    breakdown = {
        "price_spread": config.weight_price_spread * max(0.0, 1 - ratio),
        "lot_size": config.weight_lot_size * lot,
        "age": config.weight_age * age,
        "proximity": config.weight_proximity * proximity,
        "hold_length": config.weight_hold_length * hold_credit,
        "absentee": config.weight_absentee * absentee,
    }

    owner = parcel.owner_name or ""
    recent_entity = (
        hold is not None
        and hold < config.recent_entity_buyer_years
        and (ownership.ownership_type in {"corporate", "trust"} or bool(_ENTITY.search(owner)))
    )
    if bad_value:
        flags.append("Estimated value looks wrong; scored on last sale")
        breakdown["penalty_bad_value"] = -config.penalty_bad_value
    if recent_entity:
        flags.append(
            f"Bought by an entity in the last {config.recent_entity_buyer_years:g} yrs: likely a builder play"
        )
        breakdown["penalty_recent_entity"] = -config.penalty_recent_entity_buyer
    status = (parcel.mls_status or "").upper()
    if status:
        flags.append("On MLS: " + status.replace("_", " ").title())
    if status in PENDING_STATUSES:
        breakdown["penalty_pending"] = -config.penalty_pending_sale
    if hold is None or hold >= config.long_hold_years:
        flags.append(f"Long hold ({config.long_hold_years:g}+ yrs or no recorded sale)")

    total = max(sum(breakdown.values()), 0.0)
    return round(total, 1), {k: round(v, 2) for k, v in breakdown.items()}, flags, hold
