"""Split a market into groups that price differently (e.g. Waterfront vs Inland).

Each market dataset names its grouping scheme. A scheme returns a group label and a basis string that
starts with a confidence level (High / Medium / Low), so a reviewer knows which rows to verify.
"""

import re
from collections.abc import Callable

GroupFn = Callable[..., tuple[str, str]]


def _street(address: str) -> tuple[int | None, str]:
    a = address.upper().split("#")[0].strip()
    m = re.match(r"(\d+)\s+(.*)", a)
    return (int(m.group(1)), m.group(2).strip()) if m else (None, a)


def by_zip(*, zip_code: str, **_: object) -> tuple[str, str]:
    return f"Zip {zip_code}", "High: grouped by zip"


_MB_ISLAND = re.compile(
    r"(DILIDO DR|DI LIDO DR|RIVO ALTO DR|SAN MARINO DR|N VENETIAN DR|HIBISCUS DR|PALM AVE|COCONUT LN|"
    r"LA GORCE CIR|ALLISON RD|SUNSET DR|N VIEW DR|BAY AVE|SHELTER AVE|REGATTA AVE|LUCERNE AVE|VENETIAN WAY)$"
)
_MB_VALUE_TEST = re.compile(
    r"(CLEVELAND RD|DAYTONIA RD|STILLWATER DR|N SHORE DR|WINDSOR LN|SHEFFIELD LN|ROXBURY LN|BREVITY LN|"
    r"LAKEVIEW DR)$"
)


def miami_beach_waterfront(
    *,
    address: str,
    lon: float | None,
    lot_size_sqft: float | None,
    estimated_value: float | None,
    last_sale_price: float | None,
    last_sale_date: str | None,
    **_: object,
) -> tuple[str, str]:
    """Waterfront vs Inland for Miami Beach, from street, side of street and land price per lot sf."""
    n, st = _street(address)
    recent_sale = last_sale_price if last_sale_date and last_sale_date >= "2021-01-01" else None
    price = max([x for x in (estimated_value, recent_sale) if x] or [0])
    ppsf = price / lot_size_sqft if lot_size_sqft else 0
    if st == "N BAY RD" and n is not None:
        return (
            ("Waterfront", "High: bay side of N Bay Rd")
            if n % 2 == 0
            else ("Inland", "High: east side of N Bay Rd")
        )
    if st == "PINE TREE DR" and n is not None:
        if n % 2 == 1:
            return "Waterfront", "High: Indian Creek side"
        return "Inland", "High: west side of Pine Tree Dr"
    if re.search(r"W (2[1-8])(ST|ND|RD|TH) ST$", st) and lon is not None and lon < -80.1435:
        return "Waterfront", "Medium: Sunset Islands lot; confirm water frontage"
    if _MB_ISLAND.search(st):
        if ppsf >= 380 or (last_sale_price and last_sale_price >= 9_000_000):
            return "Waterfront", "Medium: island perimeter street, waterfront-level $/lot sf"
        return "Waterfront", "Low: island perimeter street; may be inner side, verify"
    if _MB_VALUE_TEST.search(st):
        if ppsf >= 420:
            return "Waterfront", f"Medium: priced like waterfront (${ppsf:,.0f}/lot sf); verify"
        return "Inland", f"Medium: priced like interior lot (${ppsf:,.0f}/lot sf)"
    return "Inland", "High: interior street / terrace / court"


SCHEMES: dict[str, GroupFn] = {
    "zip": by_zip,
    "miami-beach-waterfront": miami_beach_waterfront,
}


def get_scheme(name: str | None) -> GroupFn:
    return SCHEMES.get(name or "zip", by_zip)
