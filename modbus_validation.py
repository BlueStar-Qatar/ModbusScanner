"""Shared validation for UI input, saved settings and worker requests."""
import ipaddress
import math
import re
from threading import TIMEOUT_MAX

from modbus_decode import registers_per_value

FUNCTIONS = {"coils": 1, "discrete_inputs": 2, "holding_registers": 3, "input_registers": 4}
BAUD_RATES = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)


def integer(value, label, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be an integer between {minimum} and {maximum}.")


def validate_interval(seconds):
    if type(seconds) not in (float, int) or not 0.1 <= seconds <= TIMEOUT_MAX or not math.isfinite(seconds):
        raise ValueError("Enter a finite polling interval of at least 0.1 seconds.")


def validate_host(host):
    if not isinstance(host, str) or not host or len(host) > 253 or "%" in host:
        raise ValueError("Enter a single TCP hostname or IP address.")
    try:
        ipaddress.ip_address(host)
        return
    except ValueError:
        pass
    name = host[:-1] if host.endswith(".") else host
    label = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    if re.fullmatch(r"[0-9.]+", name) or not all(re.fullmatch(label, part) for part in name.split(".")):
        raise ValueError("Enter a valid hostname or IP address without a scheme, port or path.")


def validate_connection(config, *, allow_empty=False):
    timeout = config.get("timeout")
    if type(timeout) not in (float, int) or not 0 < timeout <= 3600:
        raise ValueError("Timeout must be positive and at most 3600 seconds.")
    transport = config.get("transport", "rtu")
    if transport == "tcp":
        validate_host(config.get("host"))
        integer(config.get("tcp_port"), "TCP port", 1, 65535)
        return
    if transport != "rtu":
        raise ValueError("Select Modbus RTU or Modbus TCP.")
    port = config.get("port")
    if not isinstance(port, str) or (not port.strip() and not allow_empty) or "://" in port or "\0" in port:
        raise ValueError("Select a valid serial port.")
    if type(config.get("baudrate")) is not int or config["baudrate"] not in BAUD_RATES:
        raise ValueError("Select a supported RTU baud rate.")
    if config.get("parity") not in ("N", "E", "O"):
        raise ValueError("Select none, even or odd parity.")
    integer(config.get("stopbits"), "RTU stop bits", 1, 2)
    if type(config.get("bytesize")) is not int or config["bytesize"] != 8:
        raise ValueError("Modbus RTU requires 8 data bits.")


def validate_range(kind, start, count):
    integer(start, "Start address", 0, 65535)
    integer(count, "Count", 1, 2000 if kind in ("coils", "discrete_inputs") else 125)
    if start + count > 65536:
        raise ValueError("The last requested address exceeds 65535. Reduce the start address or count.")


def validate_scan(config, *, allow_empty=False):
    validate_connection(config, allow_empty=allow_empty)
    integer(config.get("start_address"), "First unit ID", 1, 247)
    integer(config.get("end_address"), "Last unit ID", config["start_address"], 247)
    kind = config.get("probe_method", "holding_registers")
    if kind not in ("holding_registers", "input_registers"):
        raise ValueError("Select a holding or input register probe.")
    validate_range(kind, config.get("probe_register", 0), config.get("probe_count", 1))


def validate_read_fields(config):
    integer(config.get("unit_id"), "Unit ID", 1, 247)
    kind = config.get("read_type")
    if not isinstance(kind, str) or kind not in FUNCTIONS:
        raise ValueError("Select a supported read function.")
    validate_range(kind, config.get("read_address"), config.get("read_count"))
    if FUNCTIONS[kind] <= 2:
        if config.get("bit_format", "bool") not in ("bool", "01"):
            raise ValueError("Choose True/False or 0/1 for bit values.")
    else:
        dtype = config.get("data_type", "uint16")
        if not isinstance(dtype, str):
            raise ValueError("Invalid data type.")
        width = registers_per_value(dtype)
        if config["read_count"] % width:
            raise ValueError(f"Count must be a multiple of {width} for {dtype}.")
        for field in ("byte_order", "word_order"):
            if config.get(field, "big") not in ("big", "little"):
                raise ValueError("Select big or little byte and word order.")
    if "poll_interval_sec" in config:
        validate_interval(config["poll_interval_sec"])


def validate_read(config):
    validate_connection(config)
    validate_read_fields(config)
