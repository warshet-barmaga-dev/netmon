import json
from backup.backup import record
from collector.main import update_backups, REGISTRY

def test_failure_keeps_last_success_and_is_exported(tmp_path):
    f = tmp_path / "status" / "backup.json"
    record(f, "sw1", True, now=1000)
    record(f, "sw2", True, now=1000)
    record(f, "sw1", False, now=2000)
    data = json.loads(f.read_text())
    assert data["sw1"] == {"ok": False, "last_success": 1000, "last_run": 2000}
    assert data["sw2"]["ok"] is True
    update_backups(f)
    get = REGISTRY.get_sample_value
    assert get("backup_ok", {"device": "sw1"}) == 0
    assert get("backup_last_success_timestamp_seconds", {"device": "sw1"}) == 1000

def test_missing_file_exports_nothing(tmp_path):
    update_backups(tmp_path / "none.json")
    assert REGISTRY.get_sample_value("backup_ok", {"device": "sw1"}) is None
