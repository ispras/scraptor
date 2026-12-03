"""Shared input types for experimental models."""

from typing import TypedDict


class SeedPage(TypedDict):
    uuid: str
    html: str
