"""Connections to the separate AI-results database."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.rows import dict_row

from .config import (
    AI_DB_CONNECT_TIMEOUT,
    AI_DB_HOST,
    AI_DB_NAME,
    AI_DB_PASSWORD,
    AI_DB_PORT,
    AI_DB_USER,
)


def get_ai_connection() -> psycopg.Connection[Any]:
    return psycopg.connect(
        host=AI_DB_HOST,
        port=AI_DB_PORT,
        dbname=AI_DB_NAME,
        user=AI_DB_USER,
        password=AI_DB_PASSWORD,
        connect_timeout=AI_DB_CONNECT_TIMEOUT,
        row_factory=dict_row,
    )
