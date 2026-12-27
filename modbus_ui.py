import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import serial.tools.list_ports

from modbus_config import DEFAULT_CONFIG, TCP_DEFAULTS
from modbus_decode import DATA_TYPES
from modbus_validation import BAUD_RATES, validate_connection, validate_interval, validate_read_fields, validate_scan
from modbus_version import APP_VERSION


def display_scale(widget):
    """Tk already scales point fonts. Match pixel dimensions to Windows' 96 DPI baseline."""
    if widget.tk.call("tk", "windowingsystem") != "win32":
        return 1.0
    return max(1.0, round(widget.winfo_fpixels("1i")) / 96)


def create_settings_tab(parent, scan_callback, stop_callback, on_source_change):
    parent.grid_columnconfigure(0, weight=1)

    # Detect available serial ports and populate the combobox
    def get_serial_ports():
        try:
            ports = serial.tools.list_ports.comports()
        except OSError:
            return []
        return [port.device for port in ports]

    parity_map = {
        "N (None)": "N",
        "E (Even)": "E",
        "O (Odd)": "O",
    }

    probe_method_map = {
        "Holding Register (0x03)": "holding_registers",
        "Input Register (0x04)": "input_registers",
    }

    def validation_error(message: str) -> None:
        messagebox.showerror("Invalid Settings", message)

    def build_connection_config() -> dict:
        try:
            timeout = float(timeout_combobox.get())
        except ValueError as exc:
            raise ValueError("Please enter a numeric timeout.") from exc
        if transport.get() == "Modbus TCP":
            try:
                tcp_port = int(tcp_port_entry.get())
            except ValueError as exc:
                raise ValueError("TCP port must be an integer between 1 and 65535.") from exc
            config = dict(transport="tcp", host=host_entry.get().strip(), tcp_port=tcp_port, timeout=timeout)
            validate_connection(config)
            return config
        port = port_combobox.get().strip()
        if not port:
            raise ValueError("Please select a serial port.")

        if port not in port_combobox["values"]:
            raise ValueError(f"{port} is unavailable. Reconnect and refresh, or choose an available port.")

        parity_display = parity_combobox.get()
        if parity_display not in parity_map:
            raise ValueError("Please select a valid parity option.")

        try:
            baudrate = int(baudrate_combobox.get())
            stopbits = int(stopbits_combobox.get())
            bytesize = int(bytesize_combobox.get())
        except ValueError as exc:
            raise ValueError("Please ensure all connection fields contain valid numbers.") from exc

        config = {
            "transport": "rtu",
            "port": port,
            "baudrate": baudrate,
            "parity": parity_map[parity_display],
            "stopbits": stopbits,
            "bytesize": bytesize,
            "timeout": timeout,
        }
        validate_connection(config)
        return config

    def build_scan_config() -> dict:
        probe_display = probe_method_combobox.get()
        if probe_display not in probe_method_map:
            raise ValueError("Please select a valid probe method.")

        try:
            probe_register = int(probe_register_entry.get())
            probe_count = int(probe_count_entry.get())
            start_address = int(start_address_entry.get())
            end_address = int(end_address_entry.get())
        except ValueError as exc:
            raise ValueError("Please ensure all numeric fields contain valid numbers.") from exc

        config = build_connection_config()
        config.update(
            {
                "probe_method": probe_method_map[probe_display],
                "probe_register": probe_register,
                "probe_count": probe_count,
                "start_address": start_address,
                "end_address": end_address,
            }
        )
        validate_scan(config)
        return config

    def set_scan_config(config: dict) -> None:
        config = dict(DEFAULT_CONFIG, **config)
        validate_scan(config, allow_empty=True)
        tcp = config["transport"] == "tcp"
        transport.set("Modbus TCP" if tcp else "Modbus RTU")
        show_transport()
        if tcp:
            for entry, key in ((host_entry, "host"), (tcp_port_entry, "tcp_port")):
                entry.delete(0, tk.END)
                entry.insert(0, str(config[key]))
        else:
            refresh_ports()
            ports = port_combobox["values"]
            select_port(config["port"] or (ports[0] if ports else ""))

        if "baudrate" in config:
            baudrate_combobox.set(str(config.get("baudrate", "")))

        parity_value = config.get("parity")
        if parity_value:
            parity_display = next((k for k, v in parity_map.items() if v == parity_value), None)
            if parity_display:
                parity_combobox.set(parity_display)

        if "stopbits" in config:
            stopbits_combobox.set(str(config.get("stopbits", "")))
        if "bytesize" in config:
            bytesize_combobox.set(str(config.get("bytesize", "")))
        if "timeout" in config:
            timeout_combobox.set(str(config.get("timeout", "")))

        probe_method = config.get("probe_method")
        if probe_method:
            probe_display = next((k for k, v in probe_method_map.items() if v == probe_method), None)
            if probe_display:
                probe_method_combobox.set(probe_display)

        def set_entry(entry, value) -> None:
            if value is None:
                return
            entry.delete(0, tk.END)
            entry.insert(0, str(value))

        set_entry(probe_register_entry, config.get("probe_register"))
        set_entry(probe_count_entry, config.get("probe_count"))
        set_entry(start_address_entry, config.get("start_address"))
        set_entry(end_address_entry, config.get("end_address"))

    def reset_to_defaults() -> None:
        transport.set("Modbus RTU")
        show_transport()
        for entry, key in ((host_entry, "host"), (tcp_port_entry, "tcp_port")):
            entry.delete(0, tk.END)
            entry.insert(0, str(TCP_DEFAULTS[key]))
        ports = get_serial_ports()
        port_combobox["values"] = ports
        select_port(ports[0] if ports else "")

        baudrate_combobox.set(str(DEFAULT_CONFIG["baudrate"]))
        default_parity_display = next((k for k, v in parity_map.items() if v == DEFAULT_CONFIG["parity"]), "N (None)")
        parity_combobox.set(default_parity_display)
        stopbits_combobox.set(str(DEFAULT_CONFIG["stopbits"]))
        bytesize_combobox.set(str(DEFAULT_CONFIG["bytesize"]))
        timeout_combobox.set(str(DEFAULT_CONFIG["timeout"]))

        probe_method_combobox.set("Holding Register (0x03)")

        probe_register_entry.delete(0, tk.END)
        probe_register_entry.insert(0, "0")
        probe_count_entry.delete(0, tk.END)
        probe_count_entry.insert(0, "1")

        start_address_entry.delete(0, tk.END)
        start_address_entry.insert(0, str(DEFAULT_CONFIG["start_address"]))
        end_address_entry.delete(0, tk.END)
        end_address_entry.insert(0, str(DEFAULT_CONFIG["end_address"]))

    def on_scan():
        try:
            config = build_scan_config()
        except ValueError as exc:
            validation_error(str(exc))
            return

        scan_callback(config)

    content = ttk.Frame(parent, padding=(10, 8))
    content.grid(row=0, column=0, sticky="nsew")
    parent.grid_rowconfigure(0, weight=1)
    content.grid_columnconfigure(0, weight=1, uniform="col")
    content.grid_columnconfigure(1, weight=1, uniform="col")

    section = ttk.Labelframe(content, text="Connection", padding=(12, 8))
    section.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 10))
    section.grid_columnconfigure(1, weight=1)
    ttk.Label(section, text="Transport").grid(row=0, column=0, sticky="w", padx=(0, 8))
    transport = ttk.Combobox(section, values=["Modbus RTU", "Modbus TCP"], state="readonly", width=15)
    transport.grid(row=0, column=1, sticky="ew", pady=4)
    ttk.Label(section, text="Timeout (s)").grid(row=0, column=2, padx=(14, 8), sticky="w")
    timeout_combobox = ttk.Combobox(section, values=["0.5", "1", "2", "3", "4", "5", "10"], state="readonly", width=6)
    timeout_combobox.grid(row=0, column=3, sticky="ew", pady=4)

    tcp_frame = ttk.Frame(section)
    tcp_frame.grid_columnconfigure(1, weight=1)
    ttk.Label(tcp_frame, text="Host or IP").grid(row=0, column=0, padx=(0, 12), pady=6, sticky="w")
    host_entry = ttk.Entry(tcp_frame)
    host_entry.grid(row=0, column=1, sticky="ew")
    ttk.Label(tcp_frame, text="TCP port").grid(row=1, column=0, padx=(0, 12), pady=6, sticky="w")
    tcp_port_entry = ttk.Entry(tcp_frame, width=9)
    tcp_port_entry.grid(row=1, column=1, sticky="w")
    ttk.Label(tcp_frame, text="Unit IDs are queried on this endpoint only.").grid(
        row=2, column=0, columnspan=2, pady=6, sticky="w"
    )
    connection_frame = ttk.Frame(section)

    def show_transport(_event=None):
        tcp = transport.get() == "Modbus TCP"
        visible, hidden = (tcp_frame, connection_frame) if tcp else (connection_frame, tcp_frame)
        hidden.grid_remove()
        visible.grid(row=1, column=0, columnspan=4, sticky="ew")
        if _event is not None and not tcp:
            refresh_ports()

    transport.bind("<<ComboboxSelected>>", show_transport)
    connection_frame.grid_columnconfigure(1, weight=1)
    connection_frame.grid_columnconfigure(3, weight=1)

    ttk.Label(connection_frame, text="Port").grid(row=0, column=0, padx=(0, 10), pady=4, sticky="w")
    port_combobox = ttk.Combobox(connection_frame, values=get_serial_ports(), state="readonly")
    port_combobox.grid(row=0, column=1, columnspan=3, pady=4, sticky="ew")

    port_notice = tk.StringVar(value="")
    ttk.Label(connection_frame, textvariable=port_notice, foreground="#d97706").grid(
        row=4, column=0, columnspan=5, sticky="w"
    )

    def select_port(port):
        port_combobox.set(port)
        missing = port and port not in port_combobox["values"]
        if not port:
            port_notice.set("No serial ports detected. Connect an adapter and refresh.")
        else:
            port_notice.set(f"{port} unavailable • Refresh or select another port" if missing else "")

    def refresh_ports():
        current = port_combobox.get()
        ports = get_serial_ports()
        port_combobox["values"] = ports
        select_port(current or (ports[0] if ports else ""))

    port_combobox.bind("<<ComboboxSelected>>", lambda event: select_port(port_combobox.get()))

    refresh_button = ttk.Button(connection_frame, text="Refresh", command=refresh_ports)
    refresh_button.grid(row=0, column=4, padx=(10, 0), pady=4)

    ttk.Label(connection_frame, text="Baudrate").grid(row=1, column=0, padx=(0, 10), pady=4, sticky="w")
    baudrate_combobox = ttk.Combobox(
        connection_frame,
        values=list(BAUD_RATES),
        state="readonly",
    )
    baudrate_combobox.grid(row=1, column=1, pady=4, sticky="ew")

    ttk.Label(connection_frame, text="Parity").grid(row=1, column=2, padx=(16, 10), pady=4, sticky="w")
    parity_combobox = ttk.Combobox(connection_frame, values=list(parity_map.keys()), state="readonly")
    parity_combobox.grid(row=1, column=3, pady=4, sticky="ew")

    ttk.Label(connection_frame, text="Stop bits").grid(row=2, column=0, padx=(0, 10), pady=4, sticky="w")
    stopbits_combobox = ttk.Combobox(connection_frame, values=["1", "2"], state="readonly")
    stopbits_combobox.grid(row=2, column=1, pady=4, sticky="ew")

    ttk.Label(connection_frame, text="Byte size").grid(row=2, column=2, padx=(16, 10), pady=4, sticky="w")
    bytesize_combobox = ttk.Combobox(connection_frame, values=["8"], state="readonly")
    bytesize_combobox.grid(row=2, column=3, pady=4, sticky="ew")

    probe_frame = ttk.Labelframe(content, text="Probe", padding=(12, 8))
    probe_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(0, 10))
    probe_frame.grid_columnconfigure(1, weight=1)
    probe_frame.grid_columnconfigure(3, weight=1)

    ttk.Label(probe_frame, text="Method").grid(row=0, column=0, padx=(0, 10), pady=4, sticky="w")
    probe_method_combobox = ttk.Combobox(probe_frame, values=list(probe_method_map.keys()), state="readonly")
    probe_method_combobox.grid(row=0, column=1, columnspan=3, pady=4, sticky="ew")

    ttk.Label(probe_frame, text="Register").grid(row=1, column=0, padx=(0, 10), pady=4, sticky="w")
    probe_register_entry = ttk.Entry(probe_frame)
    probe_register_entry.grid(row=1, column=1, pady=4, sticky="ew")

    ttk.Label(probe_frame, text="Count").grid(row=1, column=2, padx=(16, 10), pady=4, sticky="w")
    probe_count_entry = ttk.Entry(probe_frame)
    probe_count_entry.grid(row=1, column=3, pady=4, sticky="ew")

    range_frame = ttk.Labelframe(content, text="Scan Range", padding=(12, 8))
    range_frame.grid(row=0, column=1, sticky="nsew", padx=(0, 0), pady=(0, 10))
    range_frame.grid_columnconfigure(1, weight=1)
    range_frame.grid_columnconfigure(3, weight=1)

    ttk.Label(range_frame, text="First unit ID").grid(row=0, column=0, padx=(0, 10), pady=4, sticky="w")
    start_address_entry = ttk.Entry(range_frame)
    start_address_entry.grid(row=0, column=1, pady=4, sticky="ew")

    ttk.Label(range_frame, text="Last unit ID").grid(row=0, column=2, padx=(16, 10), pady=4, sticky="w")
    end_address_entry = ttk.Entry(range_frame)
    end_address_entry.grid(row=0, column=3, pady=4, sticky="ew")

    range_hint = tk.StringVar()

    def update_range_hint(*_):
        try:
            first, last = int(start_address_entry.get()), int(end_address_entry.get())
            if not 1 <= first <= last <= 247:
                raise ValueError
            count = last - first + 1
            seconds = count * float(timeout_combobox.get())
            range_hint.set(f"{count} unit{'s' if count != 1 else ''} selected\n"
                           f"About {seconds:g} s if every request times out.")
        except ValueError:
            range_hint.set("Enter unit IDs from 1 to 247 in ascending order.")

    ttk.Label(range_frame, textvariable=range_hint, style="Hint.TLabel", justify="left").grid(
        row=1, column=0, columnspan=4, pady=(12, 4), sticky="w"
    )
    watch_changes((start_address_entry, end_address_entry), update_range_hint)

    actions_frame = ttk.Labelframe(content, text="Actions", padding=(12, 10))
    actions_frame.grid(row=1, column=1, sticky="nsew", padx=(0, 0), pady=(0, 10))
    actions_frame.grid_columnconfigure(0, weight=1)
    actions_frame.grid_columnconfigure(1, weight=1)
    actions_frame.grid_columnconfigure(2, weight=1)

    profile_row = ttk.Frame(actions_frame)
    profile_row.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 8))
    profile_row.grid_columnconfigure(1, weight=1)

    ttk.Label(profile_row, text="Profile").grid(row=0, column=0, padx=(0, 8), sticky="w")
    profile_combobox = ttk.Combobox(profile_row, state="normal")
    profile_combobox.grid(row=0, column=1, sticky="ew")

    profile_save_button = ttk.Button(profile_row, text="Save")
    profile_save_button.grid(row=0, column=2, padx=(8, 0))

    profile_delete_button = ttk.Button(profile_row, text="Delete")
    profile_delete_button.grid(row=0, column=3, padx=(8, 0))

    reset_button = ttk.Button(actions_frame, text="Reset", command=reset_to_defaults)
    reset_button.grid(row=1, column=0, padx=(0, 10), sticky="ew")

    start_button = ttk.Button(actions_frame, text="Start Scan", command=on_scan, style="Primary.TButton")
    start_button.grid(row=1, column=1, padx=(0, 10), sticky="ew")

    stop_button = ttk.Button(actions_frame, text="Stop", command=stop_callback, style="Danger.TButton")
    stop_button.grid(row=1, column=2, sticky="ew")

    inputs = (transport, host_entry, tcp_port_entry, timeout_combobox, port_combobox, baudrate_combobox,
              parity_combobox, stopbits_combobox, bytesize_combobox)
    watch_changes(inputs, on_source_change)
    timeout_combobox.field_variable.trace_add("write", update_range_hint)
    reset_to_defaults()
    try:
        port_combobox.focus_set()
    except Exception:
        pass

    return (
        start_button,
        stop_button,
        reset_button,
        build_connection_config,
        build_scan_config,
        set_scan_config,
        profile_combobox,
        profile_save_button,
        profile_delete_button,
        lock_fields((*inputs, refresh_button, profile_combobox, profile_save_button, profile_delete_button,
                     start_address_entry, end_address_entry, probe_method_combobox, probe_register_entry, probe_count_entry)),
    )

def create_results_tab(
    parent,
    open_settings_callback,
    stop_callback,
    save_callback,
    clear_callback,
    status_var,
    auto_scroll_var,
):
    parent.grid_rowconfigure(1, weight=1)
    parent.grid_columnconfigure(0, weight=1)

    toolbar = ttk.Frame(parent)
    toolbar.grid(row=0, column=0, padx=10, pady=(10, 0), sticky="ew")
    toolbar.grid_columnconfigure(5, weight=1)

    settings_button = ttk.Button(toolbar, text="Settings", command=open_settings_callback)
    settings_button.grid(row=0, column=0, padx=(0, 8))

    stop_button = ttk.Button(toolbar, text="Stop", command=stop_callback, style="Danger.TButton")
    stop_button.grid(row=0, column=1, padx=(0, 8))

    save_button = ttk.Button(toolbar, text="Save As…", command=save_callback, style="Primary.TButton")
    save_button.grid(row=0, column=2, padx=(0, 8))

    clear_button = ttk.Button(toolbar, text="Clear", command=clear_callback)
    clear_button.grid(row=0, column=3, padx=(0, 8))

    toggle_log_button = ttk.Button(toolbar, text="Show Log")
    toggle_log_button.grid(row=0, column=4)

    auto_scroll_check = ttk.Checkbutton(toolbar, text="Auto-scroll", variable=auto_scroll_var)
    auto_scroll_check.grid(row=0, column=5, sticky="e")

    paned = ttk.Panedwindow(parent, orient="vertical")
    paned.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

    devices_frame = ttk.Frame(paned)
    devices_frame.grid_rowconfigure(0, weight=1)
    devices_frame.grid_columnconfigure(0, weight=1)

    columns = ("address", "status", "response_time_ms", "details")
    scale = display_scale(parent)
    results_tree = ttk.Treeview(devices_frame, columns=columns, show="headings", selectmode="browse")
    results_tree.heading("address", text="Unit ID")
    results_tree.column("address", width=round(80 * scale), anchor="center", stretch=False)
    results_tree.heading("status", text="Status")
    results_tree.column("status", width=round(130 * scale), anchor="w", stretch=False)
    results_tree.heading("response_time_ms", text="RTT (ms)")
    results_tree.column("response_time_ms", width=round(80 * scale), anchor="e", stretch=False)
    results_tree.heading("details", text="Details")
    results_tree.column("details", width=520, anchor="w", stretch=True)

    tree_scroll_y = ttk.Scrollbar(devices_frame, orient="vertical", command=results_tree.yview)
    tree_scroll_x = ttk.Scrollbar(devices_frame, orient="horizontal", command=results_tree.xview)
    results_tree.configure(yscrollcommand=tree_scroll_y.set, xscrollcommand=tree_scroll_x.set)

    results_tree.grid(row=0, column=0, sticky="nsew")
    tree_scroll_y.grid(row=0, column=1, sticky="ns")
    tree_scroll_x.grid(row=1, column=0, sticky="ew")

    log_frame = ttk.Frame(paned)
    log_frame.grid_rowconfigure(0, weight=1)
    log_frame.grid_columnconfigure(0, weight=1)

    log_text = tk.Text(
        log_frame,
        height=8,
        wrap="word",
        background="#ffffff",
        foreground="#0f172a",
        insertbackground="#0f172a",
    )
    log_text.grid(row=0, column=0, sticky="nsew")

    log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=log_text.yview)
    log_scroll.grid(row=0, column=1, sticky="ns")
    log_text.configure(yscrollcommand=log_scroll.set)

    paned.add(devices_frame, weight=3)

    log_visible = False

    def toggle_log() -> None:
        nonlocal log_visible

        if log_visible:
            paned.forget(log_frame)
            toggle_log_button.configure(text="Show Log")
            log_visible = False
        else:
            paned.add(log_frame, weight=1)
            toggle_log_button.configure(text="Hide Log")
            log_visible = True

    toggle_log_button.configure(command=toggle_log)

    status_frame = ttk.Frame(parent)
    status_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")
    status_frame.grid_columnconfigure(0, weight=1)

    progress_bar = ttk.Progressbar(status_frame, orient="horizontal", mode="determinate")
    progress_bar.grid(row=0, column=0, sticky="ew")

    status_label = ttk.Label(status_frame, textvariable=status_var, anchor="w")
    status_label.grid(row=1, column=0, pady=(6, 0), sticky="ew")

    return (
        results_tree,
        log_text,
        progress_bar,
        settings_button,
        stop_button,
        save_button,
        clear_button,
        toggle_log_button,
    )


def create_read_tab(
    parent,
    get_connection_config,
    read_once_callback,
    start_poll_callback,
    stop_callback,
    clear_callback,
    status_var,
    on_source_change,
):
    parent.grid_columnconfigure(0, weight=1)
    parent.grid_rowconfigure(1, weight=1)

    controls = ttk.Labelframe(parent, text="Read Data", padding=(12, 8))
    controls.grid(row=0, column=0, padx=10, pady=(10, 8), sticky="ew")

    for col in (1, 3, 5, 7):
        controls.grid_columnconfigure(col, weight=1)

    function_map = {
        "Coils (0x01)": "coils",
        "Discrete Inputs (0x02)": "discrete_inputs",
        "Holding Registers (0x03)": "holding_registers",
        "Input Registers (0x04)": "input_registers",
    }

    data_type_map = {key.title().replace("Uint", "UInt"): key for key in DATA_TYPES}

    endian_map = {"Big": "big", "Little": "little"}
    bit_format_map = {"Bool (True/False)": "bool", "0/1": "01"}

    ttk.Label(controls, text="Unit ID").grid(row=0, column=0, padx=(0, 8), pady=4, sticky="w")
    unit_entry = ttk.Entry(controls, width=8)
    unit_entry.grid(row=0, column=1, pady=4, sticky="w")

    ttk.Label(controls, text="Function").grid(row=0, column=2, padx=(16, 8), pady=4, sticky="w")
    function_combobox = ttk.Combobox(controls, values=list(function_map.keys()), state="readonly", width=23)
    function_combobox.grid(row=0, column=3, pady=4, sticky="ew")

    start_label = ttk.Label(controls, text="Start address (0-based)")
    start_label.grid(row=0, column=4, padx=(16, 8), pady=4, sticky="w")
    start_entry = ttk.Entry(controls, width=8)
    start_entry.grid(row=0, column=5, pady=4, sticky="w")

    count_label = ttk.Label(controls, text="Count")
    count_label.grid(row=0, column=6, padx=(16, 8), pady=4, sticky="w")
    count_entry = ttk.Entry(controls, width=10)
    count_entry.grid(row=0, column=7, pady=4, sticky="w")

    ttk.Label(controls, text="Data type").grid(row=1, column=0, padx=(0, 8), pady=4, sticky="w")
    data_type_combobox = ttk.Combobox(controls, values=list(data_type_map.keys()), state="readonly", width=9)
    data_type_combobox.grid(row=1, column=1, pady=4, sticky="w")

    ttk.Label(controls, text="Byte order").grid(row=1, column=2, padx=(16, 8), pady=4, sticky="w")
    byte_order_combobox = ttk.Combobox(controls, values=list(endian_map.keys()), state="readonly", width=10)
    byte_order_combobox.grid(row=1, column=3, pady=4, sticky="w")

    ttk.Label(controls, text="Word order").grid(row=1, column=4, padx=(16, 8), pady=4, sticky="w")
    word_order_combobox = ttk.Combobox(controls, values=list(endian_map.keys()), state="readonly", width=8)
    word_order_combobox.grid(row=1, column=5, pady=4, sticky="w")

    ttk.Label(controls, text="Bit format").grid(row=1, column=6, padx=(16, 8), pady=4, sticky="w")
    bit_format_combobox = ttk.Combobox(controls, values=list(bit_format_map.keys()), state="readonly", width=16)
    bit_format_combobox.grid(row=1, column=7, pady=4, sticky="w")

    ttk.Label(controls, text="Poll every (sec)").grid(row=2, column=0, padx=(0, 8), pady=4, sticky="w")
    poll_entry = ttk.Entry(controls, width=8)
    poll_entry.grid(row=2, column=1, pady=4, sticky="w")

    read_once_button = ttk.Button(controls, text="Read Once", style="Primary.TButton")
    read_once_button.grid(row=2, column=2, padx=(16, 8), pady=4, sticky="w")

    start_poll_button = ttk.Button(controls, text="Start Poll")
    start_poll_button.grid(row=2, column=3, pady=4, sticky="w")

    stop_button = ttk.Button(controls, text="Stop", command=stop_callback, style="Danger.TButton")
    stop_button.grid(row=2, column=4, padx=(16, 8), pady=4, sticky="w")

    clear_button = ttk.Button(controls, text="Clear", width=7, command=clear_callback)
    clear_button.grid(row=2, column=5, pady=4, sticky="w")

    values_frame = ttk.Labelframe(parent, text="Values", padding=(10, 8))
    values_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
    values_frame.grid_rowconfigure(0, weight=1)
    values_frame.grid_columnconfigure(0, weight=1)

    columns = ("address", "raw", "value")
    scale = display_scale(parent)
    values_tree = ttk.Treeview(values_frame, columns=columns, show="headings", selectmode="browse")
    values_tree.heading("address", text="Address")
    values_tree.column("address", width=round(120 * scale), anchor="center", stretch=False)
    values_tree.heading("raw", text="Raw")
    values_tree.column("raw", width=round(240 * scale), anchor="w", stretch=False)
    values_tree.heading("value", text="Value")
    values_tree.column("value", width=520, anchor="w", stretch=True)

    values_scroll_y = ttk.Scrollbar(values_frame, orient="vertical", command=values_tree.yview)
    values_scroll_x = ttk.Scrollbar(values_frame, orient="horizontal", command=values_tree.xview)
    values_tree.configure(yscrollcommand=values_scroll_y.set, xscrollcommand=values_scroll_x.set)

    values_tree.grid(row=0, column=0, sticky="nsew")
    values_scroll_y.grid(row=0, column=1, sticky="ns")
    values_scroll_x.grid(row=1, column=0, sticky="ew")

    status_line = ttk.Label(parent, textvariable=status_var, anchor="w", wraplength=round(880 * scale), justify="left")
    status_line.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")

    def set_read_fields(config):
        validate_read_fields(config)
        for entry, key, default in ((unit_entry, "unit_id", 1), (start_entry, "read_address", 0),
                                    (count_entry, "read_count", 10), (poll_entry, "poll_interval_sec", 1.0)):
            entry.delete(0, tk.END)
            entry.insert(0, str(config.get(key, default)))
        function_combobox.set(next(k for k, v in function_map.items() if v == config["read_type"]))
        data_type_combobox.set(next(k for k, v in data_type_map.items() if v == config.get("data_type", "uint16")))
        byte_order_combobox.set(config.get("byte_order", "big").title())
        word_order_combobox.set(config.get("word_order", "big").title())
        bit_format_combobox.set("0/1" if config.get("bit_format") == "01" else "Bool (True/False)")
        update_mode()

    def update_mode() -> None:
        mode = function_map.get(function_combobox.get(), "holding_registers")
        if mode in {"coils", "discrete_inputs"}:
            start_label.configure(text="Start address (0-based)")
            count_label.configure(text="Count (bits)")
            data_type_combobox.configure(state="disabled")
            byte_order_combobox.configure(state="disabled")
            word_order_combobox.configure(state="disabled")
            bit_format_combobox.configure(state="readonly")
        else:
            start_label.configure(text="Start register (0-based)")
            count_label.configure(text="Count (registers)")
            data_type_combobox.configure(state="readonly")
            byte_order_combobox.configure(state="readonly")
            word_order_combobox.configure(state="readonly")
            bit_format_combobox.configure(state="disabled")

    def validation_error(message: str) -> None:
        messagebox.showerror("Invalid Read Settings", message)

    def read_fields():
        try:
            config = dict(unit_id=int(unit_entry.get()), read_address=int(start_entry.get()), read_count=int(count_entry.get()))
        except ValueError as exc:
            raise ValueError("Unit ID, start address and count must be integers.") from exc
        config["read_type"] = function_map[function_combobox.get()]
        if config["read_type"] in ("coils", "discrete_inputs"):
            config["bit_format"] = bit_format_map[bit_format_combobox.get()]
        else:
            config.update(data_type=data_type_map[data_type_combobox.get()],
                          byte_order=endian_map[byte_order_combobox.get()], word_order=endian_map[word_order_combobox.get()])
        validate_read_fields(config)
        return config

    def poll_interval():
        try:
            interval = float(poll_entry.get())
        except ValueError as exc:
            raise ValueError("Enter a numeric polling interval in seconds.") from exc
        validate_interval(interval)
        return interval

    def on_read_once():
        try:
            read_once_callback(dict(get_connection_config(), **read_fields()))
        except ValueError as exc:
            validation_error(str(exc))

    def on_start_poll():
        try:
            start_poll_callback(dict(get_connection_config(), **read_fields()), poll_interval())
        except ValueError as exc:
            validation_error(str(exc))

    def get_read_fields():
        return dict(read_fields(), poll_interval_sec=poll_interval())

    set_read_fields(dict(unit_id=1, read_type="holding_registers", read_address=0, read_count=10))
    function_combobox.bind("<<ComboboxSelected>>", lambda _event: update_mode())

    read_once_button.configure(command=on_read_once)
    start_poll_button.configure(command=on_start_poll)
    stop_button.configure(state="disabled")

    inputs = (unit_entry, function_combobox, start_entry, count_entry, data_type_combobox, byte_order_combobox,
              word_order_combobox, bit_format_combobox)
    watch_changes(inputs, on_source_change)
    return (values_tree, read_once_button, start_poll_button, stop_button, clear_button,
            get_read_fields, set_read_fields, lock_fields((*inputs, poll_entry)))


def watch_changes(widgets, callback):
    for widget in widgets:
        variable = tk.StringVar(master=widget, value=widget.get())
        widget.configure(textvariable=variable)
        widget.field_variable = variable
        variable.trace_add("write", lambda *_: callback())


def lock_fields(widgets):
    saved = {}

    def set_locked(busy):
        if busy and not saved:
            for widget in widgets:
                saved[widget] = str(widget.cget("state"))
                widget.configure(state="disabled")
        elif not busy:
            for widget, state in saved.items():
                widget.configure(state=state)
            saved.clear()

    return set_locked


def show_licenses(parent):
    """Display the same local documents in source and one-file builds."""
    if "licenses" in parent.children:
        window = parent.children["licenses"]
        window.deiconify()
        window.lift()
        return

    directory = Path(__file__).resolve().parent
    try:
        license_text = (directory / "LICENSE").read_text(encoding="utf-8")
        notices = (directory / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        messagebox.showerror("Cannot load licenses", str(exc), parent=parent)
        return

    window = tk.Toplevel(parent, name="licenses")
    window.title("Licenses and notices")
    window.transient(parent.winfo_toplevel())

    def close_viewer(_event):
        window.destroy()
        return "break"  # Do not send Escape to the scanner's global Stop shortcut.

    window.bind("<Escape>", close_viewer)
    panel = ttk.Frame(window, padding=12)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    panel.rowconfigure(1, weight=1)

    # Keep the complete document selectable even when jumping between sections.
    content = license_text.rstrip() + "\n\n" + notices
    sections = {"Modbus Scanner — MIT license": "1.0"}
    for number, line in enumerate(content.split("\n"), 1):
        if line.startswith("Modbus Scanner | Third-party notices"):
            sections["Third-party notices"] = f"{number}.0"
        elif line.startswith("=== ") and line.endswith(" ==="):
            sections[line[4:-4]] = f"{number}.0"

    selector = ttk.Combobox(panel, state="readonly", values=list(sections))
    selector.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    selector.current(0)
    style = ttk.Style(parent)
    viewer = tk.Text(panel, width=90, height=25, wrap="word", padx=10, pady=8,
                     background=style.lookup("TEntry", "fieldbackground"),
                     foreground=style.lookup("TLabel", "foreground"))
    scroll = ttk.Scrollbar(panel, orient="vertical", command=viewer.yview)
    viewer.insert("1.0", content)
    viewer.configure(state="disabled", yscrollcommand=scroll.set)
    viewer.grid(row=1, column=0, sticky="nsew")
    scroll.grid(row=1, column=1, sticky="ns")
    selector.bind("<<ComboboxSelected>>", lambda _event: viewer.yview(sections[selector.get()]))
    ttk.Button(panel, text="Close", command=window.destroy).grid(row=2, column=0, sticky="e", pady=(8, 0))


def create_about_tab(parent):
    wrap = round(810 * display_scale(parent))
    about_frame = ttk.Frame(parent, padding=(16, 14))
    about_frame.pack(fill="both", expand=1)

    card = ttk.Labelframe(about_frame, text="About", padding=(14, 10))
    card.pack(anchor="n", fill="x")

    title = ttk.Label(card, text="Modbus Scanner", font=("Segoe UI", 14, "bold"))
    title.pack(anchor="w")

    ttk.Separator(card, orient="horizontal").pack(fill="x", pady=(10, 10))

    ttk.Label(card, text=f"Version: {APP_VERSION}").pack(anchor="w")
    ttk.Label(card, text="Author: Shan").pack(anchor="w", pady=(4, 0))
    ttk.Label(card, text="© 2026 Star Utilities Collection - Blue Star Qatar").pack(anchor="w", pady=(4, 0))
    ttk.Label(card, text="License: MIT").pack(anchor="w", pady=(4, 0))
    ttk.Label(card, text="Field-use disclaimer", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(14, 3))
    ttk.Label(
        card,
        text="Modbus Scanner is an open-source Modbus testing tool developed for field use. "
             "It is not part of Blue Star’s product or service portfolio.",
        justify="left", wraplength=wrap,
    ).pack(anchor="w")

    ttk.Label(
        card,
        text="Test only equipment and networks you have permission to access. Even read-only requests can "
             "disrupt sensitive equipment. Never rely on this tool for safety-critical monitoring or control.",
        justify="left", wraplength=wrap,
    ).pack(anchor="w", pady=(6, 0))
    ttk.Button(card, text="Licenses and notices", command=lambda: show_licenses(about_frame)).pack(
        anchor="w", pady=(10, 0)
    )
    ttk.Label(about_frame, text="Tip: Double-click any row in Results to view full details.",
              style="Hint.TLabel").pack(anchor="w", pady=(10, 0))

    return about_frame

def create_preferences_tab(parent, theme_var, theme_callback):
    prefs_frame = ttk.Frame(parent, padding=(16, 14))
    prefs_frame.pack(fill="both", expand=1)

    appearance = ttk.Labelframe(prefs_frame, text="Appearance", padding=(14, 10))
    appearance.pack(anchor="n", fill="x")

    theme_toggle = ttk.Checkbutton(appearance, text="Dark mode", variable=theme_var, command=theme_callback)
    theme_toggle.pack(anchor="w")

    shortcuts = ttk.Labelframe(prefs_frame, text="Keyboard Shortcuts", padding=(14, 10))
    shortcuts.pack(anchor="n", fill="x", pady=(12, 0))

    ttk.Label(shortcuts, text="Ctrl+Enter — Start scan").pack(anchor="w")
    ttk.Label(shortcuts, text="Esc — Stop scan/read").pack(anchor="w", pady=(2, 0))
    ttk.Label(shortcuts, text="Ctrl+S — Save results").pack(anchor="w", pady=(2, 0))
    ttk.Label(shortcuts, text="Ctrl+L — Toggle results log").pack(anchor="w", pady=(2, 0))
    ttk.Label(shortcuts, text="F5 / Ctrl+R — Read once").pack(anchor="w", pady=(2, 0))
    ttk.Label(shortcuts, text="Ctrl+P — Start polling").pack(anchor="w", pady=(2, 0))
    ttk.Label(shortcuts, text="Ctrl+T — Toggle dark mode").pack(anchor="w", pady=(2, 0))

    return prefs_frame
