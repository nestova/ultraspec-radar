import csv
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.models import AnchorHome, Candidate, Cluster, RunResult

COLUMNS = [
    "cluster_id",
    "group",
    "group_basis",
    "address",
    "city",
    "state",
    "zip_code",
    "parcel_id",
    "owner_name",
    "ownership_type",
    "owner_occupied",
    "needs_review",
    "year_built",
    "lot_size_sqft",
    "estimated_value",
    "value_used",
    "value_source",
    "last_sale_price",
    "last_sale_date",
    "years_owned",
    "equity",
    "loan_balance",
    "mls_status",
    "distance_to_anchor_ft",
    "nearest_anchor_id",
    "nearest_anchor_address",
    "anchor_top_price",
    "value_gap",
    "score",
    "flags",
    "builder_price_likely",
    "builder_price_low",
    "builder_price_high",
    "builder_verdict",
    "assessor_url",
    "source",
    "retrieved_at",
]

VERDICT_LABEL = {
    "pitch": "Pitch: builder price above value",
    "close": "Close: works if the seller is motivated",
    "above": "Value above what builders likely pay",
}


def _rows(result: RunResult) -> list[tuple[Cluster, Candidate, AnchorHome]]:
    rows = []
    for cluster in result.clusters:
        anchors = {a.id: a for a in cluster.anchors}
        for candidate in cluster.candidates:
            rows.append((cluster, candidate, anchors[candidate.nearest_anchor_id]))
    return rows


def _anchor_name(anchor: AnchorHome) -> str:
    return anchor.site_label or anchor.address


def candidates_to_csv(result: RunResult) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
    writer.writeheader()
    for cluster, candidate, anchor in _rows(result):
        parcel = candidate.parcel
        offer = candidate.builder_offer
        writer.writerow(
            {
                "cluster_id": cluster.id,
                "group": candidate.group,
                "group_basis": candidate.group_basis,
                "address": parcel.address,
                "city": parcel.city,
                "state": parcel.state,
                "zip_code": parcel.zip_code,
                "parcel_id": parcel.parcel_id,
                "owner_name": parcel.owner_name,
                "ownership_type": candidate.ownership.ownership_type,
                "owner_occupied": parcel.owner_occupied,
                "needs_review": candidate.ownership.needs_review,
                "year_built": parcel.year_built,
                "lot_size_sqft": parcel.lot_size_sqft,
                "estimated_value": parcel.estimated_value,
                "value_used": candidate.value_used,
                "value_source": candidate.value_source,
                "last_sale_price": parcel.last_sale_price,
                "last_sale_date": parcel.last_sale_date,
                "years_owned": candidate.years_owned,
                "equity": parcel.equity,
                "loan_balance": parcel.loan_balance,
                "mls_status": parcel.mls_status,
                "distance_to_anchor_ft": candidate.distance_to_anchor_ft,
                "nearest_anchor_id": candidate.nearest_anchor_id,
                "nearest_anchor_address": _anchor_name(anchor),
                "anchor_top_price": candidate.anchor_top_price,
                "value_gap": candidate.value_gap,
                "score": candidate.score,
                "flags": "; ".join(candidate.flags),
                "builder_price_likely": offer.likely if offer else None,
                "builder_price_low": offer.low if offer else None,
                "builder_price_high": offer.high if offer else None,
                "builder_verdict": offer.verdict if offer else None,
                "assessor_url": parcel.assessor_url,
                "source": parcel.provenance.source,
                "retrieved_at": parcel.provenance.retrieved_at.isoformat(),
            }
        )
    return buffer.getvalue()


_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="1F4E5F")
_TITLE_FONT = Font(bold=True, size=13)
_MONEY = "$#,##0"


def _table(ws, r0: int, title: str, headers: list[str], data: list[list], money: tuple[int, ...] = ()) -> int:
    ws.cell(r0, 1, title).font = _TITLE_FONT
    for j, header in enumerate(headers, 1):
        cell = ws.cell(r0 + 1, j, header)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for i, row in enumerate(data):
        for j, value in enumerate(row, 1):
            cell = ws.cell(r0 + 2 + i, j, value)
            if j in money:
                cell.number_format = _MONEY
    return r0 + 2 + len(data) + 2


def _widths(ws, widths: list[int]) -> None:
    for j, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = width


def run_to_xlsx(result: RunResult, top_per_group: int = 25) -> bytes:
    """Workbook in the field layout: Prime Teardowns, Round 1, Round 2, Clusters and Builder Offers."""
    summary = result.summary
    rows = _rows(result)
    groups = sorted({c.group for _, c, _ in rows}) or [""]
    anchors = [a for cluster in result.clusters for a in cluster.anchors]

    wb = Workbook()

    ws = wb.active
    ws.title = "Prime Teardowns"
    ws.cell(1, 1, f"{summary.market}: prime teardowns near new builds").font = Font(bold=True, size=14)
    ws.cell(
        2,
        1,
        f"Anchors: built {summary.config['anchor_min_year_built']}+ worth "
        f"${summary.anchor_min_price_used:,.0f}+. Candidates: built "
        f"{summary.config['candidate_max_year_built']} or earlier within "
        f"{summary.config['adjacent_radius_feet']:g} ft. Score 0-100: price spread 35, lot 20, age 15, "
        "distance 15, years owned 10, absentee 5, minus recent entity buyers, pending sales and bad values.",
    )
    headers = [
        "Rank",
        "Teardown address",
        "Score",
        "Price spread vs anchor",
        "Value used",
        "Lot sf",
        "Year built",
        "Nearest anchor",
        "Feet to anchor",
        "Anchor top price",
        "Owner",
        "Occupancy",
        "Last sale",
        "Last sale price",
        "Likely builder price",
        "Flags",
        "Group basis",
    ]
    r = 4
    for group in groups:
        picked = sorted(
            (c for _, c, _ in rows if c.group == group and c.value_source == "estimate"),
            key=lambda c: -c.score,
        )[:top_per_group]
        anchor_by_id = {a.id: a for a in anchors}
        data = [
            [
                i + 1,
                c.parcel.address,
                c.score,
                c.value_gap,
                c.value_used,
                c.parcel.lot_size_sqft,
                c.parcel.year_built,
                _anchor_name(anchor_by_id[c.nearest_anchor_id]),
                c.distance_to_anchor_ft,
                c.anchor_top_price,
                c.parcel.owner_name,
                "Absentee" if c.parcel.owner_occupied is False else "Owner-occupied",
                c.parcel.last_sale_date or "None recorded",
                c.parcel.last_sale_price,
                c.builder_offer.likely if c.builder_offer else None,
                "; ".join(c.flags),
                c.group_basis,
            ]
            for i, c in enumerate(picked)
        ]
        r = _table(ws, r, f"{group or 'All'}: top {top_per_group}", headers, data, money=(4, 5, 10, 14, 15))
    _widths(ws, [6, 26, 8, 14, 13, 9, 9, 30, 9, 14, 30, 15, 13, 14, 14, 50, 44])
    ws.freeze_panes = "C4"

    ws = wb.create_sheet("Round 1")
    headers = [
        "Address",
        "Zip",
        "Group",
        "Year built",
        "Bldg sf",
        "Lot sf",
        "Est. value",
        "Value used",
        "Last sale price",
        "Last sale",
        "Est. equity",
        "Loan bal.",
        "Owner",
        "Ownership",
        "Occupancy",
        "MLS status",
        "Nearest anchor",
        "Feet",
        "All anchors within radius",
        "Score",
        "Flags",
    ]
    anchor_by_id = {a.id: a for a in anchors}
    data = [
        [
            c.parcel.address,
            c.parcel.zip_code,
            c.group,
            c.parcel.year_built,
            c.parcel.building_sqft,
            c.parcel.lot_size_sqft,
            c.parcel.estimated_value,
            c.value_used,
            c.parcel.last_sale_price,
            c.parcel.last_sale_date,
            c.parcel.equity,
            c.parcel.loan_balance,
            c.parcel.owner_name,
            c.ownership.ownership_type,
            "Absentee" if c.parcel.owner_occupied is False else "Owner-occupied",
            (c.parcel.mls_status or "").replace("_", " ").title(),
            _anchor_name(anchor),
            c.distance_to_anchor_ft,
            "; ".join(
                f"{_anchor_name(anchor_by_id[k])} ({d:.0f} ft)"
                for k, d in c.nearby_anchors
                if k in anchor_by_id
            ),
            c.score,
            "; ".join(c.flags),
        ]
        for _, c, anchor in sorted(rows, key=lambda t: -t[1].score)
    ]
    _table(ws, 1, f"Round 1: all {len(data)} candidates", headers, data, money=(7, 8, 9, 11, 12))
    _widths(ws, [26, 7, 11, 9, 8, 8, 13, 13, 13, 11, 13, 12, 30, 11, 14, 14, 30, 7, 60, 7, 50])
    ws.freeze_panes = "B3"

    ws = wb.create_sheet("Round 2")
    counts: dict[str, int] = {}
    for _, c, _ in rows:
        counts[c.nearest_anchor_id] = counts.get(c.nearest_anchor_id, 0) + 1
    headers = [
        "Anchor",
        "Address",
        "Status",
        "Anchor price",
        "Est. value",
        "Last sale price",
        "Last sale",
        "List price",
        "Year built",
        "Use",
        "Bldg sf",
        "Lot sf",
        "Teardowns nearby",
        "Group basis",
    ]
    r = 1
    for group in sorted({a.group or "" for a in anchors}) or [""]:
        data = [
            [
                a.id,
                _anchor_name(a),
                a.status.replace("_", " ").title(),
                a.price,
                a.estimated_value,
                a.last_sale_price,
                a.last_sale_date,
                a.list_price,
                a.year_built,
                a.property_type,
                a.building_sqft,
                a.lot_size_sqft,
                counts.get(a.id, 0),
                a.group_basis,
            ]
            for a in sorted((a for a in anchors if (a.group or "") == group), key=lambda a: -a.price)
        ]
        r = _table(ws, r, f"{group or 'All'} anchors ({len(data)})", headers, data, money=(4, 5, 6, 8))
    if summary.anchors_excluded:
        _table(ws, r, "Anchors left out", ["Why"], [[x] for x in summary.anchors_excluded])
    _widths(ws, [8, 36, 18, 14, 13, 14, 11, 13, 9, 22, 8, 8, 12, 44])

    ws = wb.create_sheet("Clusters")
    headers = [
        "Cluster",
        "Anchor",
        "Anchor status",
        "Anchor price",
        "Teardown address",
        "Feet",
        "Year built",
        "Lot sf",
        "Value used",
        "Spread",
        "Owner",
        "Score",
    ]
    data = []
    for cluster in result.clusters:
        names = ", ".join(_anchor_name(a) for a in cluster.anchors)
        for c in cluster.candidates:
            anchor = anchor_by_id[c.nearest_anchor_id]
            data.append(
                [
                    cluster.id,
                    names if len(cluster.anchors) > 1 else _anchor_name(anchor),
                    anchor.status.replace("_", " ").title(),
                    anchor.price,
                    c.parcel.address,
                    c.distance_to_anchor_ft,
                    c.parcel.year_built,
                    c.parcel.lot_size_sqft,
                    c.value_used,
                    c.value_gap,
                    c.parcel.owner_name,
                    c.score,
                ]
            )
    _table(
        ws,
        1,
        f"Clusters ({len(result.clusters)}): each anchor group with its nearby teardowns",
        headers,
        data,
        money=(4, 9, 10),
    )
    _widths(ws, [10, 40, 16, 14, 26, 7, 9, 8, 13, 13, 30, 7])

    ws = wb.create_sheet("Builder Offers")
    ws.cell(1, 1, "What a builder would likely pay for each teardown").font = Font(bold=True, size=14)
    ws.cell(
        2,
        1,
        f"Based on {summary.lot_sales_used} recorded builder/developer lot purchases. Two checks: lot "
        "comps per lot sf in the same zip (kept within its 25th-75th pct), and the price of the new builds "
        "nearby times the lot share builders paid. Estimates only, not appraisals.",
    )
    headers = [
        "Teardown address",
        "Zip",
        "Value used",
        "Likely builder price",
        "Low",
        "High",
        "Likely minus value",
        "Read",
        "Lot sf",
        "Year built",
        "Median new-build price nearby",
        "Comps",
        "Owner",
        "Score",
    ]
    offered = sorted((c for _, c, _ in rows if c.builder_offer), key=lambda c: -c.builder_offer.gap_to_value)
    data = [
        [
            c.parcel.address,
            c.parcel.zip_code,
            c.value_used,
            c.builder_offer.likely,
            c.builder_offer.low,
            c.builder_offer.high,
            c.builder_offer.gap_to_value,
            VERDICT_LABEL[c.builder_offer.verdict],
            c.parcel.lot_size_sqft,
            c.parcel.year_built,
            c.builder_offer.finished_price,
            f"{c.builder_offer.comps_used} ({c.builder_offer.comps_scope})",
            c.parcel.owner_name,
            c.score,
        ]
        for c in offered
    ]
    _table(ws, 4, f"Builder offers ({len(data)})", headers, data, money=(3, 4, 5, 6, 7, 11))
    _widths(ws, [26, 7, 13, 14, 13, 13, 14, 38, 8, 9, 16, 16, 30, 7])

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
