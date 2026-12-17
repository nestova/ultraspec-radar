import statistics
from datetime import date, datetime, timedelta, timezone

from app.builder_offers import builder_offer, lot_stats
from app.clustering import bbox, centroid, cluster_anchors
from app.config import SearchConfig
from app.geo import haversine_ft
from app.grouping import get_scheme
from app.models import (
    AnchorHome,
    Candidate,
    Cluster,
    LotSale,
    OwnershipClassification,
    Parcel,
    RunResult,
    RunSummary,
)
from app.ownership import classify_owner, is_eligible
from app.providers.base import ListingProvider, ParcelProvider
from app.scoring import choose_value, score_parcel


def _is_stale(retrieved_at: datetime, max_age_days: int) -> bool:
    now = datetime.now(timezone.utc)
    stamp = retrieved_at if retrieved_at.tzinfo else retrieved_at.replace(tzinfo=timezone.utc)
    return now - stamp > timedelta(days=max_age_days)


def _is_condo(anchor: AnchorHome) -> bool:
    return "condo" in (anchor.property_type or "").lower()


def _fetch_anchors(
    config: SearchConfig, listing_provider: ListingProvider, notes: list[str]
) -> tuple[list[AnchorHome], float]:
    """Fetch anchors, lowering the price bar through the fallbacks when too few turn up."""
    bar = config.anchor_min_price
    anchors = listing_provider.fetch_anchors(config.market, bar, config.anchor_min_year_built)
    for fallback in config.anchor_price_fallbacks:
        if len(anchors) >= config.anchor_min_count or fallback >= bar:
            continue
        notes.append(
            f"Only {len(anchors)} anchors at ${bar:,.0f}+; lowered the anchor bar to ${fallback:,.0f}."
        )
        bar = fallback
        anchors = listing_provider.fetch_anchors(config.market, bar, config.anchor_min_year_built)
    return anchors, bar


def _clean_anchors(anchors: list[AnchorHome], config: SearchConfig, excluded: list[str]) -> list[AnchorHome]:
    """Merge units that share one site (townhome rows) and drop lone high-rise condo units."""
    by_site: dict[tuple[float, float], list[AnchorHome]] = {}
    for a in anchors:
        by_site.setdefault((round(a.lat, 5), round(a.lon, 5)), []).append(a)

    cleaned: list[AnchorHome] = []
    for units in by_site.values():
        if len(units) > 1 and config.merge_shared_site_anchors:
            lead = max(units, key=lambda a: a.price)
            street = lead.address.split("#")[0].strip()
            cleaned.append(
                lead.model_copy(
                    update={"site_label": f"{street} ({len(units)} units)", "site_unit_count": len(units)}
                )
            )
            excluded.extend(f"{u.address}: merged into the {street} site" for u in units if u.id != lead.id)
            continue
        for unit in units:
            if config.exclude_highrise_condo_anchors and _is_condo(unit):
                excluded.append(f"{unit.address}: high-rise condo unit, not a land comp")
                continue
            cleaned.append(unit)
    return cleaned


def run_pipeline(
    config: SearchConfig,
    listing_provider: ListingProvider,
    parcel_provider: ParcelProvider,
    lot_sales: list[LotSale] | None = None,
    grouping: str = "zip",
    market_defaults: dict | None = None,
    today: date | None = None,
) -> RunResult:
    today = today or datetime.now(timezone.utc).date()
    market_defaults = market_defaults or {}
    notes: list[str] = []
    excluded: list[str] = []
    group_of = get_scheme(grouping)

    min_plausible = config.min_plausible_value
    if min_plausible is None:
        min_plausible = float(market_defaults.get("min_plausible_value", 0))

    raw_anchors, bar_used = _fetch_anchors(config, listing_provider, notes)
    anchors = _clean_anchors(raw_anchors, config, excluded)
    anchors = [
        a.model_copy(
            update=dict(
                zip(
                    ("group", "group_basis"),
                    group_of(
                        address=a.address,
                        zip_code=a.zip_code,
                        lon=a.lon,
                        lot_size_sqft=a.lot_size_sqft,
                        estimated_value=a.estimated_value,
                        last_sale_price=a.last_sale_price,
                        last_sale_date=a.last_sale_date,
                    ),
                    strict=True,
                )
            )
        )
        for a in anchors
    ]
    value_cap = config.candidate_max_value or bar_used

    stale_sources: set[str] = set()
    for anchor in anchors:
        if _is_stale(anchor.provenance.retrieved_at, config.max_data_age_days):
            stale_sources.add(anchor.provenance.source)

    anchor_groups = cluster_anchors(
        anchors,
        config.cluster_radius_miles,
        config.cluster_min_members,
        config.allow_singleton_clusters,
    )
    cluster_of = {a.id: i for i, members in enumerate(anchor_groups) for a in members}
    anchor_parcel_ids = {a.parcel_id for a in anchors if a.parcel_id}

    # Every parcel within the radius of any clustered anchor, with all the anchors it sits near.
    nearby: dict[str, tuple[Parcel, list[tuple[AnchorHome, float]]]] = {}
    for members in anchor_groups:
        for anchor in members:
            for parcel in parcel_provider.fetch_parcels_near(
                config.market, anchor.lat, anchor.lon, config.adjacent_radius_feet
            ):
                if parcel.parcel_id in anchor_parcel_ids:
                    continue
                distance = haversine_ft(anchor.lat, anchor.lon, parcel.lat, parcel.lon)
                nearby.setdefault(parcel.parcel_id, (parcel, []))[1].append((anchor, distance))

    stats = lot_stats(lot_sales or [], config) if config.builder_offers else {}
    if config.builder_offers and not stats:
        notes.append("No builder lot purchases on file for this market, so builder offers are not estimated.")

    review_queue: list[OwnershipClassification] = []
    per_cluster: dict[int, list[Candidate]] = {}
    for parcel, near in nearby.values():
        near.sort(key=lambda t: t[1])
        anchor, distance = near[0]

        if parcel.year_built is None or parcel.year_built > config.candidate_max_year_built:
            continue
        value, value_source, bad_value = choose_value(parcel, min_plausible)
        if value is None or value > value_cap:
            continue
        if _is_stale(parcel.provenance.retrieved_at, config.max_data_age_days):
            stale_sources.add(parcel.provenance.source)

        ownership = classify_owner(parcel.owner_name)
        if ownership.needs_review:
            review_queue.append(ownership)
        if not is_eligible(ownership, config.include_trusts, config.exclude_corporate_owners):
            continue

        anchor_top = max(a.price for a, _ in near)
        score, breakdown, flags, hold = score_parcel(
            parcel, ownership, value, bad_value, anchor_top, distance, config, today
        )
        group, basis = group_of(
            address=parcel.address,
            zip_code=parcel.zip_code,
            lon=parcel.lon,
            lot_size_sqft=parcel.lot_size_sqft,
            estimated_value=parcel.estimated_value,
            last_sale_price=parcel.last_sale_price,
            last_sale_date=parcel.last_sale_date,
        )
        offer = (
            builder_offer(
                parcel.zip_code,
                parcel.lot_size_sqft,
                value,
                statistics.median(a.price for a, _ in near),
                stats,
                config,
            )
            if stats
            else None
        )
        per_cluster.setdefault(cluster_of[anchor.id], []).append(
            Candidate(
                parcel=parcel,
                ownership=ownership,
                nearest_anchor_id=anchor.id,
                distance_to_anchor_ft=round(distance, 1),
                nearby_anchors=[(a.id, round(d, 1)) for a, d in near],
                anchor_top_price=anchor_top,
                value_used=value,
                value_source=value_source,
                value_gap=round(max(anchor_top - value, 0.0), 2),
                years_owned=round(hold, 1) if hold is not None else None,
                group=group,
                group_basis=basis,
                flags=flags,
                score=score,
                score_breakdown=breakdown,
                builder_offer=offer,
            )
        )

    clusters: list[Cluster] = []
    for index, members in enumerate(anchor_groups):
        candidates = sorted(per_cluster.get(index, []), key=lambda c: (-c.score, c.distance_to_anchor_ft))
        centroid_lat, centroid_lon = centroid(members)
        clusters.append(
            Cluster(
                id=f"cluster-{index + 1}",
                anchor_ids=sorted(a.id for a in members),
                anchors=members,
                centroid_lat=centroid_lat,
                centroid_lon=centroid_lon,
                bbox=bbox(members),
                avg_anchor_price=sum(a.price for a in members) / len(members),
                is_singleton=len(members) == 1,
                candidates=candidates[: config.max_candidates_per_cluster],
            )
        )
    clusters.sort(key=lambda c: -max((x.score for x in c.candidates), default=0))

    summary = RunSummary(
        market=config.market,
        generated_at=datetime.now(timezone.utc),
        config=config.model_dump(),
        anchors_found=len(anchors),
        clusters_found=len(clusters),
        parcels_scanned=len(nearby),
        candidates_returned=sum(len(c.candidates) for c in clusters),
        stale_sources=sorted(stale_sources),
        review_queue=review_queue,
        anchor_min_price_used=bar_used,
        anchors_excluded=excluded,
        lot_sales_used=stats["*"].count if "*" in stats else 0,
        notes=notes,
    )
    return RunResult(summary=summary, clusters=clusters)
