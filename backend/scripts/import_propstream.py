"""Convert a PropStream teardown pull into a market dataset for the fixture providers.

Inputs are the pipe-delimited exports produced by the teardown-hunting workflow:

* anchors file: ``address|zip|year_built|use|bldg_sf|lot_sf|est_value|last_sale|last_sale_date|list_price|
  mls_status|lat|lon`` — new builds (default: built 2022+, valued $8M+).
* hits file: ``address|zip|year_built|bldg_sf|lot_sf|est_value|last_sale|last_sale_date|equity|loan|OO/ABS|
  owner|mls_status|lat|lon|nearby_anchors`` — older homes near those anchors.

Besides anchors and parcels, the dataset gets a ``lot_sales`` section: recent purchases of older homes near
new builds by entity buyers (LLC, Inc, fund...). Those are what builders and developers actually paid for
teardown lots, and they drive the builder-offer estimate.

Usage:
    python scripts/import_propstream.py --anchors anchors.txt --hits hits.txt \
        --market miami-beach-fl --label "Miami Beach, FL (PropStream, Dec 2026)" \
        --city "Miami Beach" --state FL --retrieved 2026-12-15 --grouping miami-beach-waterfront \
        --min-plausible-value 1000000
"""

import argparse
import json
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.geo import haversine_ft  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

STATUS = {
    "ACTIVE": "listed",
    "ACTIVE_UNDER_CONTRACT": "under_contract",
    "PENDING": "under_contract",
    "SOLD": "sold",
    "FAIL": "failed",
}
BUILDER_BUYER = re.compile(
    r"\b(LLC|L L C|INC|CORP|LTD|LP|FUND|HOLDINGS|INVESTMENTS?|PROPERTIES|VENTURES|DEVELOPMENT)\b"
)


def num(value: str) -> float | None:
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if parsed > 0 else None


def slug(address: str, zip_code: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"{address} {zip_code}".lower()).strip("-")


def title(address: str) -> str:
    text = re.sub(r"\b(Ne|Nw|Se|Sw)\b", lambda m: m.group(1).upper(), address.title())
    return re.sub(r"\b(\d+)(St|Nd|Rd|Th)\b", lambda m: m.group(1) + m.group(2).lower(), text)


def top_price(est: float | None, sale: float | None, sale_date: str, list_price: float | None) -> float:
    """The field rule: best of estimate, a sale since 2021, and a real (>= $1M) list price."""
    options = [
        est,
        sale if sale_date >= "2021-01-01" else None,
        list_price if (list_price or 0) >= 1e6 else None,
    ]
    return max(x for x in options if x) if any(options) else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--anchors", required=True, type=Path)
    parser.add_argument("--hits", required=True, type=Path)
    parser.add_argument("--market", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--city", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--retrieved", required=True, help="date the PropStream pull was made, YYYY-MM-DD")
    parser.add_argument("--grouping", default="zip")
    parser.add_argument("--min-plausible-value", type=float, default=0)
    parser.add_argument("--radius-ft", type=float, default=500)
    args = parser.parse_args()

    retrieved = datetime.fromisoformat(args.retrieved).replace(hour=12, tzinfo=timezone.utc).isoformat()
    provenance = {
        "source": "propstream",
        "source_url": "https://app.propstream.com",
        "retrieved_at": retrieved,
    }

    anchors = []
    for i, line in enumerate(args.anchors.read_text().strip().splitlines(), 1):
        f = line.split("|")
        est, sale, list_price = num(f[6]), num(f[7]), num(f[9])
        anchors.append(
            {
                "id": f"A{i}",
                "address": title(f[0].replace("DI LIDO", "DILIDO")),
                "city": args.city,
                "state": args.state,
                "zip_code": f[1],
                "lat": float(f[11]),
                "lon": float(f[12]),
                "price": top_price(est, sale, f[8], list_price),
                "status": STATUS.get(f[10], "off_market"),
                "year_built": int(f[2]),
                "property_type": f[3],
                "building_sqft": num(f[4]),
                "lot_size_sqft": num(f[5]),
                "estimated_value": est,
                "last_sale_price": sale,
                "last_sale_date": f[8] or None,
                "list_price": list_price if (list_price or 0) >= 1e6 else None,
                "provenance": provenance,
            }
        )

    parcels = []
    seen: set[str] = set()
    for line in args.hits.read_text().strip().splitlines():
        f = line.split("|")
        parcel_id = slug(f[0], f[1])
        if parcel_id in seen:
            continue
        seen.add(parcel_id)
        parcels.append(
            {
                "parcel_id": parcel_id,
                "address": title(f[0]),
                "city": args.city,
                "state": args.state,
                "zip_code": f[1],
                "lat": float(f[13]),
                "lon": float(f[14]),
                "year_built": int(f[2]),
                "building_sqft": num(f[3]),
                "lot_size_sqft": num(f[4]),
                "estimated_value": num(f[5]),
                "last_sale_price": num(f[6]),
                "last_sale_date": f[7] or None,
                "equity": num(f[8]),
                "loan_balance": num(f[9]),
                "owner_occupied": f[10] == "OO",
                "owner_name": f[11],
                "mls_status": f[12] or None,
                "provenance": provenance,
            }
        )

    # Entity purchases since 2021 of older homes near new builds = what builders pay for lots.
    lot_sales = []
    for p in parcels:
        if not (p["last_sale_date"] and p["last_sale_date"] >= "2021-01-01" and p["last_sale_price"]):
            continue
        if not BUILDER_BUYER.search(p["owner_name"].upper()):
            continue
        nearby = [
            a["price"]
            for a in anchors
            if haversine_ft(p["lat"], p["lon"], a["lat"], a["lon"]) <= args.radius_ft and a["price"]
        ]
        if not nearby:
            continue
        lot_sales.append(
            {
                "address": p["address"],
                "zip_code": p["zip_code"],
                "price": p["last_sale_price"],
                "date": p["last_sale_date"],
                "lot_size_sqft": p["lot_size_sqft"],
                "finished_price": statistics.median(nearby),
                "buyer": p["owner_name"],
                "source": "propstream: entity purchase of an older home within 500 ft of a new build",
            }
        )

    payload = {
        "label": args.label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "Imported from a PropStream teardown pull with scripts/import_propstream.py.",
        "imported": True,
        "grouping": args.grouping,
        "defaults": {"min_plausible_value": args.min_plausible_value} if args.min_plausible_value else {},
        "anchors": anchors,
        "parcels": parcels,
        "lot_sales": lot_sales,
    }
    out = DATA_DIR / f"{args.market}.json"
    out.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {out}: {len(anchors)} anchors, {len(parcels)} parcels, {len(lot_sales)} lot sales")


if __name__ == "__main__":
    main()
