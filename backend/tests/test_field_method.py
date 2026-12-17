import io
from datetime import date

import pytest
from openpyxl import load_workbook

from app.builder_offers import builder_offer, lot_stats
from app.config import SearchConfig
from app.export import candidates_to_csv, run_to_xlsx
from app.grouping import miami_beach_waterfront
from app.main import _run
from app.models import LotSale
from app.ownership import classify_owner
from app.pipeline import run_pipeline
from app.scoring import choose_value, score_parcel
from tests.test_pipeline import StubListings, StubParcels, _anchor, _parcel

TODAY = date(2026, 12, 15)


def _old_house(**updates):
    parcel = _parcel("p", 25.79005, -80.14005, "Robert Alvarez", 2_000_000, 1946)
    return parcel.model_copy(
        update={"lot_size_sqft": 15_000, "owner_occupied": False, "last_sale_date": None, **updates}
    )


def test_score_matches_field_formula() -> None:
    parcel = _old_house()
    config = SearchConfig()
    score, breakdown, flags, hold = score_parcel(
        parcel, classify_owner(parcel.owner_name), 2_000_000, False, 10_000_000, 250, config, TODAY
    )
    # spread 35*(1-0.2)=28, lot 20, age 15*(80-40)/60=10, proximity 15*0.5=7.5, hold 10, absentee 5
    assert breakdown == {
        "price_spread": 28.0,
        "lot_size": 20.0,
        "age": 10.0,
        "proximity": 7.5,
        "hold_length": 10.0,
        "absentee": 5.0,
    }
    assert score == 80.5
    assert hold is None
    assert any("Long hold" in f for f in flags)


def test_recent_entity_and_pending_are_penalized() -> None:
    parcel = _old_house(owner_name="Smith Family Trust", last_sale_date="2025-06-01", mls_status="PENDING")
    _, breakdown, flags, _ = score_parcel(
        parcel, classify_owner(parcel.owner_name), 2_000_000, False, 10_000_000, 250, SearchConfig(), TODAY
    )
    assert breakdown["penalty_recent_entity"] == -15
    assert breakdown["penalty_pending"] == -10
    assert breakdown["hold_length"] == 2.0
    assert any("builder play" in f for f in flags)


def test_implausible_estimate_falls_back_to_last_sale() -> None:
    parcel = _old_house(estimated_value=400_000, last_sale_price=3_100_000, last_sale_date="2022-02-18")
    value, source, bad = choose_value(parcel, 1_000_000)
    assert (value, source, bad) == (3_100_000, "last_sale", True)
    assert choose_value(parcel, 0) == (400_000, "estimate", False)


def test_anchor_bar_steps_down_when_too_few_anchors() -> None:
    anchors = [_anchor(f"a{i}", 25.79 + i * 0.01, -80.14, price=3_500_000) for i in range(3)]
    parcels = [_parcel("p1", 25.79005, -80.14005, "Robert Alvarez", 900_000, 1950)]
    result = run_pipeline(SearchConfig(anchor_min_count=3), StubListings(anchors), StubParcels(parcels))
    assert result.summary.anchor_min_price_used == 3_000_000
    assert result.summary.anchors_found == 3
    assert "lowered the anchor bar" in result.summary.notes[0]
    assert result.summary.candidates_returned == 1


def test_shared_site_units_merge_and_highrise_units_drop() -> None:
    townhomes = [
        _anchor(f"t{i}", 25.8233, -80.1317, price=8_500_000 + i).model_copy(
            update={"property_type": "Condominium (Res)", "address": f"10{i}1 W 48th St #{i}"}
        )
        for i in range(3)
    ]
    tower = _anchor("tower", 25.7747, -80.1410, price=9_000_000).model_copy(
        update={"property_type": "Condominium (Res)", "address": "500 Alton Rd #2501"}
    )
    house = _anchor("house", 25.79, -80.14, price=12_000_000)
    result = run_pipeline(
        SearchConfig(anchor_min_count=0), StubListings([*townhomes, tower, house]), StubParcels([])
    )
    assert result.summary.anchors_found == 2
    site = next(a for c in result.clusters for a in c.anchors if a.site_unit_count == 3)
    assert site.id == "t2"
    assert any("high-rise" in x for x in result.summary.anchors_excluded)


@pytest.mark.parametrize(
    "address,expected",
    [
        ("4600 N Bay Rd", "Waterfront"),
        ("4601 N Bay Rd", "Inland"),
        ("5785 Pine Tree Dr", "Waterfront"),
        ("2500 Prairie Ave", "Inland"),
    ],
)
def test_miami_beach_waterfront_rules(address: str, expected: str) -> None:
    group, basis = miami_beach_waterfront(
        address=address,
        lon=-80.13,
        lot_size_sqft=10_000,
        estimated_value=3_000_000,
        last_sale_price=None,
        last_sale_date=None,
    )
    assert group == expected
    assert basis.split(":")[0] in {"High", "Medium", "Low"}


def _lot_sale(price: float, lot: float, finished: float, zip_code: str = "33140") -> LotSale:
    return LotSale(
        address="x",
        zip_code=zip_code,
        price=price,
        date="2024-01-01",
        lot_size_sqft=lot,
        finished_price=finished,
    )


def test_builder_offer_combines_lot_comps_and_residual() -> None:
    sales = [
        _lot_sale(4_000_000, 10_000, 16_000_000),
        _lot_sale(5_000_000, 10_000, 20_000_000),
        _lot_sale(6_000_000, 10_000, 24_000_000),
    ]
    stats = lot_stats(sales, SearchConfig())
    assert stats["33140"].median_psf == 500
    offer = builder_offer("33140", 10_000, 3_000_000, 20_000_000, stats, SearchConfig())
    # lot comp 5.0M; residual 20M x 25% = 5.0M; likely 5.0M
    assert offer is not None
    assert offer.likely == 5_000_000
    assert offer.verdict == "pitch"
    # an unknown zip falls back to market-wide comps
    other = builder_offer("33139", 10_000, 6_000_000, 20_000_000, stats, SearchConfig())
    assert other is not None and other.comps_scope == "market" and other.verdict == "above"


def test_miami_beach_pull_end_to_end() -> None:
    result = _run(SearchConfig(), "fixture", "fixture")
    summary = result.summary
    assert summary.market == "miami-beach-fl"
    assert summary.anchors_found >= 40
    assert summary.candidates_returned > 100
    assert summary.lot_sales_used > 0
    candidates = [c for cluster in result.clusters for c in cluster.candidates]
    assert {c.group for c in candidates} == {"Waterfront", "Inland"}
    assert all(0 <= c.score <= 100 for c in candidates)
    assert all(c.parcel.year_built <= 1985 for c in candidates)
    assert all(c.distance_to_anchor_ft <= 500 for c in candidates)
    assert sum(1 for c in candidates if c.builder_offer) > 50

    csv_text = candidates_to_csv(result)
    assert len(csv_text.splitlines()) == summary.candidates_returned + 1

    wb = load_workbook(io.BytesIO(run_to_xlsx(result)))
    assert wb.sheetnames == ["Prime Teardowns", "Round 1", "Round 2", "Clusters", "Builder Offers"]
