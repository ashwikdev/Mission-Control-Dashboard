from __future__ import annotations


def test_normalization_helpers_preserve_values():
    from etl.CRD import clean_text, home_list, normalize, parent_id, status_meta

    assert normalize("  Open  ") == "open"
    assert clean_text("  Root cause  ") == "Root cause"
    assert clean_text("  ") is None
    assert status_meta({"status": {"status": "Closed", "type": "done", "color": "#fff"}}) == (
        "Closed",
        "completed",
        "#fff",
    )
    assert parent_id({"parent": {"id": "parent-1"}}) == "parent-1"
    assert home_list({"list": {"id": "list-1", "name": "Web"}}) == ("list-1", "Web")


def test_record_hash_changes_only_for_meaningful_fields():
    from etl.CRD import record_hash

    record = {"title": "Bug", "raw_status": "Open", "locations": [{"list_id": "1"}]}
    same_meaning = {**record, "locations": [{"list_id": "2"}]}
    changed = {**record, "raw_status": "Closed"}

    assert record_hash(record) == record_hash(same_meaning)
    assert record_hash(record) != record_hash(changed)


def test_ai_source_hash_ignores_sync_timestamps_but_tracks_analysis_fields():
    from etl.normalization import ai_source_hash

    record = {"title": "Bug", "description": "Observed symptom", "rca_text": "Cause", "last_seen_at": "one"}
    volatile_change = {**record, "last_seen_at": "two"}
    relevant_change = {**record, "rca_text": "Better documented cause"}

    assert ai_source_hash(record) == ai_source_hash(volatile_change)
    assert ai_source_hash(record) != ai_source_hash(relevant_change)


def test_merge_task_prefers_newest_payload_and_combines_custom_fields():
    from etl.CRD import merge_task

    older = {
        "id": "task-1",
        "name": "Old title",
        "date_updated": "100",
        "custom_fields": [{"id": "rca", "value": "old"}, {"id": "ca", "value": "keep"}],
    }
    newer = {
        "id": "task-1",
        "name": "New title",
        "date_updated": "200",
        "custom_fields": [{"id": "rca", "value": "new"}],
    }

    merged = merge_task(older, newer)
    fields = {item["id"]: item["value"] for item in merged["custom_fields"]}
    assert merged["name"] == "New title"
    assert fields == {"rca": "new", "ca": "keep"}
