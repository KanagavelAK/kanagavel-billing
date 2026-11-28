import asyncio
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.auth.router import router as auth_router
from app.backup.router import daily_backups
from app.backup.router import router as backups_router
from app.billing.states import STATES
from app.bills.models import Bill
from app.bills.router import router as bills_router
from app.bills.sending import router as bill_sending_router
from app.bills.service import lines_allowed_from, sync_all_bills
from app.business.router import router as business_router
from app.core import clock
from app.core.config import get_settings
from app.core.db import get_db, get_engine
from app.excel.repair import repair_saved_bills
from app.importer.router import router as import_router
from app.mail.router import router as email_settings_router
from app.mail.router import sent_router as sent_emails_router
from app.materials.router import router as materials_router
from app.parties.router import companies_router, suppliers_router
from app.payments.router import router as payments_router
from app.purchases.gst_router import router as purchase_gst_router
from app.purchases.router import router as purchases_router
from app.reports.router import router as reports_router
from app.setup.router import router as setup_router

log = logging.getLogger(__name__)


def _recent_bill_files(timezone: str) -> set[str]:
    """Bills from the last 6 months: the only saved files that get the spacing fixes."""
    try:
        since = lines_allowed_from(clock.local_today(timezone))
        with Session(get_engine()) as db:
            return set(db.scalars(select(Bill.file_path).where(Bill.bill_date >= since)))
    except Exception:  # noqa: BLE001 - no database yet: leave every file's layout alone
        log.warning("Could not read the bills for the spacing fixes", exc_info=True)
        return set()


def _tidy_saved_bills(data_dir: Path, timezone: str) -> None:
    # Bills saved before the template fix still have a line through the address.
    repair_saved_bills(data_dir, _recent_bill_files(timezone))
    sync_all_bills(data_dir)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.dependency_overrides.get(get_settings, get_settings)()  # tests use a temp dir
    # This reads every saved bill: minutes on a slow disk just after Windows starts. It runs
    # alongside, so the app opens at once.
    threading.Thread(
        target=_tidy_saved_bills, args=(settings.data_dir, settings.timezone), daemon=True
    ).start()
    daily = asyncio.create_task(daily_backups(settings)) if settings.auto_backup else None
    yield
    if daily:
        daily.cancel()


app = FastAPI(
    title="Kanagavel Billing",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",  # keeps reset tokens out of Referer headers
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'"
    ),
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


app.include_router(setup_router)
app.include_router(auth_router)
app.include_router(business_router)
app.include_router(companies_router)
app.include_router(suppliers_router)
app.include_router(materials_router)
app.include_router(bills_router)
app.include_router(payments_router)
app.include_router(purchases_router)
app.include_router(purchase_gst_router)
app.include_router(reports_router)
app.include_router(backups_router)
app.include_router(bill_sending_router)
app.include_router(email_settings_router)
app.include_router(sent_emails_router)
app.include_router(import_router)


@app.get("/api/states", tags=["states"], dependencies=[Depends(current_user)])
def list_states() -> list[dict[str, str]]:
    return [{"code": code, "name": name} for code, name in STATES.items()]


@app.get("/api/health", tags=["health"])
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


def _mount_frontend(dist: Path) -> None:
    """Serve the built React app; unknown non-API paths get index.html (client routing)."""
    index = dist / "index.html"
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (dist / path).resolve()
        if path and file.is_file() and file.is_relative_to(dist.resolve()):
            return FileResponse(file)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


_dist = get_settings().frontend_dist
if _dist and (_dist / "index.html").is_file():
    _mount_frontend(_dist)
