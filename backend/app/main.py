from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

from app.config import SearchConfig
from app.export import candidates_to_csv, run_to_xlsx
from app.models import OwnerContact, RunResult
from app.pipeline import run_pipeline
from app.providers import (
    FixtureLotSalesProvider,
    MissingCredentialsError,
    available_markets,
    get_listing_provider,
    get_parcel_provider,
    get_skip_trace_provider,
    market_meta,
)

app = FastAPI(title="UltraSpec Radar", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/markets")
def markets() -> list[dict]:
    return available_markets()


@app.get("/api/config/defaults", response_model=SearchConfig)
def config_defaults() -> SearchConfig:
    return SearchConfig()


def _resolve_source(source: str, market: str) -> str:
    """'auto' reads an imported field pull when the market has one, otherwise the live county data."""
    if source != "auto":
        return source
    return "fixture" if market_meta(market)["imported"] else "miami-dade"


def _run(config: SearchConfig, listing_source: str = "auto", parcel_source: str = "auto") -> RunResult:
    listing_source = _resolve_source(listing_source, config.market)
    parcel_source = _resolve_source(parcel_source, config.market)
    try:
        meta = market_meta(config.market)
        lot_sales = FixtureLotSalesProvider().fetch_lot_sales(config.market) if meta["imported"] else []
        return run_pipeline(
            config,
            get_listing_provider(listing_source),
            get_parcel_provider(parcel_source),
            lot_sales=lot_sales,
            grouping=meta["grouping"],
            market_defaults=meta["defaults"],
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MissingCredentialsError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (NotImplementedError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class SkipTraceRequest(BaseModel):
    parcel_id: str | None = None
    address: str
    city: str
    state: str
    zip_code: str = ""


@app.post("/api/skip-trace", response_model=OwnerContact)
def skip_trace(req: SkipTraceRequest) -> OwnerContact:
    """Skip trace a property address to get the owner's phone numbers and emails."""
    try:
        provider = get_skip_trace_provider("tracerfy")
        contact = provider.skip_trace(req.address, req.city, req.state, req.zip_code)
        contact.parcel_id = req.parcel_id
        return contact
    except MissingCredentialsError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/run", response_model=RunResult)
def run(config: SearchConfig, listing_source: str = "auto", parcel_source: str = "auto") -> RunResult:
    return _run(config, listing_source, parcel_source)


@app.post("/api/run/export.csv", response_class=PlainTextResponse)
def run_export(
    config: SearchConfig, listing_source: str = "auto", parcel_source: str = "auto"
) -> PlainTextResponse:
    csv_text = candidates_to_csv(_run(config, listing_source, parcel_source))
    return PlainTextResponse(
        csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="ultraspec-{config.market}.csv"'},
    )


XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@app.post("/api/run/export.xlsx")
def run_export_xlsx(
    config: SearchConfig, listing_source: str = "auto", parcel_source: str = "auto"
) -> Response:
    content = run_to_xlsx(_run(config, listing_source, parcel_source))
    return Response(
        content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="ultraspec-{config.market}.xlsx"'},
    )
