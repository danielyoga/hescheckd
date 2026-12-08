"""Paid third-party provider (Bright Data / Apify actors etc.). Stub only:
pick a provider first, then map its output to Evidence. Env: HESCHECKD_PROVIDER_KEY."""
from __future__ import annotations
import os
from ..models import Evidence
from .base import Adapter


class ProviderAdapter(Adapter):
    origin = "provider"

    def __init__(self, source: str):
        self.source = source

    async def fetch(self, tag: str) -> Evidence:
        if not os.environ.get("HESCHECKD_PROVIDER_KEY"):
            return self.unavailable(tag, "HESCHECKD_PROVIDER_KEY not set (adapter disabled)")
        return self.unavailable(tag, "provider mapping not implemented; choose a provider first")
