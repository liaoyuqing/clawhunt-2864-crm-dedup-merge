"""FastAPI application entry point."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from .api.contacts import router as contacts_router
from .services.merge import MergeError

app = FastAPI(title="CRM Contact Dedup & Merge", version="0.1.0")
app.include_router(contacts_router)


@app.exception_handler(MergeError)
async def merge_error_handler(request: Request, exc: MergeError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(
            {
                "detail": {
                    "code": exc.code,
                    "message": str(exc),
                    "conflicts": exc.conflicts,
                }
            }
        ),
    )


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}
