import csv
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

import modbus_helpers
from modbus_prefs import PreferencesStore
from modbus_scanner_app import ModbusScannerApp


def test_recover_damaged_preferences(tmp_path):
    path = tmp_path / "preferences.json"
    path.write_bytes(b'{"profiles":')
    store = PreferencesStore(path)
    assert store.warning and store.data == {}
    store.set_theme("dark")
    store.save()
    assert PreferencesStore(path).get_theme() == "dark"
    assert next(tmp_path.glob("*.bak")).read_bytes() == b'{"profiles":'


def test_legacy_settings_migration(tmp_path):
    path = tmp_path / "preferences.json"
    serial = dict(port="COM7", baudrate=9600, bytesize=8, parity="N", stopbits=1, timeout=1)
    tcp = dict(transport="tcp", host="localhost", tcp_port=502, timeout=1)
    path.write_text(json.dumps(dict(profiles={"Pump": serial, "Gateway": tcp},
                                    last_used_scan=serial, last_used_read=serial)))
    store = PreferencesStore(path)
    expected = dict(serial, transport="rtu")
    assert store.get_profiles() == {"Pump": expected, "Gateway": tcp}
    assert store.get_last_used_scan() == store.get_last_used_read() == expected
    store.save()
    assert PreferencesStore(path).get_profiles() == store.get_profiles()


def test_atomic_save_error(tmp_path, monkeypatch):
    path = tmp_path / "preferences.json"
    store = PreferencesStore(path)
    store.set_profiles({"A": {"port": "COM7"}})
    store.save()
    monkeypatch.setattr(Path, "replace", Mock(side_effect=PermissionError("locked")))
    store.set_profiles({})
    with pytest.raises(PermissionError):
        store.save()
    assert "A" in PreferencesStore(path).get_profiles()
    assert list(tmp_path.iterdir()) == [path]


def test_unique_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(modbus_helpers, "default_results_path", lambda: tmp_path / "same.txt")
    first = modbus_helpers.auto_save("one")
    second = modbus_helpers.auto_save("two")
    assert first.read_text() == "one"
    assert second.read_text() == "two"


def test_report_metadata(tmp_path):
    app = object.__new__(ModbusScannerApp)
    app.scan_timestamp = "2026-01-01T11:00:00+03:00"
    app.scan_outcome = "cancelled"
    app.last_config = dict(port="COM7", start_address=1, end_address=8)
    app.scan_results = [dict(address=1, status="responded", response_time_ms=2, details=[1, 2]),
                        dict(address=2, status="error", response_time_ms=4, details='a, "b"\\nline')]
    app.scan_lines = ["log"]
    app.last_summary = dict(responded=1, errors=1)
    app._save_results_csv(tmp_path / "test.csv")
    app._save_results_json(tmp_path / "test.json")
    with (tmp_path / "test.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    payload = json.loads((tmp_path / "test.json").read_text(encoding="utf-8"))
    assert payload["results"] == app.scan_results
    assert rows[0]["port"] == "COM7" and rows[1]["end_address"] == "8"
    assert rows[1]["details"] == app.scan_results[1]["details"]
    assert rows[0]["timestamp"] == payload["timestamp"] == app.scan_timestamp
    assert rows[1]["outcome"] == payload["outcome"] == "cancelled"
