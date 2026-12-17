from typing import Protocol, runtime_checkable

from app.models import AnchorHome, LotSale, Parcel


@runtime_checkable
class ListingProvider(Protocol):
    """Source of new-construction ultra-luxury listings/sales."""

    name: str

    def fetch_anchors(self, market: str, min_price: float, min_year_built: int) -> list[AnchorHome]:
        ...


@runtime_checkable
class ParcelProvider(Protocol):
    """Source of parcel geometry, valuation and ownership-of-record."""

    name: str

    def fetch_parcels_near(self, market: str, lat: float, lon: float, radius_ft: float) -> list[Parcel]:
        ...


@runtime_checkable
class LotSalesProvider(Protocol):
    """Source of what builders paid for lots before building new."""

    name: str

    def fetch_lot_sales(self, market: str) -> list[LotSale]:
        ...
