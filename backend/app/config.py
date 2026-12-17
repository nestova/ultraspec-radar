from pydantic import BaseModel, Field


class SearchConfig(BaseModel):
    """Tunable pipeline parameters. Nothing here is hardcoded in the pipeline.

    Defaults follow the teardown-hunting field method: anchors are 2022+ builds worth $8M+, candidates are
    homes built 1985 or earlier within 500 ft and valued below the anchor bar.
    """

    market: str = "miami-beach-fl"

    # Anchors: new builds that prove what the land is worth
    anchor_min_price: float = Field(8_000_000, gt=0)
    anchor_min_year_built: int = 2022
    # When fewer than this many anchors turn up, step the price bar down through the fallbacks.
    anchor_min_count: int = Field(20, ge=0)
    anchor_price_fallbacks: list[float] = [5_000_000, 3_000_000, 2_000_000]
    # Merge condo/townhome units that share one site into a single anchor; drop lone high-rise condo units.
    merge_shared_site_anchors: bool = True
    exclude_highrise_condo_anchors: bool = True

    cluster_radius_miles: float = Field(0.5, gt=0)
    cluster_min_members: int = Field(2, ge=1)
    # The field method treats every anchor as its own cluster, so lone new builds still count.
    allow_singleton_clusters: bool = True

    adjacent_radius_feet: float = Field(500, gt=0)

    # Candidate value cap; None means "below the anchor price bar in use".
    candidate_max_value: float | None = Field(None, gt=0)
    candidate_max_year_built: int = 1985
    # Estimates below this are treated as bad data and the last sale is used instead.
    # None means use the market's own default (0 when the market sets none).
    min_plausible_value: float | None = Field(None, ge=0)

    exclude_corporate_owners: bool = True
    include_trusts: bool = True

    # Teardown score, 0-100. Weights are the points each factor can earn.
    weight_price_spread: float = 35
    weight_lot_size: float = 20
    weight_age: float = 15
    weight_proximity: float = 15
    weight_hold_length: float = 10
    weight_absentee: float = 5
    lot_size_full_credit_sqft: float = Field(15_000, gt=0)
    age_credit_starts_years: float = 40
    age_full_credit_years: float = Field(60, gt=0)
    long_hold_years: float = 15
    penalty_recent_entity_buyer: float = 15
    recent_entity_buyer_years: float = 3
    penalty_pending_sale: float = 10
    penalty_bad_value: float = 10

    # Builder offers: lot purchases from this date on are used as comps.
    builder_offers: bool = True
    lot_sales_since: str = "2023-01-01"
    lot_sales_min_per_zip: int = Field(3, ge=1)
    pitch_margin: float = 0.05
    close_margin: float = 0.10

    max_candidates_per_cluster: int = Field(250, ge=1)
    max_data_age_days: int = Field(30, ge=1)
