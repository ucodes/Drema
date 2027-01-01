"""FastAPI-приложение для Mini App."""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, album, care, children, development, family, me, sleep, stats
from app.config import settings

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Дрёма API", version="1.0.0", docs_url="/api/docs" if settings.debug else None,
              openapi_url="/api/openapi.json" if settings.debug else None)

if settings.debug:
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

for r in (me.router, children.router, sleep.router, stats.router, care.router, development.router, album.router,
          family.router, admin.router):
    app.include_router(r)
