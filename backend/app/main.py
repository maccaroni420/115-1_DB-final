"""FastAPI 應用程式入口。

啟動（在 backend/ 目錄下）：
    uvicorn app.main:app --reload --port 8000
API 文件：http://localhost:8000/api/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import errors, mongo
from .config import settings
from .db import pool
from .routers import (
    admin, animals, assistant, auth, events, pets, products, recommendations, reference, staff, summaries,
    transfers,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool.open(wait=True)
    mongo.ensure_indexes()
    yield
    pool.close()


app = FastAPI(
    title="寵物飼料推薦 × 收容所照護平台 API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)
errors.register(app)

for module in (auth, reference, products, animals, pets, recommendations, summaries, transfers, staff, admin, events,
               assistant):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health", tags=["系統"])
def health():
    with pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}
