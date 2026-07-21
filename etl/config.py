"""ETL command-line and runtime settings."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from uuid import UUID

import secrets_local

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGGER = logging.getLogger("crd_v4_sync")
logging.basicConfig(
    level=getattr(
        logging,
        str(getattr(secrets_local, "CRD_LOG_LEVEL", "INFO")).upper(),
        logging.INFO,
    ),
    format="%(asctime)s | %(levelname)s | %(message)s",
)

ALLOW_EMPTY_SYNC = bool(getattr(secrets_local, "CRD_ALLOW_EMPTY_SYNC", False))
WRITE_JSON_SNAPSHOT = bool(getattr(secrets_local, "CRD_WRITE_JSON_SNAPSHOT", True))
JSON_OUTPUT_DIR = Path(
    getattr(secrets_local, "CRD_JSON_OUTPUT_DIR", PROJECT_ROOT / "snapshots")
).expanduser()
INCLUDE_SUBTASKS = bool(getattr(secrets_local, "CRD_INCLUDE_SUBTASKS", True))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Synchronize one onboarded CRD project")
    parser.add_argument("--project-id", required=True, type=UUID)
    parser.add_argument("--allow-empty", action="store_true")
    parser.add_argument("--no-json", action="store_true")
    return parser.parse_args()
