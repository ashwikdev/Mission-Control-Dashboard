#!/usr/bin/env python3
"""Stable command-line entry point for project-aware ClickUp synchronization."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Re-export the pre-split public helpers for compatibility with tests and tools.
from etl.config import ALLOW_EMPTY_SYNC, WRITE_JSON_SNAPSHOT, parse_args
from etl.discovery_store import save_discovery
from etl.extraction import collect_records, custom_filter, fetch_option_tasks, mapping_index, merge_task
from etl.issue_store import existing_issue_count, replace_locations, snapshot_if_changed, upsert_issue
from etl.normalization import (
    ai_source_hash,
    clean_text,
    find_field,
    home_list,
    iso_or_none,
    normalize,
    parent_id,
    record_hash,
    status_meta,
    text_field,
    text_field_across_locations,
    timestamp_ms_to_utc,
    utc_now,
)
from etl.runner import run, write_snapshot
from etl.sync_store import (
    acquire_project_lock,
    finish_failure,
    finish_success,
    load_project,
    project_scope,
    release_project_lock,
    start_sync_run,
)


def main() -> int:
    args = parse_args()
    return run(
        args.project_id,
        allow_empty=bool(args.allow_empty or ALLOW_EMPTY_SYNC),
        write_json=bool(WRITE_JSON_SNAPSHOT and not args.no_json),
    )


if __name__ == "__main__":
    raise SystemExit(main())
