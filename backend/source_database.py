"""Explicit source-database boundary for AI workers."""

from .database import get_connection

__all__ = ["get_connection"]
