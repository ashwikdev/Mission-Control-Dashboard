from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

import secrets_local


def get_connection() -> psycopg.Connection[Any]:
    return psycopg.connect(
        host=secrets_local.POSTGRES_HOST,
        port=secrets_local.POSTGRES_PORT,
        dbname=secrets_local.POSTGRES_DB,
        user=secrets_local.POSTGRES_USER,
        password=secrets_local.POSTGRES_PASSWORD,
        row_factory=dict_row,
    )


@contextmanager
def transaction() -> Iterator[psycopg.Connection[Any]]:
    with get_connection() as connection:
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
