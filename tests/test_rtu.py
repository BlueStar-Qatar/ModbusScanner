from threading import Event

import pytest
import serial
from pymodbus.utilities import computeCRC

from modbus_config import DEFAULT_CONFIG
from modbus_scanner import read_modbus_registers, start_modbus_scan


class SerialStream:
    """Exercise the installed PyModbus serial framer entirely in memory."""

    def __init__(self, response):
        self.response = response
        self.buffer = b""
        self.is_open = True
        self.sent = []

    @property
    def in_waiting(self):
        return len(self.buffer)

    def write(self, data):
        self.sent.append(data)
        self.buffer = self.response
        return len(data)

    def read(self, size):
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def close(self):
        self.is_open = False


def simulate(monkeypatch, response, worker=start_modbus_scan, **options):
    body = bytes.fromhex(response)
    wire = body + computeCRC(body).to_bytes(2, "big") if body else b""
    stream = SerialStream(wire)
    monkeypatch.setattr(serial, "serial_for_url", lambda *a, **kw: stream)
    events = []
    config = dict(DEFAULT_CONFIG, port="COM7", end_address=1, probe_count=2, unit_id=1, read_address=0)
    worker(dict(config, **options), Event(), events.append)
    assert len(stream.sent) == 1 and not stream.is_open
    return events


@pytest.mark.parametrize("body,status", [
    ("01 03 04 00 65 00 66", "responded"), ("01 04 04 00 65 00 66", "error"),
    ("01 03 02 00 65", "error"), ("01 83 02", "exception"), ("", "no_response"),
])
def test_probe(monkeypatch, body, status):
    events = simulate(monkeypatch, body)
    assert events[-2]["status"] == status
    assert events[-1]["outcome"] == "completed"


@pytest.mark.parametrize("kind,body,values", [
    ("holding_registers", "01 03 04 00 65 00 66", [101, 102]),
    ("input_registers", "01 04 04 00 65 00 66", [101, 102]),
    ("coils", "01 01 01 01", [True, False]),
    ("discrete_inputs", "01 02 01 02", [False, True]),
])
def test_actual_rtu_decode(monkeypatch, kind, body, values):
    events = simulate(monkeypatch, body, read_modbus_registers, read_type=kind, read_count=2)
    assert events[-1]["outcome"] == "completed"
    assert events[-2]["registers"] + events[-2]["bits"] == values


@pytest.mark.parametrize("failure", ["bad_crc", "unplugged"])
def test_bad_wire_diagnostics(monkeypatch, failure):
    stream = SerialStream(bytes.fromhex("01 03 02 00 65 00 00"))
    if failure == "unplugged":
        def broken_read(size):
            raise serial.SerialException("adapter disconnected")
        stream.read = broken_read
    monkeypatch.setattr(serial, "serial_for_url", lambda *a, **kw: stream)
    events = []
    start_modbus_scan(dict(DEFAULT_CONFIG, port="COM7", end_address=1), Event(), events.append)
    assert events[-1]["summary"]["errors"] == 1
    assert events[-1]["summary"]["no_response"] == 0
    if failure == "unplugged":
        assert events[-1]["outcome"] == "failed"
        assert "adapter disconnected" in events[-2]["message"]


def test_cancel_blocked_serial_poll(monkeypatch):
    from modbus_operation import Operation
    stream = SerialStream(b"")
    waiting = Event()
    cancelled = Event()

    def blocked_read(size):
        waiting.set()
        cancelled.wait(3)
        raise serial.SerialException("interrupted")

    stream.read = blocked_read
    stream.cancel_read = cancelled.set
    monkeypatch.setattr(serial, "serial_for_url", lambda *a, **kw: stream)
    operation = Operation()
    operation.start(read_modbus_registers, dict(DEFAULT_CONFIG, port="COM7", read_type="holding_registers",
                                               unit_id=1, read_address=0, read_count=1, poll_interval_sec=1))
    assert waiting.wait(2)
    operation.cancel()
    operation.thread.join(2)
    assert not operation.alive() and not stream.is_open
    events = []
    operation.drain(events.append)
    assert events[-1]["outcome"] == "cancelled"
    assert not any(e["type"] == "read_error" for e in events)
