"""Protocol tests use one ephemeral, loopback-only endpoint."""
from contextlib import contextmanager
from queue import Queue
import socket
import struct
from threading import Event, Thread
from unittest.mock import Mock

import pytest
from pymodbus.client.sync import ModbusSerialClient, ModbusTcpClient

from modbus_client import create_client
from modbus_config import DEFAULT_CONFIG, TCP_DEFAULTS, target_label
from modbus_operation import Operation
from modbus_scanner import read_modbus_registers, start_modbus_scan
from modbus_validation import validate_connection


@pytest.mark.parametrize("host", ["", "300.1.2.3", "host:502", "http://host", "a b", "1.2.3", ".bad", "-test", "x/y"])
def test_invalid_host(host):
    with pytest.raises(ValueError):
        validate_connection(dict(TCP_DEFAULTS, host=host))


@pytest.mark.parametrize("port", [0, 65536, "502", True, 2.5])
def test_invalid_tcp_port(port):
    with pytest.raises(ValueError):
        validate_connection(dict(TCP_DEFAULTS, tcp_port=port))


def test_factory():
    for host in ("localhost", "test-gateway.example", "::1", "127.0.0.1"):
        config = dict(TCP_DEFAULTS, host=host)
        client = create_client(config)
        assert isinstance(client, ModbusTcpClient)
        assert client.host == host and client.port == 502 and client.socket is None
    assert target_label(dict(TCP_DEFAULTS, host="::1")) == "TCP [::1]:502"
    client = create_client(dict(DEFAULT_CONFIG, port="COM7"))
    assert isinstance(client, ModbusSerialClient)
    assert client.method == "rtu" and client.port == "COM7"


@pytest.mark.parametrize("exc,expected", [
    (ConnectionRefusedError(), "refused"), (socket.gaierror(), "DNS"), (TimeoutError(), "timed out"),
    (OSError("host unreachable"), "reach"),
])
@pytest.mark.parametrize("scan", [True, False])
def test_connection_error(monkeypatch, exc, expected, scan):
    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=exc))
    events = []
    config = dict(TCP_DEFAULTS, start_address=1, end_address=3,
                  unit_id=1, read_type="holding_registers", read_address=0, read_count=1)
    (start_modbus_scan if scan else read_modbus_registers)(config, Event(), events.append)
    assert expected in events[-2]["message"]
    assert events[-1]["outcome"] == "failed"
    assert not events[-1]["stopped"]


@contextmanager
def loopback(replies):
    """Record complete requests, reply in order, and check that the client releases the socket."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(4)
        requests = []
        received = Event()
        errors = Queue()

        def serve():
            try:
                conn, _ = listener.accept()
                with conn, conn.makefile("rb") as stream:
                    conn.settimeout(4)
                    for pdu in replies:
                        tid, protocol, length, unit, function, address, count = struct.unpack(">HHHBBHH", stream.read(12))
                        assert protocol == 0 and length == 6
                        requests.append((unit, function, address, count))
                        received.set()
                        if pdu is not None:
                            conn.sendall(struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu)
                    assert stream.read(1) == b""
            except Exception as exc:
                errors.put(exc)

        thread = Thread(target=serve, daemon=True)
        thread.start()
        config = dict(TCP_DEFAULTS, tcp_port=listener.getsockname()[1], timeout=0.4)
        yield config, requests, received
        thread.join(5)
        assert not thread.is_alive()
        if not errors.empty():
            raise errors.get()


def test_one_tcp_endpoint_all_scan_statuses():
    replies = [bytes.fromhex("04 02 00 2a"), bytes.fromhex("84 02"), bytes.fromhex("03 02 00 12"), None]
    events = []
    with loopback(replies) as (config, requests, _):
        config.update(start_address=4, end_address=7, probe_register=12, probe_method="input_registers")
        start_modbus_scan(config, Event(), events.append)
    assert requests == [(unit, 4, 12, 1) for unit in range(4, 8)]
    results = [event for event in events if event["type"] == "result"]
    assert [row["status"] for row in results] == ["responded", "exception", "error", "no_response"]
    assert all(row["response_time_ms"] >= 0 for row in results)
    assert events[-1]["summary"] == dict(responded=1, responded_exception=1, no_response=1, errors=1)
    assert target_label(config) in events[0]["message"]


@pytest.mark.parametrize("kind,pdu,values", [
    ("holding_registers", "03 04 00 01 00 02", [1, 2]),
    ("input_registers", "04 04 00 03 00 04", [3, 4]),
    ("coils", "01 01 02", [False, True]),
    ("discrete_inputs", "02 01 01", [True, False]),
])
@pytest.mark.parametrize("poll", [False, True])
def test_tcp_reads(kind, pdu, values, poll):
    stop = Event()
    samples = []
    events = []

    def emit(event):
        events.append(event)
        if event["type"] == "read_result":
            samples.append(event["registers"] + event["bits"])
        if poll and (len(samples) == 2 or event["type"] == "read_error"):
            stop.set()

    repeats = 2 if poll else 1
    with loopback([bytes.fromhex(pdu)] * repeats) as (config, requests, _):
        config.update(unit_id=7, read_type=kind, read_address=10, read_count=2)
        if poll:
            config["poll_interval_sec"] = 0.1
        read_modbus_registers(config, stop, emit)
    assert samples == [values] * repeats
    assert requests == [(7, int(pdu[:2]), 10, 2)] * repeats
    assert events[-1]["outcome"] == ("cancelled" if poll else "completed")


def test_stop_unblocks_tcp():
    with loopback([None]) as (config, requests, received):
        config.update(timeout=10, unit_id=1, read_type="coils", read_address=0, read_count=8, poll_interval_sec=1)
        operation = Operation()
        operation.start(read_modbus_registers, config)
        assert received.wait(2)
        operation.cancel()
        operation.thread.join(2)
        assert not operation.alive()
        events = []
        operation.drain(events.append)
    assert len(requests) == 1
    assert events[-1]["outcome"] == "cancelled"
    assert not any(event["type"] == "read_error" for event in events)
