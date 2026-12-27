import csv
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

import modbus_scanner_app as gui
from modbus_prefs import PreferencesStore

pytestmark = pytest.mark.skipif(
    sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), reason="Run with xvfb-run on Linux"
)


@pytest.fixture(scope="module")
def root():
    window = gui.create_root()
    window.withdraw()
    yield window
    window.destroy()


@pytest.fixture
def app(root, tmp_path, monkeypatch):
    monkeypatch.setattr("serial.tools.list_ports.comports", lambda: [SimpleNamespace(device="COM7")])
    monkeypatch.setattr(gui, "PreferencesStore", lambda: PreferencesStore(tmp_path / "settings.json"))
    instance = gui.ModbusScannerApp(root)
    root.update_idletasks()
    yield instance
    for timer in root.tk.call("after", "info"):
        root.after_cancel(timer)
    for widget in root.winfo_children():
        widget.destroy()


def test_ui_initialization(app):
    assert app.notebook and app.logo_label
    assert app.logo_image.width() == 150
    assert str(app.logo_label.cget("image")) == str(app.logo_image)
    for mode in ("dark", "light"):
        app.apply_theme(mode)
        assert app.style.theme_use() == "clam"
        assert app.dark_mode_var.get() == (mode == "dark")
    assert app.get_connection_config()["port"] == "COM7"
    app.set_scan_config({"port": "COM4"})
    with pytest.raises(ValueError, match="unavailable"):
        app.get_connection_config()


@pytest.mark.parametrize("frozen", [False, True])
def test_windows_uses_application_icon(monkeypatch, frozen):
    from unittest.mock import Mock
    root = Mock()
    runtime = SimpleNamespace(platform="win32", executable="ModbusScanner.exe", frozen=frozen)
    monkeypatch.setattr(gui, "sys", runtime)
    gui.set_window_icon(root, object())
    icon = Path(gui.__file__).resolve().parent / "packaging" / "app.ico"
    root.iconbitmap.assert_called_once_with(default=runtime.executable if frozen else str(icon))
    root.iconphoto.assert_not_called()


@pytest.mark.parametrize("dpi", [96, 120, 144, 168, 192])
def test_windows_scaling(dpi):
    # Tk converts through millimeters and may report a fractional DPI.
    widget = SimpleNamespace(tk=SimpleNamespace(call=lambda *_: "win32"), winfo_fpixels=lambda _: dpi - 0.15)
    assert gui.display_scale(widget) == dpi / 96


def test_windows_dpi_before_tk(monkeypatch):
    import ctypes
    calls = []
    user32 = SimpleNamespace(IsProcessDPIAware=lambda: False, SetProcessDPIAware=lambda: calls.append("dpi"))
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(gui, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(gui.tk, "Tk", lambda: calls.append("tk"))
    gui.create_root()
    assert calls == ["dpi", "tk"]


def test_table_sizes_follow_display(app):
    scale = gui.display_scale(app.root)
    assert app.results_tree.column("status", "width") == round(130 * scale)
    assert app.read_tree.column("raw", "width") == round(240 * scale)
    for mode in ("dark", "light"):
        app.apply_theme(mode)
        assert int(app.style.lookup("Treeview", "rowheight")) == round(28 * scale)


def test_stale_results(app, monkeypatch):
    monkeypatch.setattr(gui.Operation, "start", lambda *args: None)
    config = dict(app.get_connection_config(), unit_id=1, read_type="holding_registers",
                  read_address=0, read_count=2, data_type="uint16", byte_order="big", word_order="big")
    sample = dict(type="read_result", unit_id=1, read_type="holding_registers", address=0,
                  count=2, registers=[33, 44], response_time_ms=2, timestamp="09:21:32")
    app._start_read_worker(config)
    app._handle_read_event(sample)
    assert len(app.read_tree.get_children()) == 2
    app._handle_read_event(dict(type="read_error", message="Timeout"))
    assert not app.read_tree.get_children()
    assert "09:21:32" in app.read_status_var.get()
    app._handle_read_event(sample)
    app._start_read_worker(dict(config, unit_id=2))
    assert not app.read_tree.get_children()
    app._handle_read_event(dict(type="read_error", message="Disconnected"))
    assert "09:21:32" not in app.read_status_var.get()
    app.read_polling = True
    app._handle_read_event(dict(type="read_done", outcome="failed", stopped=False))
    assert not app.read_polling and not app.read_running
    assert "Disconnected" in app.read_status_var.get()


def test_restore_settings_without_overwriting_named_profile(app):
    app.profile_combobox.set("Pump A")
    app._on_save_profile()
    app.set_scan_config(dict(app.get_scan_config(), baudrate=19200))
    fields = dict(unit_id=4, read_address=5, read_count=4, read_type="input_registers", data_type="float64",
                  byte_order="big", word_order="little", poll_interval_sec=1.5)
    app.set_read_fields(fields)
    app._persist_current_ui_state()
    app.prefs.load()
    app._init_preferences()
    assert app.profiles["Pump A"]["baudrate"] == 9600
    assert app.get_scan_config()["baudrate"] == 19200
    assert app.get_read_fields() == fields
    assert not app.read_running


def test_explicit_save_and_delete_failure(app, monkeypatch):
    from unittest.mock import Mock
    alert = Mock()
    monkeypatch.setattr(gui.messagebox, "showerror", alert)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *args: True)
    app.profile_combobox.set("Valid")
    app._on_save_profile()
    monkeypatch.setattr(app.prefs, "save", Mock(side_effect=PermissionError("locked")))
    app._on_delete_profile()
    assert "Valid" in app.profiles
    app.profile_combobox.set("Invalid")
    app._on_save_profile()
    assert "Invalid" not in app.profiles
    assert alert.call_count == 2


def children(parent):
    for child in parent.winfo_children():
        yield child
        yield from children(child)


def test_about_matches_documentation(app):
    from modbus_version import APP_VERSION
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    labels = [widget.cget("text") for widget in children(app.about_frame) if isinstance(widget, gui.ttk.Label)]
    disclaimer = (
        "Modbus Scanner is an open-source Modbus testing tool developed for field use. "
        "It is not part of Blue Star’s product or service portfolio."
    )
    assert disclaimer in labels
    assert disclaimer in readme
    assert f"Version: {APP_VERSION}" in labels
    assert readme.startswith(f"# Modbus Scanner {APP_VERSION}")
    assert "PIL" not in sys.modules and "ttkbootstrap" not in sys.modules


def test_offline_license_viewer(app, tmp_path, monkeypatch):
    project = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)  # The program may be launched from any working directory.
    button = next(w for w in children(app.about_frame)
                  if isinstance(w, gui.ttk.Button) and w.cget("text") == "Licenses and notices")
    button.invoke()
    button.invoke()
    dialogs = [w for w in children(app.about_frame) if isinstance(w, gui.tk.Toplevel)]
    assert len(dialogs) == 1
    dialog = dialogs[0]
    viewer = next(w for w in children(dialog) if isinstance(w, gui.tk.Text))
    selector = next(w for w in children(dialog) if isinstance(w, gui.ttk.Combobox))
    assert viewer.cget("state") == "disabled"
    content = viewer.get("1.0", "end-1c")
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.txt"):
        assert (project / name).read_text(encoding="utf-8").rstrip() in content
    assert "Third-party notices" in selector["values"]
    assert "1. PyModbus 2.5.3" in selector["values"]
    selector.current(len(selector["values"]) - 1)
    selector.event_generate("<<ComboboxSelected>>")
    close = next(w for w in children(dialog) if isinstance(w, gui.ttk.Button) and w.cget("text") == "Close")
    close.invoke()
    assert not dialog.winfo_exists()


def test_switch_and_restore_transports(app, monkeypatch):
    monkeypatch.setattr("serial.tools.list_ports.comports", lambda: [])
    widgets = list(children(app.settings_frame))
    selector = next(w for w in widgets if isinstance(w, gui.ttk.Combobox) and w.get() == "Modbus RTU")
    serial = next(w.master for w in widgets if isinstance(w, gui.ttk.Label) and w.cget("text") == "Port")
    tcp = next(w.master for w in widgets if isinstance(w, gui.ttk.Label) and w.cget("text") == "Host or IP")
    assert serial.winfo_manager() == "grid" and not tcp.winfo_manager()
    selector.set("Modbus TCP")
    selector.event_generate("<<ComboboxSelected>>")
    assert not serial.winfo_manager() and tcp.winfo_manager() == "grid"
    assert app.get_connection_config()["tcp_port"] == 502
    cfg = dict(app.get_scan_config(), host="localhost", tcp_port=1502, start_address=9, end_address=12)
    app.set_scan_config(cfg)
    app.profile_combobox.set("Gateway")
    app._on_save_profile()
    app._persist_current_ui_state()
    app.prefs.load()
    app._init_preferences()
    assert app.get_scan_config() == cfg == app.profiles["Gateway"]
    assert app.prefs.get_last_used_read()["transport"] == "tcp"
    assert "port" not in cfg
    selector.set("Modbus RTU")
    selector.event_generate("<<ComboboxSelected>>")
    assert serial.winfo_manager() == "grid" and not tcp.winfo_manager()
    with pytest.raises(ValueError, match="unavailable"):
        app.get_connection_config()


def wait_for(app, condition):
    deadline = time.monotonic() + 4
    while not condition() and time.monotonic() < deadline:
        app.root.update()
        time.sleep(0.01)
    assert condition()


def test_full_ui_scan_and_export(app, tmp_path, monkeypatch):
    from unittest.mock import Mock
    device = Mock()
    device.read_input_registers.side_effect = lambda address, count, unit: SimpleNamespace(
        unit_id=unit, function_code=4, registers=[unit]
    )
    monkeypatch.setattr("modbus_scanner.create_client", lambda config: device)
    monkeypatch.setattr("modbus_helpers.get_default_results_dir", lambda: tmp_path)
    config = dict(transport="tcp", host="localhost", tcp_port=1502, timeout=1,
                  probe_method="input_registers", start_address=1, end_address=247, probe_count=1, probe_register=0)
    app.set_scan_config(config)
    app.start_button.invoke()
    assert app.scan_running
    assert app.read_once_button.instate(["disabled"])
    wait_for(app, lambda: not app.scan_running)
    assert len(app.scan_results) == 247
    assert int(app.progress_bar["value"]) == 247
    assert "Found 247" in app.status_var.get()
    assert "TCP localhost:1502" in app.status_var.get()
    device.close.assert_called_once()
    assert "TCP localhost:1502" in next(tmp_path.glob("*.txt")).read_text(encoding="utf-8")
    app._save_results_csv(tmp_path / "test.csv")
    app._save_results_json(tmp_path / "test.json")
    with (tmp_path / "test.csv").open(encoding="utf-8", newline="") as handle:
        last = list(csv.DictReader(handle))[-1]
    assert last["tcp_port"] == "1502" and last["host"] == "localhost" and last["transport"] == "tcp"
    assert json.loads((tmp_path / "test.json").read_text(encoding="utf-8"))["config"] == config


def test_polling_controls_and_source_change(app, monkeypatch):
    from unittest.mock import Mock
    device = Mock()
    device.read_holding_registers.return_value = SimpleNamespace(unit_id=1, function_code=3, registers=[1, 2])
    monkeypatch.setattr("modbus_scanner.create_client", lambda config: device)
    app.set_read_fields(dict(unit_id=1, read_type="holding_registers", read_address=0, read_count=2, poll_interval_sec=0.1))
    app.read_start_poll_button.invoke()
    wait_for(app, lambda: bool(app.read_tree.get_children()))
    assert app.read_once_button.instate(["disabled"])
    app.read_stop_button.invoke()
    wait_for(app, lambda: not app.read_running)
    assert not app.read_polling
    device.close.assert_called_once()
    app.set_read_fields(dict(unit_id=2, read_type="coils", read_address=0, read_count=2))
    assert not app.read_tree.get_children()
