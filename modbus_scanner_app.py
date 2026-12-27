from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from time import monotonic
from typing import Any, Dict, Optional

import tkinter as tk
from tkinter import messagebox, ttk

from modbus_decode import decode_registers, registers_per_value
from modbus_export import ExportMixin
from modbus_config import target_label, connection_description
from modbus_helpers import switch_to_tab
from modbus_logo import get_logo_base64
from modbus_operation import Operation
from modbus_profiles import ProfileMixin
from modbus_theme import ThemeMixin
from modbus_prefs import PreferencesStore
from modbus_scanner import read_modbus_registers, start_modbus_scan
from modbus_validation import validate_interval
from modbus_ui import (
    create_about_tab,
    create_preferences_tab,
    create_read_tab,
    create_results_tab,
    create_settings_tab,
    display_scale,
)


def create_root():
    if sys.platform == "win32":
        # Restore the system DPI awareness that ttkbootstrap enabled before Tk in 1.4.
        import ctypes
        user32 = ctypes.windll.user32
        if not user32.IsProcessDPIAware():
            user32.SetProcessDPIAware()
    return tk.Tk()


def load_logo_from_base64():
    return tk.PhotoImage(data=get_logo_base64().strip(), format="png")


def set_window_icon(root, logo):
    if sys.platform == "win32":
        # Tk can read the icon group directly from the one-file Windows build.
        icon = sys.executable if getattr(sys, "frozen", False) else Path(__file__).resolve().parent / "packaging" / "app.ico"
        root.iconbitmap(default=str(icon))
    else:
        root.iconphoto(True, logo)


class ModbusScannerApp(ThemeMixin, ProfileMixin, ExportMixin):
    POLL_INTERVAL_MS = 50

    def __init__(self, root):
        self.root = root
        self.root.title("Modbus Scanner - Blue Star Qatar")
        self.ui_scale = display_scale(root)
        width, height = round(1100 * self.ui_scale), round(640 * self.ui_scale)
        if sys.platform == "win32":
            # Leave room for window borders, the title bar and the taskbar.
            width = min(width, root.winfo_screenwidth() - round(32 * self.ui_scale))
            height = min(height, root.winfo_screenheight() - round(96 * self.ui_scale))
        root.minsize(min(width, round(960 * self.ui_scale)), min(height, round(570 * self.ui_scale)))
        root.geometry(f"{width}x{height}")

        self.style: Optional[Any] = None
        self.theme_mode = "light"
        self._theme_change_in_progress = False
        self.dark_mode_var = tk.BooleanVar(value=False)
        self.prefs = PreferencesStore()
        self.profiles: Dict[str, Any] = {}

        # Header (logo + title + subtitle)
        header_bg = "#eaf2ff"
        header_title_fg = "#0b2c6b"
        header_subtitle_fg = "#334155"
        self._header_wrap_after_id: Optional[str] = None
        self._header_wraplength = 0

        self.header_frame = tk.Frame(self.root, background=header_bg)
        self.header_frame.pack(fill="x")

        self.top_frame = tk.Frame(self.header_frame, background=header_bg)
        self.top_frame.pack(fill="x", padx=12, pady=(10, 8))
        self.top_frame.grid_columnconfigure(1, weight=1)

        self.logo_image = load_logo_from_base64()
        set_window_icon(self.root, self.logo_image)
        self.logo_label = tk.Label(self.top_frame, image=self.logo_image, background=header_bg, borderwidth=0)
        self.logo_label.grid(row=0, column=0, padx=(0, 18), sticky="w")

        # Add a title text next to the logo
        self.title_label = tk.Label(
            self.top_frame,
            text="Modbus Scanner",
            background=header_bg,
            foreground=header_title_fg,
            font=("Segoe UI", 22, "bold"),
        )
        self.title_label.grid(row=0, column=1, sticky="w")

        # Add a description text below the title
        self.description_label = tk.Label(
            self.top_frame,
            text="Find responding unit IDs on a serial RTU loop or a single TCP endpoint. Read values and monitor changes.",
            background=header_bg,
            foreground=header_subtitle_fg,
            font=("Segoe UI", 10),
            justify="left",
        )
        self.description_label.grid(row=1, column=0, columnspan=2, pady=(6, 0), sticky="w")

        self.header_divider = tk.Frame(self.header_frame, background="#c7d2fe", height=1)
        self.header_divider.pack(fill="x")

        self.root.bind("<Configure>", self._on_window_configure)
        self.root.after(0, self._update_header_wraplength)

        # Create a Notebook (tabs container)
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(padx=10, pady=(0, 10), fill="both", expand=True)

        self.scan = Operation()
        self.read = Operation()
        self.scan_running = False

        self.scan_lines: list[str] = []
        self.scan_results: list[Dict[str, Any]] = []
        self.details_by_address: Dict[int, Any] = {}
        self.counts: Dict[str, int] = {"responded": 0, "exception": 0, "no_response": 0, "error": 0}
        self.total_addresses = 0
        self.scan_started_at: Optional[float] = None
        self.last_summary: Optional[Dict[str, Any]] = None
        self.last_config: Optional[Dict[str, Any]] = None
        self.status_var = tk.StringVar(value="Ready")
        self.auto_scroll_var = tk.BooleanVar(value=True)
        self.read_status_var = tk.StringVar(value="Ready")
        self.read_running = False
        self.last_read_config: Optional[Dict[str, Any]] = None
        self.read_polling = False
        self.read_poll_interval_ms = 1000
        self._read_layout_signature: Optional[tuple] = None
        self._last_sample_time = None
        self._closing = False

        # Create tabs
        self.settings_frame = ttk.Frame(self.notebook, width=400, height=280)
        self.results_frame = ttk.Frame(self.notebook, width=400, height=280)
        self.read_frame = ttk.Frame(self.notebook, width=400, height=280)

        self.settings_frame.pack(fill="both", expand=1)
        self.results_frame.pack(fill="both", expand=1)
        self.read_frame.pack(fill="both", expand=1)

        # Add tabs to Notebook
        self.notebook.add(self.settings_frame, text='Settings')
        self.notebook.add(self.results_frame, text='Results')
        self.notebook.add(self.read_frame, text="Read")

        self.preferences_frame = create_preferences_tab(self.notebook, self.dark_mode_var, self._on_theme_toggle)
        self.notebook.add(self.preferences_frame, text="Preferences")

        # Create the About tab
        self.about_frame = create_about_tab(self.notebook)
        self.notebook.add(self.about_frame, text='About')

        # Initialize the tabs
        (
            self.start_button,
            self.settings_stop_button,
            self.reset_button,
            self.get_connection_config,
            self.get_scan_config,
            self.set_scan_config,
            self.profile_combobox,
            self.profile_save_button,
            self.profile_delete_button,
            self.lock_settings,
        ) = create_settings_tab(
            self.settings_frame,
            self.start_scan,
            self.stop_scan,
            self._source_changed,
        )
        (
            self.results_tree,
            self.result_text,
            self.progress_bar,
            self.results_settings_button,
            self.results_stop_button,
            self.save_button,
            self.clear_button,
            self.toggle_log_button,
        ) = create_results_tab(
            self.results_frame,
            self.open_settings,
            self.stop_scan,
            self.save_results_as,
            self.clear_results,
            self.status_var,
            self.auto_scroll_var,
        )

        (
            self.read_tree,
            self.read_once_button,
            self.read_start_poll_button,
            self.read_stop_button,
            self.read_clear_button,
            self.get_read_fields,
            self.set_read_fields,
            self.lock_read_fields,
        ) = create_read_tab(
            self.read_frame,
            self.get_connection_config,
            self.read_once,
            self.start_read_polling,
            self.stop_read,
            self.clear_read_results,
            self.read_status_var,
            self._source_changed,
        )

        self.results_tree.bind("<Double-1>", self._on_tree_double_click)
        self.results_tree.bind("<Return>", self._on_tree_double_click)
        self.results_tree.tag_configure("responded", foreground="#166534", background="#dcfce7")
        self.results_tree.tag_configure("exception", foreground="#92400e", background="#fffbeb")
        self.results_tree.tag_configure("no_response", foreground="#475569", background="#f8fafc")
        self.results_tree.tag_configure("error", foreground="#991b1b", background="#fee2e2")

        self._init_preferences()
        self._configure_accessibility()
        self.apply_theme(self.theme_mode)
        self._set_scanning_ui_state(False)

    def _on_theme_toggle(self) -> None:
        if self._theme_change_in_progress:
            return
        mode = "dark" if self.dark_mode_var.get() else "light"
        self.apply_theme(mode)
        self.prefs.set_theme(self.theme_mode)
        self._save_preferences()

    def _on_close(self) -> None:
        if self._closing:
            return
        if self.scan_running or self.read_running:
            if not messagebox.askyesno("Exit", "An operation is running. Stop and exit?"):
                return
        self._closing = True
        self.stop_scan()
        self.stop_read()
        self._finish_close()

    def _finish_close(self):
        if self.scan_running or self.read_running or self.scan.alive() or self.read.alive():
            self.root.after(25, self._finish_close)
            return
        self._persist_current_ui_state()
        self.root.destroy()

    def _on_window_configure(self, _event: tk.Event) -> None:
        if self._header_wrap_after_id:
            try:
                self.root.after_cancel(self._header_wrap_after_id)
            except Exception:
                pass
        self._header_wrap_after_id = self.root.after(50, self._update_header_wraplength)

    def _update_header_wraplength(self) -> None:
        self._header_wrap_after_id = None
        try:
            width = int(self.root.winfo_width())
        except Exception:
            return
        wraplength = max(320, width - 44)
        if wraplength == self._header_wraplength:
            return
        self._header_wraplength = wraplength
        try:
            self.description_label.configure(wraplength=wraplength)
        except Exception:
            pass

    def _configure_accessibility(self) -> None:
        def invoke(widget) -> None:
            try:
                widget.invoke()
            except Exception:
                pass

        def on_escape(_event) -> None:
            if self.scan_running:
                self.stop_scan()
            elif self.read_running or self.read_polling:
                self.stop_read()

        self.root.bind_all("<Escape>", on_escape)
        self.root.bind_all("<Control-Return>", lambda _event: invoke(self.start_button))
        self.root.bind_all("<F5>", lambda _event: invoke(self.read_once_button))
        self.root.bind_all("<Control-r>", lambda _event: invoke(self.read_once_button))
        self.root.bind_all("<Control-p>", lambda _event: invoke(self.read_start_poll_button))
        self.root.bind_all("<Control-s>", lambda _event: self.save_results_as())
        self.root.bind_all("<Control-l>", lambda _event: invoke(self.toggle_log_button))
        self.root.bind_all(
            "<Control-t>",
            lambda _event: (
                self.dark_mode_var.set(not self.dark_mode_var.get()),
                self._on_theme_toggle(),
            ),
        )

    def open_settings(self) -> None:
        switch_to_tab(self.notebook, self.settings_frame)

    def _on_tree_double_click(self, _event) -> None:
        selection = self.results_tree.selection()
        if not selection:
            return

        values = self.results_tree.item(selection[0], "values")
        if not values:
            return

        try:
            address = int(values[0])
        except (TypeError, ValueError):
            return

        details = self.details_by_address.get(address)
        if details is None and len(values) >= 4:
            details = values[3]

        if not isinstance(details, str):
            details = json.dumps(details, indent=2, ensure_ascii=False)

        messagebox.showinfo(f"Unit {address} Details", str(details))

    def _set_scan_status(self, address: Any, current: int, total: int) -> None:
        target = target_label(self.last_config)
        start_address = (self.last_config or {}).get("start_address", "")
        end_address = (self.last_config or {}).get("end_address", "")

        found = self.counts["responded"] + self.counts["exception"]

        eta = ""
        if self.scan_started_at is not None and current > 0:
            elapsed = monotonic() - self.scan_started_at
            avg = elapsed / current
            eta = self._format_duration((total - current) * avg)

        eta_part = f" | ETA {eta}" if eta else ""
        self.status_var.set(
            f"{target} | {start_address}-{end_address} | Unit {address} ({current}/{total}) | Found {found}{eta_part}"
        )

    def _set_scanning_ui_state(self, scanning: bool) -> None:
        busy = scanning or self.read_running or self.read_polling
        self.lock_settings(busy)
        self.lock_read_fields(busy)
        start_state = "disabled" if busy else "normal"
        stop_state = "normal" if scanning else "disabled"

        self.start_button.configure(state=start_state)
        self.reset_button.configure(state=start_state)
        self.settings_stop_button.configure(state=stop_state)
        self.results_stop_button.configure(state=stop_state)
        self.read_once_button.configure(state=start_state)
        self.read_start_poll_button.configure(state="disabled" if (scanning or self.read_running or self.read_polling) else "normal")
        self.read_stop_button.configure(state="normal" if (self.read_running or self.read_polling) else "disabled")
        self.read_clear_button.configure(state="disabled" if (scanning or self.read_running or self.read_polling) else "normal")

        has_results = bool(self.scan_lines)
        self.save_button.configure(state="normal" if (scanning or has_results) else "disabled")
        self.clear_button.configure(state="disabled" if scanning else ("normal" if has_results else "disabled"))

    def _append_line(self, line: str) -> None:
        self.scan_lines.append(line)
        self.result_text.insert("end", f"{line}\n")
        if self.auto_scroll_var.get():
            self.result_text.see("end")

    @staticmethod
    def _format_duration(seconds: float) -> str:
        seconds = max(0.0, seconds)
        total = int(round(seconds))
        minutes, sec = divmod(total, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours}:{minutes:02d}:{sec:02d}"
        return f"{minutes:02d}:{sec:02d}"

    def clear_results(self) -> None:
        if self.scan_running:
            return

        self.scan_lines = []
        self.scan_results = []
        self.details_by_address = {}
        self.counts = {"responded": 0, "exception": 0, "no_response": 0, "error": 0}
        self.total_addresses = 0
        self.scan_started_at = None
        self.last_summary = None
        self.last_config = None
        self.status_var.set("Ready")

        self.result_text.delete(1.0, tk.END)
        self.results_tree.delete(*self.results_tree.get_children())
        self.progress_bar["value"] = 0
        self.progress_bar["maximum"] = 0
        self._set_scanning_ui_state(False)

    def clear_read_results(self) -> None:
        if self.read_running or self.read_polling:
            return

        self.last_read_config = None
        self._last_sample_time = None
        self.read_status_var.set("Ready")
        self.read_tree.delete(*self.read_tree.get_children())
        self._set_scanning_ui_state(self.scan_running)

    def _source_changed(self):
        if self._read_layout_signature is not None and not self.read_running:
            self._read_layout_signature = None
            self.clear_read_results()

    def _read_failed(self, message):
        self.read_tree.delete(*self.read_tree.get_children())
        previous = f" | Stale • Last success {self._last_sample_time}" if self._last_sample_time else ""
        self.read_status_var.set(f"{target_label(self.last_read_config)} | {message}{previous}")

    def stop_read(self) -> None:
        if self.read_running:
            self.read.cancel()
            self.read_status_var.set("Stopping read…")

    def read_once(self, config: Dict[str, Any]) -> None:
        if self._closing:
            return
        if self.scan_running:
            messagebox.showwarning("Scan In Progress", "Stop the scan before reading data.")
            return

        if self.read_running or self.read_polling:
            messagebox.showwarning("Read In Progress", "Stop polling before starting another read.")
            return

        switch_to_tab(self.notebook, self.read_frame)
        self._persist_last_used_read(config)
        self._start_read_worker(config)

    def start_read_polling(self, config: Dict[str, Any], interval_sec: float) -> None:
        if self._closing or self.read_running or self.scan_running or self.read_polling:
            return
        validate_interval(interval_sec)
        self.read_polling = True
        self.read_poll_interval_ms = round(interval_sec * 1000)
        self._persist_last_used_read(config, interval_sec=interval_sec)
        switch_to_tab(self.notebook, self.read_frame)
        self._start_read_worker(dict(config, poll_interval_sec=interval_sec))

    def _start_read_worker(self, config: Dict[str, Any]) -> None:
        self.read_running = True
        self.last_read_config = dict(config)

        sig = tuple(sorted(config.items()))
        if sig != self._read_layout_signature:
            self.read_tree.delete(*self.read_tree.get_children())
            self._read_layout_signature = sig
            self._last_sample_time = None

        self.read_status_var.set("Starting read…")

        self.read = Operation()
        self.read.start(read_modbus_registers, config)

        self._set_scanning_ui_state(self.scan_running)
        self.root.after(self.POLL_INTERVAL_MS, self._poll_read_events)

    def _poll_read_events(self) -> None:
        self.read.drain(self._handle_read_event)

        if self.read_running and self.root.winfo_exists():
            self.root.after(self.POLL_INTERVAL_MS, self._poll_read_events)

    def _handle_read_event(self, event: Dict[str, Any]) -> None:
        kind = event["type"]
        if kind == "read_done":
            self.read_running = False
            self.read_polling = False
            if event["stopped"]:
                self.read_status_var.set("Read stopped. Values are no longer live.")
            self._set_scanning_ui_state(self.scan_running)
        elif not self.read.stop.is_set():
            if kind == "read_error":
                self._read_failed(event["message"])
            elif kind == "read_log":
                self.read_status_var.set(event["message"])
            elif kind == "read_result":
                try:
                    self._show_sample(event)
                except (ValueError, TypeError, OverflowError) as exc:
                    self._read_failed(f"Decode failed • {exc}")

    def _show_sample(self, event):
        config = self.last_read_config
        address = event["address"]
        kind = event["read_type"]
        rows = []
        if kind in ("coils", "discrete_inputs"):
            for offset, bit in enumerate(event["bits"]):
                raw = str(int(bool(bit)))
                rows.append((address + offset, raw, raw if config["bit_format"] == "01" else str(bool(bit))))
        else:
            registers = event["registers"]
            dtype = config["data_type"]
            width = registers_per_value(dtype)
            decoded = decode_registers(registers, dtype, byte_order=config["byte_order"], word_order=config["word_order"])
            for index, value in enumerate(decoded):
                offset = index * width
                raw = " ".join(f"0x{r:04X}" for r in registers[offset:offset + width])
                rows.append((address + offset, raw, str(value)))

        for row in rows:
            iid = str(row[0])
            if self.read_tree.exists(iid):
                self.read_tree.item(iid, values=row)
            else:
                self.read_tree.insert("", "end", iid=iid, values=row)
        self._last_sample_time = event["timestamp"]
        poll = f" | Polling {self.read_poll_interval_ms / 1000:g}s" if self.read_polling else ""
        self.read_status_var.set(
            f"{target_label(config)} | Unit {event['unit_id']} | {kind.replace('_', ' ').title()} "
            f"{address}–{address + event['count'] - 1} | {event['response_time_ms']} ms{poll} | {event['timestamp']}"
        )

    def start_scan(self, config):
        if self._closing:
            return
        if self.scan_running:
            messagebox.showwarning("Scan In Progress", "A scan is already running.")
            return
        if self.read_running or self.read_polling:
            messagebox.showwarning(
                "Read In Progress",
                "Stop reading/polling before starting a scan.",
            )
            return

        self.scan_running = True
        self.last_config = dict(config)
        self._persist_last_used_scan(self.last_config)
        self.last_summary = None
        self.scan_outcome = "running"
        self.scan_timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        self.details_by_address = {}
        self.counts = {"responded": 0, "exception": 0, "no_response": 0, "error": 0}
        self.total_addresses = 0
        self.scan_started_at = monotonic()
        self.status_var.set("Starting scan…")

        # Switch to the results tab
        switch_to_tab(self.notebook, self.results_frame)

        # Clear previous results
        self.scan_lines = []
        self.scan_results = []
        self.result_text.delete(1.0, tk.END)
        self.results_tree.delete(*self.results_tree.get_children())
        self.progress_bar["value"] = 0
        self.progress_bar["maximum"] = 0

        probe_desc = config.get("probe_method", "holding_registers")
        if probe_desc == "input_registers":
            probe_desc = "Input Register (0x04)"
        else:
            probe_desc = "Holding Register (0x03)"

        self._append_line(
            f"Starting scan {self.scan_timestamp} • "
            f"{connection_description(config)} • "
            f"range={config.get('start_address')}-{config.get('end_address')} probe={probe_desc} "
            f"reg={config.get('probe_register')} count={config.get('probe_count')}"
        )

        self.scan = Operation()
        self.scan.start(start_modbus_scan, config)

        self._set_scanning_ui_state(True)
        self.root.after(self.POLL_INTERVAL_MS, self._poll_scan_events)

    def _poll_scan_events(self) -> None:
        self.scan.drain(self._handle_scan_event)

        if self.scan_running and self.root.winfo_exists():
            self.root.after(self.POLL_INTERVAL_MS, self._poll_scan_events)

    def _handle_scan_event(self, event: Dict[str, Any]) -> None:
        event_type = event.get("type")

        if event_type == "log":
            self._append_line(str(event.get("message", "")))
            return

        if event_type == "error":
            message = str(event.get("message", "Unknown error"))
            self._append_line(message)
            self.status_var.set(message)
            if not self._closing:
                messagebox.showerror("Scan Error", message)
            return

        if event_type == "progress_init":
            total = int(event.get("total", 0))
            self.total_addresses = total
            self.progress_bar["maximum"] = max(total, 0)
            self.progress_bar["value"] = 0
            target = target_label(self.last_config)
            start_address = (self.last_config or {}).get("start_address", "")
            end_address = (self.last_config or {}).get("end_address", "")
            self.status_var.set(f"{target} | {start_address}-{end_address} | Scanning (0/{total})")
            return

        if event_type == "progress":
            current = int(event.get("current", 0))
            total = int(event.get("total", self.total_addresses))
            address = event.get("address")

            self.progress_bar["value"] = current
            self._set_scan_status(address=address, current=current, total=total)
            return

        if event_type == "result":
            address = event.get("address")
            status = event.get("status")
            response_time_ms = event.get("response_time_ms")
            details = event.get("details")

            self.scan_results.append(
                {
                    "address": address,
                    "status": status,
                    "response_time_ms": response_time_ms,
                    "details": details,
                }
            )

            if status in self.counts:
                self.counts[status] += 1
            else:
                self.counts["error"] += 1

            try:
                address_int = int(address)
            except (TypeError, ValueError):
                address_int = None

            if address_int is not None:
                self.details_by_address[address_int] = details

            status_display = {
                "responded": "● Responded",
                "exception": "▲ Exception",
                "no_response": "○ No response",
                "error": "× Error",
            }.get(status, str(status))

            if isinstance(details, str):
                details_text = details
            else:
                details_text = json.dumps(details, ensure_ascii=False)
            details_single_line = details_text.replace("\n", " ").strip()
            if len(details_single_line) > 140:
                details_display = details_single_line[:137] + "..."
            else:
                details_display = details_single_line

            if address_int is not None:
                iid = str(address_int)
                values = (address_int, status_display, response_time_ms, details_display)
                if self.results_tree.exists(iid):
                    self.results_tree.item(iid, values=values, tags=(status,))
                else:
                    self.results_tree.insert("", "end", iid=iid, values=values, tags=(status,))

            if status == "responded":
                self._append_line(f"Unit {address}: Responded ({response_time_ms} ms) registers={details}")
            elif status == "exception":
                self._append_line(f"Unit {address}: Responded with exception ({response_time_ms} ms) {details}")
            elif status == "no_response":
                self._append_line(f"Unit {address}: No response ({response_time_ms} ms) {details}")
            else:
                self._append_line(f"Unit {address}: Error ({response_time_ms} ms) {details}")

            self.progress_bar["value"] = len(self.scan_results)
            self._set_scan_status(
                address=address,
                current=int(self.progress_bar["value"]),
                total=int(self.progress_bar["maximum"]),
            )
            return

        if event_type == "done":
            self.scan_running = False
            self.last_summary = event.get("summary")

            duration = ""
            if self.scan_started_at is not None:
                duration = self._format_duration(monotonic() - self.scan_started_at)
            self.scan_started_at = None

            self.scan_outcome = event["outcome"]
            label = f"Scan {self.scan_outcome}"
            self._append_line(label + ".")
            self.status_var.set(
                f"{label} | {target_label(self.last_config)} | {duration} "
                f"| Found {self.counts['responded'] + self.counts['exception']}"
                f" | Exceptions {self.counts['exception']} | No response {self.counts['no_response']} | Errors {self.counts['error']}"
            )

            if isinstance(self.last_summary, dict):
                self._append_line(
                    "Summary: "
                    f"responded={self.last_summary.get('responded', 0)}, "
                    f"exception={self.last_summary.get('responded_exception', 0)}, "
                    f"no_response={self.last_summary.get('no_response', 0)}, "
                    f"errors={self.last_summary.get('errors', 0)}"
                )

            self._set_scanning_ui_state(False)
            self._auto_save_results()
            return

    def stop_scan(self):
        # Signal to stop the scan
        if not self.scan_running:
            return

        self._append_line("Stop requested…")
        self.scan.cancel()


def main():
    root = create_root()
    smoke = "--smoke-test" in sys.argv
    if smoke:
        root.withdraw()
    app = ModbusScannerApp(root)
    if smoke:
        root.update_idletasks()
        assert len(app.notebook.tabs()) == 5
        if sys.platform == "win32":
            import ctypes
            assert ctypes.windll.user32.IsProcessDPIAware(), "Windows is bitmap-scaling the scanner"
        root.after_idle(root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
