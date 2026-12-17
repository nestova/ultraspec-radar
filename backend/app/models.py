from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Provenance(BaseModel):
    source: str
    source_url: str | None = None
    retrieved_at: datetime


class AnchorHome(BaseModel):
    """A new-construction ultra-luxury home used as a cluster anchor."""

    id: str
    address: str
    city: str
    state: str
    zip_code: str
    lat: float
    lon: float
    price: float
    status: Literal["listed", "under_contract", "sold", "failed", "off_market"]
    year_built: int
    builder: str | None = None
    parcel_id: str | None = None
    listing_url: str | None = None
    property_type: str | None = None
    building_sqft: float | None = None
    lot_size_sqft: float | None = None
    estimated_value: float | None = None
    last_sale_price: float | None = None
    last_sale_date: str | None = None
    list_price: float | None = None
    site_label: str | None = None
    site_unit_count: int = 1
    group: str | None = None
    group_basis: str | None = None
    provenance: Provenance


class Parcel(BaseModel):
    """A parcel neighboring an anchor, enriched with valuation and ownership."""

    parcel_id: str
    address: str
    city: str
    state: str
    zip_code: str
    lat: float
    lon: float
    year_built: int | None = None
    lot_size_sqft: float | None = None
    estimated_value: float | None = None
    owner_name: str | None = None
    assessor_url: str | None = None
    zillow_url: str | None = None
    building_sqft: float | None = None
    last_sale_price: float | None = None
    last_sale_date: str | None = None
    equity: float | None = None
    loan_balance: float | None = None
    owner_occupied: bool | None = None
    mls_status: str | None = None
    provenance: Provenance


class LotSale(BaseModel):
    """What a builder or developer paid for a lot (usually an older house) before building new."""

    address: str
    zip_code: str
    price: float
    date: str
    lot_size_sqft: float | None = None
    finished_price: float
    buyer: str | None = None
    builder: str | None = None
    source: str | None = None


class BuilderOffer(BaseModel):
    """Estimate of what a builder would likely pay for a teardown lot."""

    likely: float
    low: float
    high: float
    gap_to_value: float
    verdict: Literal["pitch", "close", "above"]
    lot_comp_price: float
    residual_low: float
    residual_high: float
    finished_price: float
    comps_used: int
    comps_scope: str


OwnershipType = Literal["individual", "trust", "corporate", "government", "unknown"]


class OwnershipClassification(BaseModel):
    owner_name: str
    ownership_type: OwnershipType
    confidence: float
    matched_rule: str
    needs_review: bool


class Candidate(BaseModel):
    parcel: Parcel
    ownership: OwnershipClassification
    nearest_anchor_id: str
    distance_to_anchor_ft: float
    nearby_anchors: list[tuple[str, float]] = []
    anchor_top_price: float = 0.0
    value_used: float | None = None
    value_source: Literal["estimate", "last_sale", "none"] = "estimate"
    value_gap: float
    years_owned: float | None = None
    group: str = ""
    group_basis: str = ""
    flags: list[str] = []
    score: float
    score_breakdown: dict[str, float]
    builder_offer: BuilderOffer | None = None


class Cluster(BaseModel):
    id: str
    anchor_ids: list[str]
    anchors: list[AnchorHome]
    centroid_lat: float
    centroid_lon: float
    bbox: tuple[float, float, float, float]
    avg_anchor_price: float
    is_singleton: bool
    candidates: list[Candidate]


class RunSummary(BaseModel):
    market: str
    generated_at: datetime
    config: dict
    anchors_found: int
    clusters_found: int
    parcels_scanned: int
    candidates_returned: int
    stale_sources: list[str]
    review_queue: list[OwnershipClassification]
    anchor_min_price_used: float = 0.0
    anchors_excluded: list[str] = []
    lot_sales_used: int = 0
    notes: list[str] = []


class RunResult(BaseModel):
    summary: RunSummary
    clusters: list[Cluster]


class OwnerContact(BaseModel):
    """Skip-traced contact info for a property owner."""

    parcel_id: str | None = None
    owner_name: str | None = None
    phones: list[str] = []
    emails: list[str] = []
