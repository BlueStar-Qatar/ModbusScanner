"""Read-only Modbus workers. All Tk interactions happen on the UI thread."""
from __future__ import annotations

from datetime import datetime
from time import monotonic
from typing import Any, Callable, Dict

from modbus_client import LinkFailure, TcpClient, connect, create_client
from modbus_config import target_label
from pymodbus.exceptions import ConnectionException, ModbusIOException

from modbus_validation import FUNCTIONS, validate_read, validate_scan

Event = Dict[str, Any]
Emit = Callable[[Event], None]


def _check_io(error):
    # PyModbus 2.5 wraps serial errors and timeouts in the same string-only class.
    text = str(error)
    reason = text.lower()
    incomplete = "incomplete message" in reason or ("invalid message" in reason and "0 received" not in reason)
    if "unable to decode" in reason or incomplete:
        raise ValueError(f"Invalid or incomplete reply. Check framing and connection settings. {text}")
    if "no response" in reason or "timed out" in reason or "timeout" in reason:
        return "no_response", text
    raise LinkFailure(f"Transport error. Check the connection. {text}")


def validate_response(reply, unit, kind, count):
    if reply is None:
        return "no_response", f"No response from unit {unit}"
    if isinstance(reply, ModbusIOException):
        return _check_io(reply)

    expected = FUNCTIONS[kind]
    actual = getattr(reply, "function_code", None)
    if getattr(reply, "unit_id", None) != unit:
        raise ValueError(f"Unexpected unit in reply to unit {unit}")
    if actual == expected | 0x80 and getattr(reply, "exception_code", None) is not None:
        return "exception", str(reply)
    if actual != expected:
        raise ValueError(f"Expected function 0x{expected:02X}, received {actual!r}")

    if expected <= 2:
        bits = getattr(reply, "bits", None) or []
        byte_count = (count + 7) // 8
        if len(bits) not in (count, byte_count * 8) or getattr(reply, "byte_count", byte_count) != byte_count:
            raise ValueError(f"Expected {count} bits, received {len(bits)} including padding")
        return "responded", bits[:count]
    registers = getattr(reply, "registers", None) or []
    if len(registers) != count:
        raise ValueError(f"Expected {count} registers, received {len(registers)}")
    return "responded", registers


def _request(client, kind, unit, address, count):
    try:
        reply = getattr(client, "read_" + kind)(address, count, unit=unit)
        if isinstance(client, TcpClient) and reply is not None and not isinstance(reply, ModbusIOException):
            if reply.protocol_id != 0 or reply.transaction_id != client.transaction.tid:
                raise ValueError("Unexpected Modbus TCP protocol or transaction identifier.")
        return validate_response(reply, unit, kind, count)
    except ModbusIOException as exc:
        return _check_io(exc)
    except TimeoutError as exc:
        return "no_response", str(exc) or f"Unit {unit} timed out"
    except (ConnectionException, OSError) as exc:
        raise LinkFailure(str(exc)) from exc


def _scan(client, config, stop, emit, summary):
    first, last = config["start_address"], config["end_address"]
    total = last - first + 1
    emit({"type": "progress_init", "total": total})
    for index, unit in enumerate(range(first, last + 1)):
        if stop.is_set():
            return
        emit({"type": "progress", "address": unit, "current": index, "total": total})
        if stop.is_set():
            return
        start = monotonic()
        fatal = None
        try:
            status, details = _request(
                client, config.get("probe_method", "holding_registers"), unit,
                config.get("probe_register", 0), config.get("probe_count", 1),
            )
        except LinkFailure as exc:
            fatal = exc
            status, details = "error", str(exc)
        except Exception as exc:
            status, details = "error", f"{type(exc).__name__}: {exc}"
        if stop.is_set():
            return
        key = {"exception": "responded_exception", "error": "errors"}.get(status, status)
        summary[key] += 1
        emit({"type": "result", "address": unit, "status": status, "details": details,
              "response_time_ms": int((monotonic() - start) * 1000)})
        if fatal:
            raise fatal


def _read(client, config, stop, emit):
    kind, unit = config["read_type"], config["unit_id"]
    address, count = config["read_address"], config["read_count"]
    start = monotonic()
    status, values = _request(client, kind, unit, address, count)
    if stop.is_set():
        return
    if status != "responded":
        prefix = "No response. Check unit ID and timeout." if status == "no_response" else "Modbus exception."
        raise ValueError(f"Unit {unit} • {prefix} {values}")
    is_bits = FUNCTIONS[kind] <= 2
    emit({"type": "read_result", "unit_id": unit, "read_type": kind, "address": address, "count": count,
          "response_time_ms": int((monotonic() - start) * 1000),
          "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
          "registers": [] if is_bits else values, "bits": values if is_bits else []})


def _read_session(client, config, stop, emit):
    interval = config.get("poll_interval_sec")
    reconnecting = False
    while not stop.is_set():
        try:
            _read(client, config, stop, emit)
            reconnecting = False
        except LinkFailure as exc:
            if stop.is_set():
                return
            if not interval or reconnecting:
                raise
            reconnecting = True
            emit({"type": "read_error", "message": f"{exc} • Reconnecting…"})
            client.close()
        except ValueError as exc:
            if stop.is_set():
                return
            if not interval:
                raise
            reconnecting = False
            emit({"type": "read_error", "message": f"{exc} • Retrying…"})
        if not interval or stop.wait(interval):
            break
        if reconnecting:
            connect(client, config)


def _run(config, stop, emit, *, scanning):
    prefix = "" if scanning else "read_"
    client = None
    error = None
    summary = dict(responded=0, responded_exception=0, no_response=0, errors=0)
    try:
        if stop.is_set():
            return
        (validate_scan if scanning else validate_read)(config)
        target = target_label(config)
        emit({"type": prefix + "log", "message": f"Connecting to {target}…"})
        client = create_client(config)
        connect(client, config)
        emit({"type": prefix + "client_ready", "client": client})
        if stop.is_set():
            return
        if scanning:
            _scan(client, config, stop, emit, summary)
        else:
            _read_session(client, config, stop, emit)
    except Exception as exc:
        error = str(exc) or type(exc).__name__
    finally:
        if client is not None:
            try:
                client.close()
            except Exception as exc:
                error = f"{error + '. ' if error else ''}Close failed: {exc}"
        stopped = stop.is_set()
        outcome = "cancelled" if stopped else "failed" if error else "completed"
        if outcome == "failed":
            emit({"type": prefix + "error", "message": error})
        emit({"type": prefix + "done", "outcome": outcome, "stopped": stopped, "summary": summary})


def start_modbus_scan(config: Dict[str, Any], stop_event, emit: Emit) -> None:
    _run(config, stop_event, emit, scanning=True)


def read_modbus_registers(config: Dict[str, Any], stop_event, emit: Emit) -> None:
    _run(config, stop_event, emit, scanning=False)
